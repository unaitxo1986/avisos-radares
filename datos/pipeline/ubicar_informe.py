"""Radares del informe de cinemómetros de la DGT que faltan en el XML del NAP, con su posición (08/12/2026).

Uso (solo librería estándar):
    python3 -I datos/pipeline/ubicar_informe.py               # descarga el informe y ubica lo que falte
    python3 -I datos/pipeline/ubicar_informe.py --pdf informe.pdf --sin-red

Pasos (detalle en `dgt_informe.py`):
1. Busca el enlace al informe más reciente en la página de la DGT de equipos de vigilancia y lo descarga
   (si falla, usa el último conocido; si tampoco, las filas de la copia guardada, y lo anota).
2. Lee los radares fijos y de tramo del PDF y los compara con la copia del XML (`datos/fuentes/dgt.xml.gz`).
3. Ubica por su punto kilométrico los que faltan (CartoCiudad y OSRM, con caché en `datos/cache/` y una
   petición por segundo). Las posiciones ya calculadas se reutilizan de la copia.
4. Escribe la copia `datos/fuentes/dgt_informe.json`, que lee `leer_fuentes.py`.

Si el PDF da cifras raras, no toca la copia (sigue la anterior) y sale con código 0 y un aviso: esta fuente
complementa al XML y su fallo no debe parar el proceso de datos.
"""
import argparse
import datetime
import gzip
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from datos.pipeline import dgt, dgt_informe as di  # noqa: E402
from datos.pipeline.servicios import Pendiente, Servicios  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
RUTA_COPIA = RAIZ / "fuentes" / "dgt_informe.json"
RUTA_XML = RAIZ / "fuentes" / "dgt.xml.gz"
AGENTE = "avisos-radares/0.1 (+https://github.com/unaitxo1986/avisos-radares)"
RANGO_FIJOS = (500, 1100)
RANGO_TRAMOS = (40, 300)
# Versión del método de ubicación: si cambia, se recalculan las posiciones guardadas que salieron en línea recta
# o sin posición (2: hitos por calzada, varios rumbos de salida para OSRM y ruta en el sentido del radar, 08/12/2026).
VERSION = 2


