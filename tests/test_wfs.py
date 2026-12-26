import os
import struct
import tempfile
import unittest
from datetime import timedelta

from xmwfs.wfs import ErrorFormato, Fuente, Tarjeta, decodificar_fecha
from xmwfs import sinteticos as s

SEG = timedelta(seconds=1)


class TestWFS(unittest.TestCase):
    def abrir(self, *partes):
        """partes: (bytes, offset). Escribe cada una en un archivo temporal."""
        rutas = []
        for datos, inicio in partes:
            fd, ruta = tempfile.mkstemp()
            self.addCleanup(os.unlink, ruta)
            with os.fdopen(fd, "wb") as f:
                f.write(datos)
            rutas.append((ruta, inicio))
        fuente = Fuente(rutas)
        self.addCleanup(fuente.cerrar)
        return Tarjeta(fuente)

    def imagen(self):
        # Grabación en los bloques 2 -> 5; el 3 es de fotos, intercalado.
        b = s.BASE
        regs = {2: s.registro(2, 1, 0, 5, b, b + 8 * SEG, 1, 2),
                5: s.registro(1, 1, 2, 0, b + 4 * SEG, b + 8 * SEG, 1, 2),
                3: s.registro(2, 0, 0, 0, b, b + 9 * SEG, 1, 3, flujo=2),
                6: s.registro(2, 0, 0, 0, b + 8 * SEG, b + 20 * SEG, 2, 6)}
        return s.tarjeta(regs, {2: b"A" * s.TAM, 5: b"B" * 512 + b"VIEJO" * 100,
                                6: b"C" * 1024})

    def test_sigue_la_lista_y_descarta_restos(self):
        t = self.abrir((self.imagen(), 0))
        g = t.videos()[0]
        self.assertEqual(g.bloques, (2, 5))
        self.assertTrue(g.completa)
        self.assertEqual(b"".join(t.datos(g)), b"A" * s.TAM + b"B" * 512)

    def test_rango(self):
        t = self.abrir((self.imagen(), 0))
        self.assertEqual(len(t.videos()), 2)  # sin las fotos
        corte = s.BASE + 8 * SEG
        self.assertEqual([g.bloques for g in t.videos(hasta=corte)], [(2, 5)])
        self.assertEqual([g.bloques for g in t.videos(desde=corte)], [(6,)])

    def test_enlace_roto_marca_incompleta(self):
        img = self.imagen()
        struct.pack_into("<I", img, s.INDICE + 5 * 32 + 4, 9)  # "anterior" falso
        g = self.abrir((img, 0)).videos()[0]
        self.assertEqual((g.bloques, g.completa), ((2,), False))

    def test_usa_la_cabecera_de_respaldo(self):
        img = self.imagen()
        img[0x3000:0x3200] = b"\xff" * 512
        self.assertEqual(len(self.abrir((img, 0)).videos()), 2)

    def test_muestras_parciales(self):
        img = self.imagen()
        corte = s.DATOS + 6 * s.TAM
        t = self.abrir((img[:s.DATOS], 0), (img[corte:], corte))
        self.assertEqual(b"".join(t.datos(t.videos()[1])), b"C" * 1024)
        with self.assertRaises(EOFError):
            list(t.datos(t.videos()[0]))

    def test_rechaza_otro_formato(self):
        for datos, mensaje in ((bytes(4096), "no es una tarjeta WFS0.4"),
                               (b"WFS0.5" + bytes(4090), "versión no soportada: WFS0.5"),
                               (b"WFS0.4" + bytes(4090), "falta la marca XM")):
            with self.assertRaisesRegex(ErrorFormato, mensaje):
                self.abrir((datos, 0))

    def test_rechaza_geometria_invalida(self):
        img = self.imagen()
        for cab in (0x3000, 0x4400):
            img[cab:cab + 512] = bytes(512)
        with self.assertRaisesRegex(ErrorFormato, "geometría"):
            self.abrir((img, 0))

    def test_fecha(self):
        self.assertEqual(decodificar_fecha(s.empaquetar(s.BASE)), s.BASE)
        self.assertIsNone(decodificar_fecha(0))
