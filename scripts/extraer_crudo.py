#!/usr/bin/env python3
"""Prueba de concepto: separa una muestra en video H.265 y audio G.711 crudos.

Uso: python3 scripts/extraer_crudo.py muestras/medio.bin salida/poc

Escribe <prefijo>.h265 y <prefijo>.alaw. Descarta lo anterior al primer cuadro I (sin
él no se puede decodificar) y el último cuadro si está cortado. Los archivos tienen
imágenes privadas: deben quedar en salida/, que está fuera de git.
"""
import argparse
import mmap

from recorrer_cuadros import recorrer


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archivo")
    ap.add_argument("prefijo")
    a = ap.parse_args()
    video = audio = 0
    with open(a.archivo, "rb") as f, \
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as datos, \
            open(a.prefijo + ".h265", "xb") as fv, open(a.prefijo + ".alaw", "xb") as fa:
        for p, tipo, cab, largo in recorrer(datos):
            fin = p + cab + largo
            if fin > len(datos):
                break
            if tipo != 0xFC and not video:
                continue
            if tipo == 0xFA:
                fa.write(datos[p + cab:fin])
                audio += largo
            else:
                fv.write(datos[p + cab:fin])
                video += 1
    print(f"{video} cuadros de video, {audio} bytes de audio ({audio / 8000:.2f} s)")


if __name__ == "__main__":
    main()
