"""Lectura del sistema de archivos WFS0.4: geometría, índice y bloques.

Todo se abre en modo lectura. El formato está documentado en docs/formato.md.
"""
import os
import struct
from dataclasses import dataclass
from datetime import datetime

SECTOR = 512
CABECERAS = (0x3000, 0x4400)  # la segunda es una copia de respaldo
FLUJO_VIDEO, FLUJO_FOTOS = 3, 2
_CONTINUACION, _INICIOS = 1, (2, 3)
_ABIERTA = 0xFFFFFFFF
_REGISTRO = struct.Struct("<BBHIIIIHHIHBB")


class ErrorFormato(Exception):
    """Los datos no tienen el formato WFS0.4 esperado."""


def decodificar_fecha(v):
    """Convierte la fecha empaquetada (año6 mes4 día5 hora5 min6 seg6) o da None."""
    try:
        return datetime(2000 + (v >> 26), v >> 22 & 15, v >> 17 & 31,
                        v >> 12 & 31, v >> 6 & 63, v & 63)
    except ValueError:
        return None


class Fuente:
    """Tarjeta, imagen o conjunto de muestras parciales, accesible por offset absoluto.

    `partes` es una lista de (ruta, offset en la tarjeta). Permite trabajar con el
    índice en un archivo y un tramo de video en otro, sin tener la imagen completa.
    """

    def __init__(self, partes):
        self._partes = []
        try:
            for ruta, inicio in partes:
                f = open(ruta, "rb", buffering=0)
                # seek y no stat: en un dispositivo de bloque stat informa tamaño 0
                self._partes.append((inicio, f.seek(0, os.SEEK_END), f))
        except OSError:
            self.cerrar()
            raise

    def leer(self, offset, largo):
        """Lee exactamente `largo` bytes; EOFError si ninguna parte los contiene."""
        for inicio, tam, f in self._partes:
            if inicio <= offset and offset + largo <= inicio + tam:
                f.seek(offset - inicio)
                datos = bytearray()
                while len(datos) < largo:
                    trozo = f.read(largo - len(datos))
                    if not trozo:
                        break
                    datos += trozo
                if len(datos) == largo:
                    return bytes(datos)
        raise EOFError(f"no hay datos para 0x{offset:x} (+{largo} bytes)")

    def cerrar(self):
        for _, _, f in self._partes:
            f.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cerrar()


@dataclass(frozen=True)
class Grabacion:
    """Una grabación: sus bloques en orden lógico (no necesariamente contiguos)."""
    bloques: tuple
    inicio: datetime
    fin: datetime
    flujo: int
    sectores_ultimo: int
    completa: bool  # False si estaba en curso o la lista de bloques está dañada


class Tarjeta:
    """Índice de una tarjeta WFS0.4 y acceso a los datos de cada grabación."""

    def __init__(self, fuente):
        self.fuente = fuente
        self._verificar_firma()
        for cabecera in CABECERAS:
            if self._leer_geometria(cabecera):
                break
        else:
            raise ErrorFormato("la firma es WFS0.4, pero ninguna de las dos cabeceras "
                               "tiene la geometría esperada: la tarjeta está dañada o "
                               "usa una variante no soportada")
        crudo = fuente.leer(self._indice, self.cantidad * _REGISTRO.size)
        self._regs = list(_REGISTRO.iter_unpack(crudo))
        self.grabaciones = self._armar_grabaciones()

    def _verificar_firma(self):
        sector = self.fuente.leer(0, SECTOR)
        firma, marca = sector[:6], sector[0x1FE:0x200]
        if firma[:4] == b"WFS0" and firma != b"WFS0.4":
            raise ErrorFormato(f"versión no soportada: {firma.decode('ascii', 'replace')} "
                               "(solo se admite WFS0.4)")
        if firma != b"WFS0.4":
            raise ErrorFormato("no es una tarjeta WFS0.4: el primer sector empieza con "
                               f"{firma.hex(' ')}. Verificá que sea el dispositivo correcto")
        if marca != b"XM":
            raise ErrorFormato("la firma es WFS0.4, pero falta la marca XM en 0x1fe "
                               f"(se leyó {marca.hex(' ')}): variante no soportada")

    def _leer_geometria(self, cabecera):
        c = self.fuente.leer(cabecera, SECTOR)
        sector, por_bloque = struct.unpack_from("<II", c, 0x2C)
        indice, datos, self.cantidad = struct.unpack_from("<III", c, 0x44)
        self.tam_bloque = por_bloque * SECTOR
        self._indice, self._datos = indice * SECTOR, datos * SECTOR
        # El índice tiene que caber antes de los datos; descarta cabeceras con basura.
        return (sector == SECTOR and 0 < por_bloque <= 0xFFFF and self.cantidad > 0
                and 0 < self._indice
                and self._indice + self.cantidad * _REGISTRO.size <= self._datos)

    def _armar_grabaciones(self):
        res = []
        for i, r in enumerate(self._regs):
            if r[1] not in _INICIOS:
                continue
            bloques, sig = [i], r[4]
            while sig not in (0, _ABIERTA):
                s = self._regs[sig] if sig < self.cantidad else None
                # Tipo, anterior, bloque inicial y secuencia deben coincidir. La
                # secuencia creciente también impide ciclos.
                if s is None or (s[1], s[3], s[9], s[2]) != (
                        _CONTINUACION, bloques[-1], i, len(bloques)):
                    break
                bloques.append(sig)
                sig = s[4]
            ultimo = self._regs[bloques[-1]]
            inicio = decodificar_fecha(r[5])
            fin = decodificar_fecha(max(r[6], ultimo[6]))
            if inicio is None or fin is None:
                continue
            res.append(Grabacion(tuple(bloques), inicio, fin, r[12], ultimo[8],
                                 sig == 0 and len(bloques) == r[2] + 1))
        return sorted(res, key=lambda g: (g.inicio, g.fin))

    def videos(self, desde=None, hasta=None):
        """Grabaciones de video que tocan [desde, hasta), ordenadas por fecha."""
        return [g for g in self.grabaciones if g.flujo == FLUJO_VIDEO
                and (desde is None or g.fin > desde)
                and (hasta is None or g.inicio < hasta)]

    def offset_bloque(self, bloque):
        return self._datos + bloque * self.tam_bloque

    def datos(self, grab):
        """Genera los bytes de cada bloque, sin los restos viejos del último."""
        for n, bloque in enumerate(grab.bloques, 1):
            largo = self.tam_bloque
            # Una grabación sin cerrar puede tener 0 aquí: se lee el bloque entero.
            if n == len(grab.bloques) and grab.completa and grab.sectores_ultimo:
                largo = min(largo, grab.sectores_ultimo * SECTOR)
            yield self.fuente.leer(self.offset_bloque(bloque), largo)
