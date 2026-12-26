import unittest
from datetime import timedelta

from camreader.tiempos import Reloj
from xmwfs import sinteticos as s

SEG = timedelta(seconds=1)


class TestReloj(unittest.TestCase):
    def correr(self, fechas, por_grupo=48):
        r, horas = Reloj(), []
        for f in fechas:
            horas.append(r.avanzar(f, 12))
            horas += [r.avanzar() for _ in range(por_grupo - 1)]
        return r, horas

    def test_continuo_sin_huecos(self):
        r, h = self.correr([s.BASE + 4 * k * SEG for k in range(20)])
        self.assertEqual(r.huecos, [])
        self.assertAlmostEqual((h[-1] - h[0]).total_seconds(), 959 / 12, places=3)

    def test_tolera_redondeo_de_un_segundo(self):
        r, _ = self.correr([s.BASE, s.BASE + 5 * SEG, s.BASE + 8 * SEG])
        self.assertEqual(r.huecos, [])

    def test_detecta_hueco_y_retroceso(self):
        r, h = self.correr([s.BASE, s.BASE + 14 * SEG, s.BASE])
        self.assertEqual([x.segundos for x in r.huecos], [10, -18])
        self.assertEqual(h[48], s.BASE + 14 * SEG)

    def test_sin_cuadro_i_no_hay_hora(self):
        self.assertIsNone(Reloj().avanzar())
