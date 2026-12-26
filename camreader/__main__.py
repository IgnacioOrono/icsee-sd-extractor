"""Línea de comandos: python -m camreader extract TARJETA -o salida/"""
import argparse
import sys
from datetime import datetime

from xmwfs.wfs import ErrorFormato, Fuente, Tarjeta

from .extraer import ErrorExtraccion, extraer


def _fecha(texto):
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(texto, formato)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"fecha inválida {texto!r}: usá 'AAAA-MM-DD HH:MM'")


def _parte(texto):
    ruta, sep, offset = texto.rpartition("@")
    if not sep or not offset.isdigit():
        raise argparse.ArgumentTypeError("formato esperado: RUTA@OFFSET_EN_BYTES")
    return ruta, int(offset)


def _progreso(etapa, n, total):
    """Muestra el avance en una sola línea que se va reescribiendo."""
    detalle = f" {n}/{total}" if n else "..."
    print(f"\r{etapa}{detalle:<20}", end="", file=sys.stderr, flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="camreader", description="Extrae video de "
                                 "tarjetas SD de cámaras iCSee/XMEye (solo lectura).")
    sub = ap.add_subparsers(dest="orden", required=True)
    ex = sub.add_parser("extract", help="extrae un rango horario a un único MP4")
    ex.add_argument("tarjeta", help="dispositivo o imagen de la tarjeta")
    ex.add_argument("-o", "--salida", default="salida")
    ex.add_argument("--desde", type=_fecha, metavar="'AAAA-MM-DD HH:MM'")
    ex.add_argument("--hasta", type=_fecha, metavar="'AAAA-MM-DD HH:MM'")
    ex.add_argument("--editable", action="store_true",
                    help="recodifica a H.264 con corte exacto (más lento)")
    ex.add_argument("--separados", action="store_true",
                    help="un archivo por grabación en lugar de uno solo")
    ex.add_argument("--parte", type=_parte, action="append", default=[],
                    metavar="RUTA@OFFSET", help="muestra parcial adicional")
    a = ap.parse_args(argv)
    if a.desde and a.hasta and a.desde >= a.hasta:
        ap.error("--desde tiene que ser anterior a --hasta")
    if not (a.desde or a.hasta or a.separados):
        ap.error("indicá --desde y/o --hasta, o usá --separados para extraer todo")

    fallos = 0
    try:
        with Fuente([(a.tarjeta, 0)] + a.parte) as fuente:
            tarjeta = Tarjeta(fuente)
            grabaciones = tarjeta.videos(a.desde, a.hasta)
            if not grabaciones:
                raise ErrorExtraccion("no hay grabaciones en el rango pedido")
            print(f"{len(grabaciones)} grabaciones en el rango")
            grupos = [[g] for g in grabaciones] if a.separados else [grabaciones]
            for grupo in grupos:
                # Por separado, el rango elige grabaciones enteras y no las recorta.
                rango = (None, None) if a.separados else (a.desde, a.hasta)
                try:
                    ruta, plan = extraer(tarjeta, grupo, a.salida, *rango, a.editable,
                                         _progreso if sys.stderr.isatty() else None)
                    if sys.stderr.isatty():
                        print(file=sys.stderr)
                except ErrorExtraccion as e:
                    print(f"\nerror: {grupo[0].inicio}: {e}", file=sys.stderr)
                    fallos += 1
                    continue
                print(f"{ruta}  ({plan.inicio:%F %T} a {plan.fin:%F %T}, {plan.fps} fps)")
                for aviso in plan.avisos:
                    print(f"  aviso: {aviso}")
    except (ErrorExtraccion, ErrorFormato, EOFError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