def _descargar(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read()


def _zona_ok(provincia, p):
    """La posición cae en la zona de su provincia (islas o península): evita confundir carreteras con el
    mismo nombre (MA-20 en Málaga y Ma-20 en Mallorca)."""
    la, lo = p[0], p[1]
    prov = (provincia or "").lower()
    if "baleares" in prov or "illes" in prov:
        return 38.5 <= la <= 40.2 and 1.1 <= lo <= 4.4
    if "palmas" in prov or "tenerife" in prov:
        return 27.5 <= la <= 29.5 and -18.3 <= lo <= -13.3
    if "ceuta" in prov or "melilla" in prov:
        return 35.2 <= la <= 36.0
    return 35.9 <= la <= 43.9 and -9.4 <= lo <= 3.4


def _avisar(nivel, titulo, texto):
    print(f"::{nivel} title={titulo}::{texto[:900]}")


def leer_informe(pdf_local, avisos):
    """(filas, url, usada_copia)."""
    if pdf_local:
        return di.filas(Path(pdf_local).read_bytes()), "fichero local", False
    url = None
    for pag in di.PAGINAS:
        try:
            url = di.buscar_url(_descargar(pag).decode("utf-8", "replace"))
        except OSError as e:
            avisos.append(f"no se pudo leer la página de la DGT {pag}: {e}")
        if url:
            break
    if not url:
        avisos.append("la página de la DGT no enlaza el informe de cinemómetros; se usa el último conocido")
        url = di.URL_CONOCIDA
    return di.filas(_descargar(url)), url, False


def comprobar(filas):
    n_f = sum(1 for f in filas if f["tipo"] == "fijo")
    n_t = sum(1 for f in filas if f["tipo"] == "tramo")
    p = []
    if not RANGO_FIJOS[0] <= n_f <= RANGO_FIJOS[1]:
        p.append(f"{n_f} radares fijos (esperado {RANGO_FIJOS})")
    if not RANGO_TRAMOS[0] <= n_t <= RANGO_TRAMOS[1]:
        p.append(f"{n_t} tramos (esperado {RANGO_TRAMOS})")
    return p


def ubicar_faltan(faltan, previas, serv, max_nuevas):
    """Lista [{fila, id, pos, pos_fin}] con las posiciones (lat, lon, detalle) o None."""
    out = []
    nuevas = 0
    cortado = False
    for f in faltan:
        i = di.ident(f)
        prev = previas.get(i)
        flojo = prev and (not prev.get("pos") or "línea recta" in str(prev.get("pos")) + str(prev.get("pos_fin")))
        if prev and prev.get("fila") == f and prev.get("intentado") and not (flojo and prev.get("v") != VERSION):
            out.append(prev)
            continue
        e = {"fila": f, "id": i, "pos": None, "pos_fin": None, "intentado": False, "v": VERSION}
        if nuevas >= max_nuevas or cortado:
            out.append(e)
            continue
        nuevas += 1
        try:
            if f["tipo"] == "fijo":
                p = di.ubicar(serv, f["carretera"], f["pk_m"], f["sentido"])
                e["pos"] = list(p) if p and _zona_ok(f["provincia"], p) else None
            else:
                ini = di.ubicar(serv, f["carretera"], di.inicio_tramo(f), f["sentido"])
                fin = di.ubicar(serv, f["carretera"], f["pk_m"], f["sentido"])
                if ini and fin and _zona_ok(f["provincia"], ini) and _zona_ok(f["provincia"], fin):
                    recta = di._dist(ini, fin)
                    # La recta entre las cámaras no puede ser más larga que el tramo ni mucho más corta.
                    if 0.4 * f["largo_m"] <= recta <= f["largo_m"] * 1.1 + 150:
                        e["pos"], e["pos_fin"] = list(ini), list(fin)
                    else:
                        e["motivo"] = f"recta entre cámaras {round(recta)} m frente a {f['largo_m']} m del tramo"
            e["intentado"] = True
        except (OSError, Pendiente) as ex:
            e["motivo"] = f"sin respuesta de los servicios: {ex}"[:200]
        except KeyboardInterrupt:  # cortado por tiempo (timeout -s INT): se guarda lo hecho
            cortado = True
            e["motivo"] = "cortado por tiempo; se sigue en la siguiente ejecución"
        out.append(e)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", help="PDF local en vez de descargar")
    ap.add_argument("--cache", default=str(RAIZ / "cache"))
    ap.add_argument("--copia", default=str(RUTA_COPIA))
    ap.add_argument("--sin-red", action="store_true", help="solo la caché de los servicios")
    ap.add_argument("--max-nuevas", type=int, default=400, help="radares nuevos que ubicar en esta ejecución")
    a = ap.parse_args(argv)

    ruta_copia = Path(a.copia)
    copia = json.loads(ruta_copia.read_text(encoding="utf-8")) if ruta_copia.exists() else {}
    avisos = []
    try:
        filas, url, usada_copia = leer_informe(a.pdf, avisos)
        problemas = comprobar(filas)
        if problemas:
            raise di.ErrorInforme("; ".join(problemas))
    except (di.ErrorInforme, OSError) as e:
        if not copia.get("filas"):
            _avisar("warning", "Informe DGT", f"no se pudo leer ({e}) y no hay copia: sin radares del informe")
            return 0
        filas, url, usada_copia = copia["filas"], copia.get("url"), True
        avisos.append(f"el informe de la DGT no se pudo leer ({e}); se usa la copia del {copia.get('leido')}")

    xml = dgt.leer(gzip.decompress(RUTA_XML.read_bytes()))
    faltan = di.faltan(filas, xml["radares"])
    previas = {e["id"]: e for e in copia.get("faltan", [])}
    serv = Servicios(a.cache, sin_red=a.sin_red)
    try:
        ubic = ubicar_faltan(faltan, previas, serv, a.max_nuevas)
    finally:
        serv.guardar()

    fechas = sorted({f.get("fecha") for f in filas if f.get("fecha")})
    sin = [e for e in ubic if not (e["pos"] and (e["fila"]["tipo"] == "fijo" or e["pos_fin"]))]
    out = {
        "nota": ("Informe de cinemómetros de la DGT (PDF de su web), leído por datos/pipeline/ubicar_informe.py: "
                 "filas = todos los radares fijos y de tramo del informe; faltan = los que no están en el XML "
                 "del NAP, con su posición deducida del punto kilométrico (CartoCiudad y OSRM)."),
        "leido": copia.get("leido") if usada_copia else datetime.date.today().isoformat(),
        "url": url,
        "fecha_informe": fechas[-1] if fechas else None,
        "xml_publicado": xml["publicado"],
        "filas": filas,
        "faltan": ubic,
        "avisos": avisos,
    }
    ruta_copia.parent.mkdir(parents=True, exist_ok=True)
    ruta_copia.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")

    n_f = sum(1 for f in filas if f["tipo"] == "fijo")
    n_t = len(filas) - n_f
    ff = sum(1 for e in ubic if e["fila"]["tipo"] == "fijo")
    _avisar("notice", "Informe DGT",
            f"{url} (fecha {out['fecha_informe']}): {n_f} fijos y {n_t} tramos; faltan en el XML {ff} fijos y "
            f"{len(ubic) - ff} tramos; sin posición {len(sin)}; peticiones nuevas {serv.peticiones}")
    for k in range(0, min(len(sin), 40), 8):  # GitHub enseña unas 10 anotaciones por paso
        _avisar("notice", "Informe DGT sin posición",
                " ; ".join(f"{e['fila']['carretera']} {e['fila']['pk_m']} {e['fila']['tipo']} "
                           f"{e.get('motivo') or 'sin hitos de CartoCiudad'}" for e in sin[k:k + 8]))
    for av in avisos:
        _avisar("warning", "Informe DGT", av)
    return 0


if __name__ == "__main__":
    sys.exit(main())
