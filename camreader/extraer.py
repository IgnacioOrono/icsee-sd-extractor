"""Extracción de un rango horario a un único MP4 apto para edición.

Se hacen dos pasadas. La primera arma el plan: qué cuadros entran, dónde falta video,
y el audio completo en un temporal (es chico). La segunda manda el video a ffmpeg por
stdin, sin copia intermedia en disco. Con una sola pasada habría que alimentar dos
tuberías a la vez y ffmpeg podría quedar trabado esperando la otra.
"""
import json
import os
import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import islice
from pathlib import Path

from xmwfs.cuadros import AUDIO, I, Danio, leer_cuadros

from .tiempos import Reloj

HZ = 8000  # G.711: un byte por muestra
SILENCIO = b"\xd5"  # cero en A-law
# El audio y el video se graban intercalados y oscilan unos 100 ms entre sí; por
# encima de esto ya no es oscilación, sino datos perdidos.
DESFASE_MAX = 0.25


class ErrorExtraccion(Exception):
    """No se pudo generar un video correcto."""


@dataclass
class Plan:
    """Resultado de la primera pasada."""
    saltear: int = 0  # cuadros de video previos al primero que se usa
    cuadros: int = 0
    inicio: datetime = None  # hora del primer cuadro que se usa
    fin: datetime = None  # hora en que termina el último
    fps: int = None
    avisos: list = field(default_factory=list)


def _elementos(tarjeta, grabaciones, avisos=None, progreso=None):
    """Genera los cuadros de todas las grabaciones; anota los problemas en `avisos`.

    `progreso`, si está, se llama con (grabación actual, total)."""
    avisos = [] if avisos is None else avisos
    for n, g in enumerate(grabaciones, 1):
        if progreso:
            progreso(n, len(grabaciones))
        if not g.completa:
            avisos.append(f"la grabación de las {g.inicio} está incompleta o en curso")

        def bloques():
            try:
                yield from tarjeta.datos(g)
            except EOFError as e:
                avisos.append(f"grabación de las {g.inicio}: {e}")

        for x in leer_cuadros(bloques()):
            if isinstance(x, Danio):
                avisos.append(f"grabación de las {g.inicio}: {x.largo} bytes ilegibles")
            else:
                yield x


def _parametros(payload):
    """VPS+SPS+PPS de un cuadro I: si cambian, no se puede seguir en el mismo video."""
    fin = payload.find(b"\0\0\0\1\x26")
    return payload[:max(fin, 0)]


def planificar(tarjeta, grabaciones, desde, hasta, audio, progreso=None):
    """Primera pasada. Escribe en `audio` (archivo) el A-law alineado con el video."""
    plan, reloj, params, vistos, avisos = Plan(), Reloj(), None, 0, []
    huecos = 0

    def alinear(tolerancia):
        """Ajusta el audio a la duración del video, con silencio o recortando."""
        objetivo = round(plan.cuadros * HZ / plan.fps)
        dif = objetivo - audio.tell()
        if abs(dif) <= tolerancia * HZ:
            return
        if dif > 0:
            audio.write(SILENCIO * dif)
        else:
            audio.seek(objetivo)
            audio.truncate()

    for c in _elementos(tarjeta, grabaciones, avisos, progreso):
        if c.tipo == AUDIO:
            if plan.inicio is not None:
                audio.write(c.payload)
            continue
        hora = reloj.avanzar(c.fecha, c.fps)
        vistos += 1
        if hora is None:
            continue
        if hasta is not None and hora >= hasta:
            break
        if c.tipo == I:
            if plan.inicio is None or (desde is not None and hora <= desde):
                # Solo se puede empezar en un cuadro I: se usa el último anterior al
                # comienzo pedido, y todo lo juntado hasta acá se descarta.
                if c.payload[:5] != b"\0\0\0\1\x40":  # NAL VPS, propio de H.265
                    raise ErrorExtraccion("el video no es H.265: códec no soportado")
                plan.saltear, plan.cuadros = vistos - 1, 0
                plan.inicio, plan.fps = hora, c.fps
                params, huecos = _parametros(c.payload), len(reloj.huecos)
                audio.seek(0)
                audio.truncate()
            elif c.fps != plan.fps or _parametros(c.payload) != params:
                raise ErrorExtraccion(
                    f"la cámara cambió de resolución o de fps a las {hora}: "
                    "extraé por separado antes y después de esa hora")
            else:
                alinear(DESFASE_MAX)
        elif plan.inicio is None:
            continue
        plan.cuadros += 1
        plan.fin = hora + timedelta(seconds=1 / plan.fps)
    if not plan.cuadros:
        raise ErrorExtraccion("; ".join(["no hay video en el rango pedido"] + avisos))
    alinear(0)
    audio.flush()
    plan.avisos = avisos
    for h in reloj.huecos[huecos:]:
        plan.avisos.append(
            f"faltan {h.segundos:.0f} s de video a partir de las {h.desde:%F %T}"
            if h.segundos > 0 else
            f"el reloj de la cámara retrocedió {-h.segundos:.0f} s a las {h.desde:%F %T}")
    if desde is not None and (plan.inicio - desde).total_seconds() > 1:
        plan.avisos.append(f"no hay video desde el comienzo: arranca {plan.inicio:%F %T}")
    if hasta is not None and (hasta - plan.fin).total_seconds() > 1:
        plan.avisos.append(f"no hay video hasta el final: termina {plan.fin:%F %T}")
    return plan


