"""Pruebas del lector del informe de cinemómetros de la DGT (PDF) y de la ubicación por punto kilométrico
(08/12/2026). Sin red: un PDF mínimo con la misma forma que el real (texto por celdas con `Tm` y `TJ`, fuentes
WinAnsi, flujo comprimido con zlib, cabecera solo en la primera página) y servicios simulados.
"""
import unittest
import zlib

from datos.pipeline import dgt_informe as di


def _celda(x, y, texto, negrita=False):
    t = texto.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return (b"q\r\nBT\r\n/" + (b"F1" if negrita else b"F2") + b" 7.56 Tf\r\n1 0 0 1 %.2f %.2f Tm\r\n[(" % (x, y)
            + t + b")] TJ\r\nET\r\nQ\r\n")


def _fila(y, prov, car, tipo, pk, sentido, largo=None):
    b = (_celda(52.32, y, prov) + _celda(134.06, y, car) + _celda(234.65, y, tipo) + _celda(306.41, y, pk)
         + _celda(355.27, y, sentido) + _celda(486.7, y, "03/08/2026"))
    if largo:
        b += _celda(301.37, y - 9.96, f"({largo} m)")
    return b


def _pdf(paginas):
    """PDF mínimo: un objeto con flujo comprimido por página (no hace falta el árbol de páginas)."""
    out = b"%PDF-1.5\n"
    for n, contenido in enumerate(paginas, 1):
        z = zlib.compress(contenido)
        out += b"%d 0 obj\n<</Filter/FlateDecode/Length %d>>stream\r\n" % (n, len(z)) + z + b"\r\nendstream\nendobj\n"
    return out + b"%%EOF\n"


def _informe():
    cab = b"".join(_celda(x, 779.76, t, True) for x, t in (
        (52.32, "PROVINCIA"), (134.06, "CARRETERA"), (234.65, "TIPO"), (312.91, "PK"), (355.27, "SENTIDO"),
        (407.71, "FECHA_ACTUALIZACION_INFORME")))
    p1 = (cab + _fila(769.8, "Albacete", "A-31", "Radar Fijo", "50.601", "Creciente")
          + _fila(759.84, "Albacete", "CM-220", "Radar Móvil", "17.300 - 34.800", "Ambos")
          + _fila(749.88, "Cantabria", "A-8", "Radar Tramo", "140.425", "Decreciente", "5.839")
          + _fila(729.80, "Cantabria", "A-8", "Radar Fijo", "143.7", "Decreciente"))
    p2 = (_fila(779.76, "Cantabria", "A-8", "Radar Tramo", "146.98", "Creciente", "6.368")
          + _fila(759.70, "Coruña, A", "AC-552", "Radar Tramo", "27.3", "Creciente", "1.018")
          + _fila(739.62, "Burgos", "N-I", "Radar Fijo", "301", "Creciente"))
    return _pdf([p1, p2])


class LecturaPDF(unittest.TestCase):
    def test_filas(self):
        f = di.filas(_informe())
        self.assertEqual(len(f), 6)  # el móvil no entra
        self.assertEqual(f[0], {"provincia": "Albacete", "carretera": "A-31", "tipo": "fijo", "pk_m": 50601,
                                "largo_m": None, "sentido": "creciente", "fecha": "03/08/2026"})
        tramo = [x for x in f if x["tipo"] == "tramo" and x["pk_m"] == 140425][0]
        self.assertEqual(tramo["largo_m"], 5839)  # la longitud va en la línea de debajo
        self.assertEqual(tramo["sentido"], "decreciente")
        self.assertIn("Coruña, A", [x["provincia"] for x in f])  # acentos (WinAnsi) y comas

    def test_inicio_tramo(self):
        f = di.filas(_informe())
        dec = [x for x in f if x["pk_m"] == 140425][0]
        cre = [x for x in f if x["pk_m"] == 146980][0]
        self.assertEqual(di.inicio_tramo(dec), 146264)  # decreciente: el inicio está más adelante
        self.assertEqual(di.inicio_tramo(cre), 140612)

    def test_no_es_pdf(self):
        with self.assertRaises(di.ErrorInforme):
            di.filas(b"<html>")

    def test_sin_cabecera(self):
        with self.assertRaises(di.ErrorInforme):
            di.filas(_pdf([_fila(700, "Albacete", "A-31", "Radar Fijo", "50.601", "Creciente")]))

    def test_buscar_url(self):
        html = ('<a href="/export/sites/web-DGT/.galleries/downloads/x/INFORME_CINEMOMETROS_WEB_OK_20260301.pdf">a</a>'
                '<a href="/export/sites/web-DGT/.galleries/downloads/x/INFORME_CINEMOMETROS_WEB_OK_20260803_extra.pdf">')
        self.assertEqual(di.buscar_url(html), "https://www.dgt.es/export/sites/web-DGT/.galleries/downloads/x/"
                                              "INFORME_CINEMOMETROS_WEB_OK_20260803_extra.pdf")
        self.assertIsNone(di.buscar_url("<html></html>"))


