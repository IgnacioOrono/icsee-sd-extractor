#!/bin/bash
# Lanzador: permite ejecutar camreader desde cualquier carpeta, también con sudo.
aqui="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHONPATH="$aqui" exec python3 -B -m camreader extract "$@"
