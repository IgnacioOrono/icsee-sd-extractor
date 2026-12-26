#!/usr/bin/env python3
"""Recorre los cuadros de una muestra encadenando cabecera + largo de payload.

Uso: python3 scripts/recorrer_cuadros.py muestras/medio.bin

Es la prueba de que los tamaños de cabecera y los campos de largo son correctos: si
alguno estuviera mal, el cuadro siguiente no empezaría donde se espera y habría un
salto. Es una herramienta de análisis, no el parser definitivo.
"""
import argparse
import mmap
import re
import struct
from collections import Counter

INICIO = re.compile(rb"\x00\x00\x01[\xfa\xfc\xfd]")
LARGO_MAX = 4 << 20  # límite máximo razonable, para descartar coincidencias por azar


def fecha(v):
    """Decodifica la fecha empaquetada: año6 mes4 día5 hora5 min6 seg6 (MSB a LSB)."""
    return (f"20{v >> 26:02d}-{v >> 22 & 15:02d}-{v >> 17 & 31:02d} "
            f"{v >> 12 & 31:02d}:{v >> 6 & 63:02d}:{v & 63:02d}")


def cabecera(datos, p):
    """Devuelve (tipo, largo de cabecera, largo de payload) o None."""
    if p + 16 > len(datos) or not INICIO.match(datos, p):
        return None
    tipo = datos[p + 3]
    if tipo == 0xFC:
        cab, largo = 16, struct.unpack_from("<I", datos, p + 12)[0]
    elif tipo == 0xFD:
        cab, largo = 8, struct.unpack_from("<I", datos, p + 4)[0]
    else:  # audio: el largo es de 16 bits
        cab, largo = 8, struct.unpack_from("<H", datos, p + 6)[0]
    return (tipo, cab, largo) if largo <= LARGO_MAX else None


def recorrer(datos, saltos=None):
    """Genera (offset, tipo, cab, largo); anota en `saltos` los tramos sin cabecera."""
    p = 0
    while p < len(datos):
        c = cabecera(datos, p)
        if c is None:
            m = INICIO.search(datos, p + 1)
            fin = m.start() if m else len(datos)
            if saltos is not None:
                saltos.append((p, fin))
            p = fin
            continue
        yield (p, *c)
        p += c[1] + c[2]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archivo")
    a = ap.parse_args()
    with open(a.archivo, "rb") as f, \
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as datos:
        saltos, tipos, audio, intra, fin = [], Counter(), Counter(), [], 0
        for p, tipo, cab, largo in recorrer(datos, saltos):
            tipos[f"{tipo:02x}"] += 1
            fin = p + cab + largo
            if tipo == 0xFA:
                audio[datos[p + 4:p + 8].hex(" ")] += 1
            elif tipo == 0xFC:
                t = struct.unpack_from("<I", datos, p + 8)[0]
                intra.append((p, datos[p:p + 16].hex(" "), fecha(t), largo))
        print("cuadros:", dict(tipos), "total", sum(tipos.values()))
        print("cabeceras de audio (bytes 4-7):", dict(audio))
        print("tramos sin cabecera:", [(hex(x), hex(y)) for x, y in saltos])
        print(f"el último cuadro termina en 0x{fin:x} (muestra: 0x{len(datos):x})")
        for p, h, t, largo in intra[:4] + intra[-2:]:
            print(f"I 0x{p:08x} {h}  {t}  largo={largo}")


if __name__ == "__main__":
    main()
