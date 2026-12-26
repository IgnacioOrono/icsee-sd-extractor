import unittest

from xmwfs.cuadros import AUDIO, I, P, Danio, leer_cuadros
from xmwfs import sinteticos as s


def partir(datos, n):
    return [datos[i:i + n] for i in range(0, len(datos), n)]


def tipos(res):
    return ["D" if isinstance(c, Danio) else c.tipo for c in res]


class TestCuadros(unittest.TestCase):
    flujo = s.cuadro_i(s.BASE) + s.audio() + s.cuadro_p() + s.audio()

    def test_igual_con_cualquier_particion(self):
        entero = list(leer_cuadros([self.flujo]))
        self.assertEqual(tipos(entero), [I, AUDIO, P, AUDIO])
        self.assertEqual((entero[0].fecha, entero[0].fps), (s.BASE, 12))
        self.assertEqual(entero[2].payload, b"p" * 30)
        for n in range(1, 60):
            self.assertEqual(list(leer_cuadros(partir(self.flujo, n))), entero, n)

    def test_relleno_final_no_es_danio(self):
        for relleno in (bytes(300), b"\xff" * 300, b"\xff" * 1000):
            for n in (1, 50, 10000):
                res = list(leer_cuadros(partir(self.flujo + relleno, n)))
                self.assertEqual(tipos(res), [I, AUDIO, P, AUDIO])

    def test_resincroniza_tras_basura(self):
        basura = b"\x77" * 100
        for n in (1, 7, 64, 10000):
            res = list(leer_cuadros(partir(basura + self.flujo, n)))
            self.assertEqual(res[0], Danio(0, 100))
            self.assertEqual(tipos(res[1:]), [I, AUDIO, P, AUDIO])

    def test_largo_corrupto_no_se_come_los_siguientes(self):
        malo = bytearray(s.cuadro_p())
        malo[4] = 45  # el largo real es 30
        for n in (1, 13, 10000):
            res = list(leer_cuadros(partir(s.audio() + malo + self.flujo, n)))
            self.assertEqual(tipos(res), [AUDIO, "D", I, AUDIO, P, AUDIO])
            self.assertEqual(res[1], Danio(48, len(malo)))

    def test_cuadro_cortado_al_final(self):
        res = list(leer_cuadros([self.flujo + s.cuadro_p()[:20]]))
        self.assertEqual(tipos(res), [I, AUDIO, P, AUDIO, "D"])

    def test_flujo_largo(self):
        # Supera el umbral de descarte del buffer.
        uno = s.cuadro_p(b"z" * 50000)
        res = list(leer_cuadros(partir(uno * 60, 4096)))
        self.assertEqual(tipos(res), [P] * 60)
