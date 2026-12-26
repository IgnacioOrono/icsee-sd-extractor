#!/usr/bin/env python3
"""Cuenta y ubica códigos de inicio 00 00 01 Fx y NAL H.264/H.265 en una muestra.

Uso: python3 scripts/buscar_codigos.py muestras/medio.bin [--ejemplos N]

Solo lee. Tres bytes fijos aparecen por azar en datos comprimidos o en tablas, así
que el conteo por sí solo no prueba nada: para cada código se informa también qué
bytes lo siguen. Un código real tiene una continuación muy repetida.
"""
import argparse
import mmap
import re
from collections import Counter

NAL_H264 = {0x67: "SPS", 0x68: "PPS", 0x65: "IDR", 0x61: "P", 0x41: "P"}
NAL_H265 = {0x40: "VPS", 0x42: "SPS", 0x44: "PPS", 0x26: "IDR_W_RADL", 0x02: "TRAIL_R"}


def informar(datos, titulo, patron, nombres, ejemplos):
    """Agrupa las coincidencias de `patron` por su último byte y las imprime."""
    posiciones = {}
    for m in re.finditer(patron, datos, re.DOTALL):
        posiciones.setdefault(datos[m.end() - 1], []).append(m.start())
    print(f"\n## {titulo}")
    if not posiciones:
        print("  (ninguno)")
    for byte, pos in sorted(posiciones.items(), key=lambda x: -len(x[1])):
        largo = len(patron_fijo(patron)) + 1
        sigue = Counter(datos[p + largo:p + largo + 2].hex(" ") for p in pos)
        comun, veces = sigue.most_common(1)[0]
        nombre = nombres.get(byte, "")
        print(f"  {byte:02x} {nombre:<11} {len(pos):>6}  continuación más común: "
              f"{comun} ({veces}/{len(pos)})")
        for p in pos[:ejemplos]:
            print(f"      0x{p:08x}: {datos[p:p + 24].hex(' ')}")


def patron_fijo(patron):
    """Devuelve los bytes fijos del código (todo menos la clase final)."""
    return b"\0\0\0\1" if patron.startswith(rb"\x00\x00\x00") else b"\0\0\1"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archivo")
    ap.add_argument("--ejemplos", type=int, default=2)
    a = ap.parse_args()
    with open(a.archivo, "rb") as f, \
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as datos:
        print(f"# {a.archivo} ({len(datos)} bytes)")
        informar(datos, "Cabeceras privadas 00 00 01 Fx",
                 rb"\x00\x00\x01[\xf0-\xff]", {}, a.ejemplos)
        for titulo, nombres in (("NAL H.264", NAL_H264), ("NAL H.265", NAL_H265)):
            clase = b"".join(b"\\x%02x" % b for b in nombres)
            informar(datos, titulo + " (00 00 00 01 xx)",
                     rb"\x00\x00\x00\x01[" + clase + b"]", nombres, a.ejemplos)


if __name__ == "__main__":
    main()
