#!/usr/bin/env python3
"""Lee y valida la tabla de índice WFS0.4 del principio de la tarjeta.

Uso: python3 scripts/leer_indice.py muestras/inicio.bin [--listar N]

Solo lee. Valida que cada grabación forme una lista enlazada coherente (anterior,
siguiente, secuencia y bloque inicial), que es lo que respalda los campos deducidos.
"""
import argparse
import struct
from collections import Counter, namedtuple

from recorrer_cuadros import fecha

SECTOR = 512
CABECERA = 0x3000
ABIERTO = 0xFFFFFFFF  # "siguiente" de una grabación en curso
CONT, INI, INI_ALT, RESERVADO = 1, 2, 3, 0xFE

Reg = namedtuple("Reg", "marca tipo sec ant sig ini fin x20 ult primero x28 x30 flujo")
REG = struct.Struct("<BBHIIIIHHIHBB")


def leer(datos):
    """Devuelve (geometría, registros) a partir de los primeros MB de la tarjeta."""
    if datos[:6] != b"WFS0.4":
        raise SystemExit("no empieza con la firma WFS0.4")
    u32 = lambda off: struct.unpack_from("<I", datos, CABECERA + off)[0]
    geo = {"sector": u32(0x2C), "sectores_bloque": u32(0x30), "sector_mapa": u32(0x3C),
           "sector_indice": u32(0x44), "sector_datos": u32(0x48), "bloques": u32(0x4C)}
    base = geo["sector_indice"] * SECTOR
    return geo, [Reg(*REG.unpack_from(datos, base + i * REG.size))
                 for i in range(geo["bloques"])]


def cadena(regs, h):
    """Sigue la lista desde el bloque inicial h; devuelve (bloques, motivo de corte)."""
    bloques, i = [h], h
    while regs[i].sig not in (0, ABIERTO):
        j = regs[i].sig
        if j >= len(regs):
            return bloques, "siguiente fuera de rango"
        r = regs[j]
        if (r.tipo, r.ant, r.primero, r.sec) != (CONT, i, h, len(bloques)):
            return bloques, f"enlace incoherente en {j}"
        bloques.append(j)
        i = j
    if regs[i].sig == ABIERTO:
        return bloques, "abierta"
    return bloques, "ok" if len(bloques) - 1 == regs[h].sec else "cantidad distinta"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archivo")
    ap.add_argument("--listar", type=int, default=5, help="grabaciones a mostrar")
    a = ap.parse_args()
    with open(a.archivo, "rb") as f:
        datos = f.read(8 << 20)
    geo, regs = leer(datos)
    print("geometría:", geo)
    print("tipos:", dict(Counter(f"{r.tipo:02x}" for r in regs)))
    inicios = [i for i, r in enumerate(regs) if r.tipo in (INI, INI_ALT)]
    usados, estados = set(), Counter()
    for h in inicios:
        bloques, estado = cadena(regs, h)
        usados.update(bloques)
        estados[f"{regs[h].tipo:02x}/flujo {regs[h].flujo}: {estado}"] += 1
    print("cadenas:", dict(estados))
    huerfanos = [i for i, r in enumerate(regs) if r.tipo == CONT and i not in usados]
    print("continuaciones huérfanas:", len(huerfanos))
    base = geo["sector_mapa"] * SECTOR
    print("(mapa, tipo):", dict(Counter(
        (datos[base + i], f"{r.tipo:02x}") for i, r in enumerate(regs))))
    inicios.sort(key=lambda h: regs[h].ini)
    print("más vieja:", fecha(regs[inicios[0]].ini), "bloque", inicios[0])
    print("más nueva:", fecha(regs[inicios[-1]].ini), "bloque", inicios[-1])
    for h in inicios[:a.listar]:
        r = regs[h]
        print(f"  bloque {h:5d} flujo {r.flujo} {fecha(r.ini)} -> {fecha(r.fin)} "
              f"{r.sec + 1} bloques")


if __name__ == "__main__":
    main()
