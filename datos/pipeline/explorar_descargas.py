"""Exploración puntual: descarga ficheros de fuentes nuevas a `datos/exploracion/descargas/` para estudiar su
formato antes de escribir el lector (el entorno de Claude no llega a esas webs; GitHub Actions sí).

08/12/2026: informe de cinemómetros de la DGT (PDF), ficha del NAP y mapa de la DGT. 21/11/2026: calles Iparraguirre y Gran Vía de Bilbao. 20/11/2026: geometría alrededor de la cabina Derio Loiu. 19/11/2026: radares fijos del Servei Català de Trànsit (Cataluña no está en el fichero de la DGT) y radares fijos
municipales de Madrid (datos abiertos del Ayuntamiento).
"""
import sys
import urllib.request
from pathlib import Path

SALIDA = Path(sys.argv[1] if len(sys.argv) > 1 else "datos/exploracion/descargas")
UA = {"User-Agent": "avisos-radares/1.0 (https://github.com/unaitxo1986/avisos-radares)"}
DESCARGAS = {
    # 08/12/2026: el XML de radares del NAP de la DGT sigue con fecha 18/12/2025 y no trae radares nuevos (el de
    # tramo de Saltacaballo, A-8 en Castro Urdiales, funciona desde el 6/9/2025). La DGT publica en su web un
    # informe de cinemómetros en PDF más reciente (03/08/2026, con los dos tramos de Saltacaballo), sin
    # coordenadas. Se bajan el PDF, la ficha del conjunto del NAP (por si hay otro recurso más nuevo) y el mapa
    # de la DGT (etraffic), que podría dar las coordenadas de los radares nuevos.
    "dgt_informe_cinemometros.pdf": "https://www.dgt.es/export/sites/web-DGT/.galleries/downloads/conoce-el-estado-del-trafico/informacion-e-incidencias-de-trafico/INFORME_CINEMOMETROS_WEB_OK_20260803_extra.pdf",
    "dgt_nap_ficha.html": "https://nap.dgt.es/dataset/radares-fijos-dgt",
    "dgt_nap_v3.xml": "https://nap.dgt.es/datex2/v3/dgt/PredefinedLocationsPublication/radares/content.xml",
    "dgt_web_incidencias.html": "https://www.dgt.es/conoce-el-estado-del-trafico/informacion-e-incidencias-de-trafico/",
    "dgt_web_radares.html": "https://www.dgt.es/conoce-el-estado-del-trafico/informacion-e-incidencias-de-trafico/radares/",
    "dgt_etraffic_radares.json": "https://infocar.dgt.es/etraffic/BuscarElementos?latNS=44&longNS=5&latSW=27&longSW=-19&zoom=6&accion=getElementos&Camaras=false&SensoresTrafico=false&SensoresMeteorologico=false&Paneles=false&Radares=true&IncidenciasRETENCION=false&IncidenciasOBRAS=false&IncidenciasMETEOROLOGICA=false&IncidenciasPUERTOS=false&IncidenciasOTROS=false&IncidenciasEVENTOS=false&IncidenciasRESTRICCIONES=false&niveles=false&caracter=acontecimiento",
    "dgt_etraffic_cantabria.json": "https://infocar.dgt.es/etraffic/BuscarElementos?latNS=43.40&longNS=-3.10&latSW=43.30&longSW=-3.30&zoom=12&accion=getElementos&Camaras=false&SensoresTrafico=false&SensoresMeteorologico=false&Paneles=false&Radares=true&IncidenciasRETENCION=false&IncidenciasOBRAS=false&IncidenciasMETEOROLOGICA=false&IncidenciasPUERTOS=false&IncidenciasOTROS=false&IncidenciasEVENTOS=false&IncidenciasRESTRICCIONES=false&niveles=false&caracter=acontecimiento",
    "dgt_etraffic_pagina.html": "https://infocar.dgt.es/etraffic/",
    # 21/11/2026: semáforo en rojo que Unai ha visto bajando por Iparraguirre justo al llegar a Gran Vía (Bilbao):
    # geometría de las dos calles en OpenStreetMap (Overpass) para situar la cámara y su línea de aproximación.
    "iparraguirre_osm.json": "https://overpass-api.de/api/interpreter?data=%5Bout%3Ajson%5D%5Btimeout%3A90%5D%3Barea%5B%22name%22%3D%22Bilbao%22%5D%5B%22admin_level%22%3D%228%22%5D-%3E.a%3B%28way%28area.a%29%5B%22highway%22%5D%5B%22name%22~%22Iparra%28g%7Cgu%29irre%22%2Ci%5D%3Bway%28area.a%29%5B%22highway%22%5D%5B%22name%22~%22Gran%20V%5Bi%C3%AD%5Da%7CKale%20Nagusia%22%2Ci%5D%3B%29%3Bout%20geom%20tags%3B",
    # 20/11/2026: cabina "Derio Loiu" (N-637 ramal R-02) que avisó a Unai yendo hacia Bilbao: carreteras de
    # OpenStreetMap en unos 600 x 600 m alrededor de la cabina (43.286086, -2.892918).
    "loiu_osm.json": "https://api.openstreetmap.org/api/0.6/map.json?bbox=-2.8965,43.2834,-2.8890,43.2888",
}


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    for nombre, url in DESCARGAS.items():
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                datos = r.read(3_000_000)
                tipo = r.headers.get("Content-Type", "")
            (SALIDA / nombre).write_bytes(datos)
            muestra = datos[:400].decode("utf-8", "replace").replace("\n", " ")
            print(f"::notice title=Descargado {nombre}::{len(datos)} bytes, {tipo} || {muestra}")
        except Exception as e:
            print(f"::warning title=Fallo {nombre}::{url}: {e}")


if __name__ == "__main__":
    main()