def _comando(plan, audio, salida, editable, recorte):
    fps = plan.fps
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-n",
           "-f", "hevc", "-framerate", str(fps), "-i", "pipe:0",
           "-i", audio, "-map", "0:v", "-map", "1:a"]
    if editable:
        # Al recodificar sí se puede empezar en el cuadro exacto.
        n = round(recorte * fps)
        cmd += ["-vf", f"trim=start_frame={n},setpts=N/({fps}*TB)", "-r", str(fps),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                "-pix_fmt", "yuv420p", "-g", str(fps), "-bf", "0"]
    else:
        # El H.265 crudo no trae timestamps: se numeran los cuadros a fps constante.
        t = f"N/({fps}*TB)"
        cmd += ["-c:v", "copy", "-tag:v", "hvc1",
                "-bsf:v", f"setts=pts={t}:dts={t}:duration=1/({fps}*TB)"]
    return cmd + ["-video_track_timescale", str(fps * 1000), "-c:a", "copy",
                  "-movflags", "+faststart", salida]


def _cabecera_wav(largo):
    """Cabecera WAV para G.711 A-law (formato 6), mono."""
    return (b"RIFF" + struct.pack("<I", 36 + largo) + b"WAVEfmt "
            + struct.pack("<IHHIIHH", 16, 6, 1, HZ, HZ, 1, 8)
            + b"data" + struct.pack("<I", largo))


def _codificar_audio(crudo, salida, recorte):
    """Convierte el A-law a AAC, descartando los primeros `recorte` segundos.

    Se manda como WAV para poder pedir paquetes grandes (-max_size): el A-law crudo se
    lee de a 40 ms y tarda el doble, con idéntico resultado.
    """
    with open(crudo, "rb") as f, tempfile.TemporaryFile() as err:
        saltear = round(recorte * HZ)
        largo = f.seek(0, os.SEEK_END) - saltear
        f.seek(saltear)
        proc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "wav", "-max_size", "65536",
             "-i", "pipe:0", "-c:a", "aac", "-ar", "48000", "-b:a", "96k", salida],
            stdin=subprocess.PIPE, stderr=err)
        try:
            proc.stdin.write(_cabecera_wav(largo))
            shutil.copyfileobj(f, proc.stdin, 1 << 16)
            proc.stdin.close()
        except BrokenPipeError:
            pass  # el motivo está en la salida de error
        if proc.wait():
            err.seek(0)
            raise ErrorExtraccion("ffmpeg falló con el audio: "
                                  + err.read().decode(errors="replace")[-2000:])


