#!/usr/bin/env python3
"""Lista y valida las fotos JPEG de un bloque del flujo 2.

Uso: python3 scripts/leer_fotos.py muestras/flujo2_bloque14996.bin

El bloque empieza con un directorio de entradas de 64 bytes (fecha, offset, largo) y
cada foto tiene además su cabecera 00 00 01 FE. Se comparan ambas fuentes y se
decodifica cada JPEG con ffmpeg en memoria, sin escribir imágenes a disco.
"""
import argparse
import struct
import subprocess

from recorrer_cuadros import fecha

ENTRADA = 64
CAB = 16


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archivo")
    a = ap.parse_args()
    with open(a.archivo, "rb") as f:
        d = f.read()
    fin_dir = struct.unpack_from("<I", d, 4)[0]  # la primera foto sigue al directorio
    fotos, malas, fin = [], 0, fin_dir
    for e in range(0, fin_dir, ENTRADA):
        t, off, largo = struct.unpack_from("<III", d, e)
        # Las entradas libres están en FF; más allá puede haber restos sin sentido.
        if t == 0xFFFFFFFF or not largo or off + largo > len(d):
            break
        t2, largo2 = struct.unpack_from("<II", d, off + 8)
        jpeg = d[off + CAB:off + largo]
        ok = (d[off:off + 4] == b"\0\0\1\xfe" and t == t2 and largo == largo2 + CAB
              and off == fin and jpeg[:2] == b"\xff\xd8" and jpeg[-2:] == b"\xff\xd9")
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "mjpeg", "-i", "-",
                            "-f", "null", "-"], input=jpeg, capture_output=True)
        ok = ok and r.returncode == 0 and not r.stderr
        malas += not ok
        fin = off + largo
        fotos.append((t, off, jpeg))
    print(f"directorio: {fin_dir // ENTRADA} entradas, {len(fotos)} usadas, {malas} malas")
    if not fotos:
        return
    print("primera:", fecha(fotos[0][0]), " última:", fecha(fotos[-1][0]))
    print(f"fin de la última foto: 0x{fin:x} = {-(-fin // 512)} sectores (redondeado)")
    r = subprocess.run(["ffprobe", "-v", "error", "-f", "mjpeg", "-show_entries",
                        "stream=codec_name,width,height", "-of", "csv=p=0", "-"],
                       input=fotos[0][2], capture_output=True, text=False)
    print("formato:", r.stdout.decode().strip())


if __name__ == "__main__":
    main()
