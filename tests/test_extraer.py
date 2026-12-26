import io
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import timedelta

from camreader.extraer import ErrorExtraccion, extraer, planificar
from xmwfs import sinteticos as s
from xmwfs.wfs import Grabacion

SEG = timedelta(seconds=1)


class Falsa:
    """Tarjeta de mentira: cada grabación tiene sus bytes en memoria."""

    tam_bloque = 1 << 20

    def __init__(self, *partes):  # (segundo inicial, segundo final, bytes)
        self._datos = {}
        self.grabs = []
        for n, (a, b, datos) in enumerate(partes):
            g = Grabacion((n,), s.BASE + a * SEG, s.BASE + b * SEG, 3, 0, True)
            self._datos[g] = datos
            self.grabs.append(g)

    def datos(self, g):
        yield self._datos[g]


def tramo(a, b, audio=1000, i=None, p=None):
    """Video de los segundos a..b: un cuadro I cada 4 s a 12 fps, más el audio."""
    res = b""
    for t in range(a, b, 4):
        for k in range(48):
            res += (s.cuadro_i(s.BASE + t * SEG, i or b"\0\0\0\1\x40" + b"i" * 50) if k == 0
                    else s.cuadro_p(p[k - 1] if p else b"p" * 30))
            if k % 12 < 8 and audio:
                res += s.audio(b"\x55" * audio)
    return res


class TestPlan(unittest.TestCase):
    def plan(self, tarjeta, desde=None, hasta=None):
        audio = io.BytesIO()
        p = planificar(tarjeta, tarjeta.grabs, desde and s.BASE + desde * SEG,
                       hasta and s.BASE + hasta * SEG, audio)
        # Pase lo que pase, el audio debe durar lo mismo que el video.
        self.assertEqual(len(audio.getvalue()), round(p.cuadros * 8000 / 12))
        return p, audio.getvalue()

    def test_une_sin_avisos(self):
        t = Falsa((0, 8, tramo(0, 8)), (8, 20, tramo(8, 20)))
        p, audio = self.plan(t)
        self.assertEqual((p.saltear, p.cuadros, p.avisos), (0, 240, []))
        self.assertNotIn(b"\xd5", audio)

    def test_recorta_al_rango(self):
        t = Falsa((0, 8, tramo(0, 8)), (8, 20, tramo(8, 20)))
        p, _ = self.plan(t, desde=10, hasta=17)
        self.assertEqual((p.saltear, p.cuadros), (96, 9 * 12))
        self.assertEqual(p.inicio, s.BASE + 8 * SEG)
        self.assertEqual(p.avisos, [])

    def test_avisa_huecos_y_extremos(self):
        t = Falsa((4, 8, tramo(4, 8)), (28, 32, tramo(28, 32)))
        p, _ = self.plan(t, desde=1, hasta=60)
        self.assertEqual(len(p.avisos), 3)
        self.assertIn("faltan 20 s", p.avisos[0])

    def test_hueco_anterior_al_rango_no_se_avisa(self):
        t = Falsa((0, 4, tramo(0, 4)), (28, 40, tramo(28, 40)))
        self.assertEqual(self.plan(t, desde=33, hasta=40)[0].avisos, [])

    def test_audio_faltante_se_completa_en_su_lugar(self):
        t = Falsa((0, 8, tramo(0, 8, audio=0)), (8, 12, tramo(8, 12)))
        _, audio = self.plan(t)
        self.assertEqual(audio, b"\xd5" * 64000 + b"\x55" * 32000)

    def test_rechaza_otro_codec(self):
        h264 = b"\0\0\0\1\x67" + b"i" * 50
        with self.assertRaisesRegex(ErrorExtraccion, "H.265"):
            self.plan(Falsa((0, 4, tramo(0, 4, i=h264))))

    def test_rango_vacio(self):
        with self.assertRaises(ErrorExtraccion):
            self.plan(Falsa((0, 4, tramo(0, 4))), hasta=-1)


@unittest.skipUnless(shutil.which("ffmpeg"), "falta ffmpeg")
class TestFfmpeg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Video generado por ffmpeg: 48 cuadros H.265, el primero IDR y sin cuadros B.
        r = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=128x96:r=12:d=4",
             "-c:v", "libx265", "-pix_fmt", "yuv420p", "-x265-params",
             "log-level=none:bframes=0:keyint=48:min-keyint=48:scenecut=0:"
             "open-gop=0:info=0:aud=0:slices=1:repeat-headers=1", "-f", "hevc", "-"],
            capture_output=True)
        if r.returncode:
            raise unittest.SkipTest("ffmpeg sin libx265")
        nals = [b"\0\0\0\1" + n for n in re.split(rb"\x00?\x00\x00\x01", r.stdout) if n]
        cls.i, cls.p = b"".join(nals[:-47]), nals[-47:]

    def probar(self, editable):
        t = Falsa((0, 4, tramo(0, 4, i=self.i, p=self.p)),
                  (4, 12, tramo(4, 12, i=self.i, p=self.p)))
        with tempfile.TemporaryDirectory() as d:
            args = (t, t.grabs, d, s.BASE + 1 * SEG, s.BASE + 10 * SEG, editable)
            ruta, plan = extraer(*args)
            self.assertEqual(plan.avisos, [])
            self.assertEqual(os.listdir(d), [ruta.name])  # no quedan temporales
            r = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-f", "null", "-"],
                               capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stderr), (0, ""))
            with self.assertRaises(ErrorExtraccion):
                extraer(*args)  # nunca sobrescribe
            return ruta.name

    def test_copia(self):
        self.assertEqual(self.probar(False), "2020-01-01_10-00-00_a_10-00-10.mp4")

    def test_editable(self):
        self.assertEqual(self.probar(True),
                         "2020-01-01_10-00-01_a_10-00-10_editable.mp4")


if __name__ == "__main__":
    unittest.main()