def validar(ruta, cuadros, fps, codec):
    """Comprueba con ffprobe códecs, cantidad de cuadros, fps constante y duración."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", ruta],
                       capture_output=True, text=True)
    pistas = {s["codec_type"]: s for s in json.loads(r.stdout or "{}").get("streams", [])}
    v, a = pistas.get("video"), pistas.get("audio")
    if r.returncode or not v or not a:
        raise ErrorExtraccion(f"el archivo generado no es válido: {r.stderr.strip()}")
    dur_v, dur_a = float(v["duration"]), float(a["duration"])
    problemas = [m for ok, m in (
        (v["codec_name"] == codec, f"códec {v['codec_name']}"),
        (a["codec_name"] == "aac", f"audio {a['codec_name']}"),
        (int(v["nb_frames"]) == cuadros, f"{v['nb_frames']} cuadros, no {cuadros}"),
        (v["avg_frame_rate"] == v["r_frame_rate"] == f"{fps}/1",
         f"fps {v['avg_frame_rate']}"),
        (abs(dur_v - cuadros / fps) < 0.01, f"duración {dur_v}"),
        (abs(dur_v - dur_a) < 0.1, f"audio de {dur_a} s y video de {dur_v} s"),
    ) if not ok]
    if problemas:
        raise ErrorExtraccion("la salida no pasó la validación: " + "; ".join(problemas))


def extraer(tarjeta, grabaciones, directorio, desde=None, hasta=None, editable=False,
            progreso=None):
    """Une las grabaciones en un MP4 dentro de `directorio`. Devuelve (ruta, plan).

    `progreso(etapa, n, total)` se llama a medida que avanza, si se indica.
    """
    def avance(etapa):
        return progreso and (lambda n, total: progreso(etapa, n, total))

    directorio = Path(directorio)
    directorio.mkdir(parents=True, exist_ok=True)
    # El temporal va junto a la salida para no dejar audio privado en /tmp.
    with tempfile.TemporaryDirectory(dir=directorio, prefix=".camreader-") as tmp:
        audio = os.path.join(tmp, "audio.alaw")
        with open(audio, "w+b") as fa:
            plan = planificar(tarjeta, grabaciones, desde, hasta, fa,
                              avance("1/3 leyendo"))
        recorte = 0
        if editable and desde is not None:
            recorte = max(0, (desde - plan.inicio).total_seconds())
        recorte = round(recorte * plan.fps) / plan.fps  # a un cuadro exacto
        cuadros = plan.cuadros - round(recorte * plan.fps)
        if cuadros <= 0:
            raise ErrorExtraccion("no hay video en el rango pedido")
        nombre = f"{plan.inicio + timedelta(seconds=recorte):%Y-%m-%d_%H-%M-%S}"
        if desde is not None or hasta is not None:
            nombre += f"_a_{plan.fin:%H-%M-%S}"
        final = directorio / (nombre + ("_editable" if editable else "") + ".mp4")
        if final.exists():
            raise ErrorExtraccion(f"ya existe {final}")
        # Copiar ocupa lo mismo que el original; al recodificar no se puede prever.
        if not editable:
            necesario = sum(len(g.bloques) for g in grabaciones) * tarjeta.tam_bloque
            libre = shutil.disk_usage(directorio).free
            if libre < necesario * 1.05:
                raise ErrorExtraccion(f"falta espacio: hacen falta unos "
                                      f"{necesario >> 20} MiB y hay {libre >> 20} MiB")
        aac = os.path.join(tmp, "audio.m4a")
        if progreso:
            progreso("2/3 audio", 0, 1)
        _codificar_audio(audio, aac, recorte)
        parcial = os.path.join(tmp, "video.mp4")
        with tempfile.TemporaryFile() as err:
            proc = subprocess.Popen(_comando(plan, aac, parcial, editable, recorte),
                                    stdin=subprocess.PIPE, stderr=err)
            video = (c.payload for c in _elementos(tarjeta, grabaciones,
                                                     progreso=avance("3/3 video"))
                     if c.tipo != AUDIO)
            try:
                for p in islice(video, plan.saltear, plan.saltear + plan.cuadros):
                    proc.stdin.write(p)
                proc.stdin.close()
            except BrokenPipeError:
                pass  # ffmpeg terminó antes: el motivo está en su salida de error
            except BaseException:
                proc.kill()
                proc.wait()
                raise
            codigo = proc.wait()
            err.seek(0)
            mensajes = err.read().decode(errors="replace").strip()
        if codigo:
            raise ErrorExtraccion(f"ffmpeg falló: {mensajes[-2000:]}")
        if mensajes:
            plan.avisos.append(f"ffmpeg: {mensajes[:500]}")
        validar(parcial, cuadros, plan.fps, "h264" if editable else "hevc")
        os.rename(parcial, final)
    return final, plan
