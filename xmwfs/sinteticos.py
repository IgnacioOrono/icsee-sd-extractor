"""Fabrica cuadros y tarjetas WFS0.4 mínimas con contenido y fechas inventados."""
import struct
from datetime import datetime

SECTOR, POR_BLOQUE = 512, 4
TAM = SECTOR * POR_BLOQUE
INDICE, DATOS = 0x5000, 0x6000
BASE = datetime(2020, 1, 1, 10, 0, 0)


def empaquetar(d):
    return ((d.year - 2000) << 26 | d.month << 22 | d.day << 17
            | d.hour << 12 | d.minute << 6 | d.second)


def cuadro_i(fecha, payload=b"i" * 50, fps=12):
    return (b"\0\0\1\xfc\x13" + bytes([fps]) + b"\x20\xa2"
            + struct.pack("<II", empaquetar(fecha), len(payload)) + payload)


def cuadro_p(payload=b"p" * 30):
    return b"\0\0\1\xfd" + struct.pack("<I", len(payload)) + payload


def audio(payload=b"\xd5" * 40):
    return b"\0\0\1\xfa\x0e\x02" + struct.pack("<H", len(payload)) + payload


def registro(tipo, sec, ant, sig, ini, fin, ult, primero, flujo=3):
    return struct.pack("<BBHIIIIHHIHBB", 0, tipo, sec, ant, sig, empaquetar(ini),
                       empaquetar(fin), 0, ult, primero, 0, 0, flujo)


def tarjeta(registros, bloques, cantidad=16):
    """registros: {bloque: registro}; bloques: {bloque: bytes}. Devuelve la imagen."""
    img = bytearray(DATOS + cantidad * TAM)
    img[:6] = b"WFS0.4"
    img[0x1FE:0x200] = b"XM"
    for cab in (0x3000, 0x4400):
        struct.pack_into("<II", img, cab + 0x2C, SECTOR, POR_BLOQUE)
        struct.pack_into("<III", img, cab + 0x44, INDICE // SECTOR, DATOS // SECTOR,
                         cantidad)
    for i, r in registros.items():
        img[INDICE + i * 32:INDICE + i * 32 + 32] = r
    for i, b in bloques.items():
        assert len(b) <= TAM
        img[DATOS + i * TAM:DATOS + i * TAM + len(b)] = b
    return img
