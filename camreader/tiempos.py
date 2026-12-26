"""Asignación de tiempos a los cuadros de video y detección de huecos.

Solo los cuadros I traen fecha, y con resolución de 1 s. La posición de cada cuadro
sale de contarlos al fps nominal; la fecha se usa para notar que falta video.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

# La fecha está truncada a segundos: una diferencia menor a esto no prueba nada.
TOLERANCIA = 1.5


@dataclass(frozen=True)
class Hueco:
    desde: datetime
    segundos: float  # negativo si el reloj de la cámara retrocedió


class Reloj:
    """Lleva la hora estimada de cada cuadro de video, en orden de aparición."""

    def __init__(self):
        self.fps = None
        self._ancla = None
        self._n = 0
        self.huecos = []

    def avanzar(self, fecha=None, fps=None):
        """Registra un cuadro y devuelve su hora, o None si aún no hubo cuadro I."""
        if fecha is not None:
            if self._ancla is None:
                self._ancla, self.fps, self._n = fecha, fps, 0
            else:
                esperado = self.hora()
                dif = (fecha - esperado).total_seconds()
                if abs(dif) > TOLERANCIA:
                    self.huecos.append(Hueco(esperado, dif))
                    self._ancla, self._n = fecha, 0
                elif fps != self.fps:
                    self._ancla, self._n = esperado, 0
                self.fps = fps
        if self._ancla is None:
            return None
        hora = self.hora()
        self._n += 1
        return hora

    def hora(self):
        """Hora prevista para el próximo cuadro."""
        return self._ancla + timedelta(seconds=self._n / self.fps)
