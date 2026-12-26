"""xmwfs: lectura del formato WFS0.4 de las tarjetas SD de cámaras Xiongmai."""
from .cuadros import AUDIO, Cuadro, Danio, I, P, leer_cuadros
from .wfs import ErrorFormato, Fuente, Grabacion, Tarjeta

__version__ = "0.1.0"
__all__ = ["AUDIO", "Cuadro", "Danio", "ErrorFormato", "Fuente", "Grabacion", "I", "P",
           "Tarjeta", "leer_cuadros"]
