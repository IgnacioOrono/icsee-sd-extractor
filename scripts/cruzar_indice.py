#!/usr/bin/env python3
"""Comprueba el índice contra el video real de otra muestra de la misma tarjeta.

Uso: python3 scripts/cruzar_indice.py muestras/inicio.bin muestras/medio.bin --mib 30000

Para cada cuadro I calcula en qué bloque cae y verifica que su fecha esté dentro del
rango que el índice da a ese bloque. Repite la cuenta desplazando el inicio del área
de datos: solo el valor correcto debería dar coincidencia total.
"""
import argparse
import mmap
import struct

from leer_indice import SECTOR, leer
from recorrer_cuadros import recorrer


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inicio")
    ap.add_argument("medio")
    ap.add_argument("--mib", type=int, required=True, help="posición de la muestra")
    a = ap.parse_args()
    with open(a.inicio, "rb") as f:
        geo, regs = leer(f.read(8 << 20))
    with open(a.medio, "rb") as f, \
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as datos:
        intra = [((a.mib << 20) + p, struct.unpack_from("<I", datos, p + 8)[0])
                 for p, tipo, _, _ in recorrer(datos) if tipo == 0xFC]
    tam = geo["sectores_bloque"] * SECTOR
    base = geo["sector_datos"] * SECTOR
    print(f"datos en 0x{base:x}, bloque de 0x{tam:x}")
    bloques = sorted({(p - base) // tam for p, _ in intra})
    print("bloques con cuadros I:", bloques[0], "a", bloques[-1])
    for corr in range(-1024, 1025, 256):
        ok = 0
        for p, t in intra:
            r = regs[(p - base - corr * 1024) // tam]
            ok += r.ini <= t <= r.fin
        print(f"  desplazamiento {corr:+5d} KiB: {ok}/{len(intra)} dentro del rango")


if __name__ == "__main__":
    main()
