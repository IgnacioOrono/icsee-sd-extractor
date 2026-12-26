"""Separación de los cuadros de video y audio a partir de los bloques."""
import re
import struct
from dataclasses import dataclass
from datetime import datetime

from .wfs import decodificar_fecha

I, P, AUDIO = 0xFC, 0xFD, 0xFA
LARGO_MAX = 4 << 20  # límite máximo razonable: los cuadros reales son mucho menores
RELLENO_MAX = 4096  # en las muestras reales el relleno final no llega a 1024 bytes
_CODIGO = re.compile(rb"\x00\x00\x01[\xfa\xfc\xfd]")
_CAB = {I: 16, P: 8, AUDIO: 8}


@dataclass(frozen=True)
class Cuadro:
    tipo: int
    payload: bytes
    fecha: datetime = None  # solo en los cuadros I
    fps: int = None  # solo en los cuadros I


@dataclass(frozen=True)
class Danio:
    """Tramo sin cuadros válidos. `offset` es relativo al inicio de la grabación."""
    offset: int
    largo: int


def _cabecera(buf, p):
    """Devuelve (tipo, largo de cabecera, largo de payload) o None si no es válida."""
    if not _CODIGO.match(buf, p) or p + _CAB[buf[p + 3]] > len(buf):
        return None
    tipo = buf[p + 3]
    if tipo == I:
        fecha, largo = struct.unpack_from("<II", buf, p + 8)
        if decodificar_fecha(fecha) is None or not buf[p + 5]:
            return None
    elif tipo == P:
        largo, = struct.unpack_from("<I", buf, p + 4)
    else:
        largo, = struct.unpack_from("<H", buf, p + 6)
    return (tipo, _CAB[tipo], largo) if 0 < largo <= LARGO_MAX else None


def _es_relleno(buf, p, cargar):
    """True si desde p hasta el final de la grabación solo hay relleno (FF o ceros)."""
    if cargar(p + RELLENO_MAX):
        return False
    return set(buf[p:]) in (set(), {0}, {0xFF})


def leer_cuadros(trozos):
    """Genera Cuadro y Danio a partir de una secuencia de trozos de bytes.

    Los cuadros pueden cruzar el límite entre trozos. Un cuadro se acepta solo si
    detrás viene otra cabecera o el relleno final; si no, su largo o su contenido no
    son confiables, y se busca la próxima cabecera válida.
    """
    trozos = iter(trozos)
    buf, p, base, agotado, danio = bytearray(), 0, 0, False, None

    def cargar(hasta):
        nonlocal buf, p, base, agotado
        while len(buf) < hasta and not agotado:
            t = next(trozos, None)
            if t is None:
                agotado = True
            else:
                buf += t
        return len(buf) >= hasta

    while True:
        if p > 1 << 20:  # descarta lo consumido para no acumular la grabación entera
            base += p
            del buf[:p]
            p = 0
        cargar(p + 16)
        if p >= len(buf):
            break
        cab = _cabecera(buf, p)
        if cab:
            tipo, n, largo = cab
            fin = p + n + largo
            cargar(fin + 3)
            if fin <= len(buf) and (buf[fin:fin + 3] == b"\0\0\1"
                                    or _es_relleno(buf, fin, cargar)):
                if danio is not None:
                    yield Danio(danio, base + p - danio)
                    danio = None
                extra = {}
                if tipo == I:
                    extra = {"fecha": decodificar_fecha(
                        struct.unpack_from("<I", buf, p + 8)[0]), "fps": buf[p + 5]}
                yield Cuadro(tipo, bytes(buf[p + n:fin]), **extra)
                p = fin
                continue
        elif danio is None and _es_relleno(buf, p, cargar):
            return
        if danio is None:
            danio = base + p
        # Resincronizar: buscar el próximo código, sin perder uno partido entre trozos.
        m = _CODIGO.search(buf, p + 1)
        while m is None and not agotado:
            p = max(p + 1, len(buf) - 3)
            base += p
            del buf[:p]
            p = 0
            cargar(len(buf) + 1)
            m = _CODIGO.search(buf, 0)
        p = m.start() if m else len(buf)
    if danio is not None:
        yield Danio(danio, base + len(buf) - danio)
