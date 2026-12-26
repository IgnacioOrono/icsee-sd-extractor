#!/usr/bin/env python3
"""Mide la regularidad del video y del audio entre cuadros I consecutivos.

Uso: python3 scripts/medir_tiempos.py muestras/medio.bin

Solo los cuadros I traen fecha, con resolución de 1 segundo. Para una salida editable
hay que saber si el fps es constante y si el audio (8000 bytes/s en G.711 a 8 kHz)
sirve como reloj más fino para detectar cuadros perdidos.
"""
import argparse
import mmap
import struct
from collections import Counter

from recorrer_cuadros import recorrer


def segundos(v):
    """Segundos dentro del día de una fecha empaquetada."""
    return (v >> 12 & 31) * 3600 + (v >> 6 & 63) * 60 + (v & 63)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archivo")
    a = ap.parse_args()
    grupos = []  # por cada I: [segundos, cuadros de video, bytes de audio]
    with open(a.archivo, "rb") as f, \
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as datos:
        fps = None
        for p, tipo, _, largo in recorrer(datos):
            if tipo == 0xFC:
                fps = datos[p + 5]
                grupos.append([segundos(struct.unpack_from("<I", datos, p + 8)[0]), 1, 0])
            elif grupos and tipo == 0xFD:
                grupos[-1][1] += 1
            elif grupos:
                grupos[-1][2] += largo
    completos = grupos[:-1]  # el último grupo queda cortado por el fin de la muestra
    reloj = grupos[-1][0] - grupos[0][0]
    video = sum(g[1] for g in completos)
    audio = sum(g[2] for g in completos)
    print("fps declarado:", fps)
    print("segundos entre cuadros I:",
          dict(Counter(y[0] - x[0] for x, y in zip(grupos, grupos[1:]))))
    print("cuadros de video por grupo:", dict(Counter(g[1] for g in completos)))
    print("bytes de audio por grupo:", dict(Counter(g[2] for g in completos)))
    print(f"reloj {reloj} s, video {video} cuadros = {video / reloj:.3f} fps, "
          f"audio {audio / 8000:.2f} s a 8 kHz")


if __name__ == "__main__":
    main()