class Comparacion(unittest.TestCase):
    def _xml(self):
        return [
            {"id": "dgt-1", "tipo": "fijo", "carretera": "A-31", "pk_m": 50600, "sentido_oficial": "creciente"},
            {"id": "dgt-2", "tipo": "fijo", "carretera": "A-8", "pk_m": 143700, "sentido_oficial": "decreciente"},
            {"id": "dgt-3", "tipo": "fijo", "carretera": "N-1", "pk_m": 300700, "sentido_oficial": "creciente"},
            {"id": "dgt-4", "tipo": "tramo", "carretera": "AC-552", "pk_m": 26282, "pk_fin_m": 27300,
             "sentido_oficial": "creciente"},
        ]

    def test_faltan(self):
        f = di.filas(_informe())
        faltan = di.faltan(f, self._xml())
        # Faltan los dos tramos de Saltacaballo. N-I 301 es N-1 300,7 con el kilometraje cambiado (mismo sentido,
        # a 300 m) y AC-552 coincide en inicio y fin.
        self.assertEqual(sorted((x["carretera"], x["pk_m"]) for x in faltan), [("A-8", 140425), ("A-8", 146980)])

    def test_sentido_distinto_no_empareja(self):
        f = [{"provincia": "x", "carretera": "A-8", "tipo": "fijo", "pk_m": 143700, "largo_m": None,
              "sentido": "creciente", "fecha": None}]
        self.assertEqual(len(di.faltan(f, self._xml())), 1)

    def test_norma_carretera(self):
        self.assertEqual(di.norma_carretera("N-IV"), "N-4")
        self.assertEqual(di.norma_carretera("A-6 BUS-VAO"), "A-6")
        self.assertEqual(di.norma_carretera("Ma-13A"), "MA-13A")

    def test_ident_y_radares(self):
        f = di.filas(_informe())
        faltan = di.faltan(f, self._xml())
        copia = {"url": "https://www.dgt.es/x.pdf", "faltan": [
            {"fila": faltan[0], "id": di.ident(faltan[0]), "pos": [43.36, -3.20, "a"], "pos_fin": [43.33, -3.27, "b"]},
            {"fila": faltan[1], "id": di.ident(faltan[1]), "pos": None, "pos_fin": None},
        ]}
        r = di.radares(copia)
        self.assertEqual(len(r), 1)  # sin posición no se publica
        self.assertEqual(r[0]["tipo"], "tramo")
        self.assertTrue(r[0]["id"].startswith("dgti-A-8-"))
        self.assertEqual(r[0]["fuente"], "dgt")
        self.assertEqual(r[0]["enlace_oficial"], "https://www.dgt.es/x.pdf")
        self.assertEqual((r[0]["pk_m"], r[0]["pk_fin_m"]), (di.inicio_tramo(faltan[0]), faltan[0]["pk_m"]))


class ServiciosFalsos:
    """Hitos de una carretera recta hacia el este (un km cada 0,0124° de longitud a 43,3° de latitud)."""

    def __init__(self, otra=False):
        self.otra = otra

    def punto_km(self, carretera, km):
        lon = -3.5 + km * 0.0123536
        pts = [{"lat": 43.3, "lon": lon, "dir": f"{carretera} km {km} (Pueblo)"},
               {"lat": 43.30005, "lon": lon, "dir": f"{carretera} km {km} (Pueblo)"},
               {"lat": 40.0, "lon": -1.0, "dir": f"A-4 km {km} (Otro)"}]  # otra carretera: se ignora
        if self.otra:  # misma carretera con el mismo nombre en otro sitio
            pts.append({"lat": 39.5, "lon": 2.9 + km * 0.0116, "dir": f"{carretera} km {km} (Isla)"})
        return pts

    def ruta_geom(self, o, rumbo, d):
        return {"dist": round(di._dist(o, d)), "puntos": [list(o), list(d)]}


class Ubicar(unittest.TestCase):
    def test_fraccion_de_km(self):
        p = di.ubicar(ServiciosFalsos(), "A-8", 140425)
        a = di.ubicar(ServiciosFalsos(), "A-8", 140000)
        self.assertAlmostEqual(di._dist(a, p), 425, delta=5)
        self.assertAlmostEqual(p[0], 43.300025, places=4)

    def test_dos_sitios_con_el_mismo_nombre(self):
        # Con dos parejas de hitos (península e isla), las dos valen como pareja; el resultado tiene que ser
        # una de ellas, no un punto entre las dos.
        p = di.ubicar(ServiciosFalsos(otra=True), "MA-20", 1900)
        self.assertTrue(abs(p[0] - 43.3) < 0.01 or abs(p[0] - 39.5) < 0.01)

    def test_decreciente_por_la_otra_calzada(self):
        # Con sentido decreciente la ruta va de N+1 a N: el punto sale a la misma distancia del hito N.
        p = di.ubicar(ServiciosFalsos(), "A-8", 140425, "decreciente")
        a = di.ubicar(ServiciosFalsos(), "A-8", 140000)
        self.assertAlmostEqual(di._dist(a, p), 425, delta=10)
        self.assertIn("decreciente", p[2])

    def test_sin_hitos(self):
        class Vacio:
            def punto_km(self, c, k):
                return []
        self.assertIsNone(di.ubicar(Vacio(), "XX-1", 1500))


if __name__ == "__main__":
    unittest.main()
