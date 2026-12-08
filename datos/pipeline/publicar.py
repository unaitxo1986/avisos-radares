"""Une la lectura de fuentes (3.1) con el sentido (3.2), el tramo de aproximación (3.3),
el límite (3.4) y los radares de tramo (fase 5) y escribe los ficheros que lee la app (3.5).

Uso:
  python3 -I datos/pipeline/publicar.py --radares crudos.json [--cache datos/cache] \
      [--salida datos/salida] [--contraste contraste.json]

Escribe `radares.json` y `estado.json` en la carpeta de salida. Reglas:
- Si las cifras salen raras (ver `comprobar`), NO se toca `radares.json`: se conserva la última
  versión buena y `estado.json` lo dice con `ok: false` y el motivo en `avisos`.
- `generado` cambia en cada ejecución, así que cada ejecución deja un cambio en el repositorio.
- `radares.json` solo cambia de contenido cuando cambian los datos (su `version` es el momento
  de la última publicación con datos distintos).
Formato: ver datos/esquema-radares.md.
"""
import argparse
import datetime
import json
import sys
from collections import Counter
from pathlib import Path

try:
    from .geo import dif_ang, haversine, rumbo
    from .tramos import vuelve
except ImportError:  # ejecutado como programa
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from datos.pipeline.geo import dif_ang, haversine, rumbo
    from datos.pipeline.tramos import vuelve

# Líneas dudosas que la app usa igual que las fiables (21/11): no las que vuelven sobre sí mismas (rotondas, bucles),
# ni las cortas, ni las que giran más de 100° de golpe (un cambio de sentido). Con la lista real, las que no pasan
# estos filtros avisaban mal en la simulación de la app (DatosRealesTest); ninguna línea fiable gira más de 65°.
DUDOSA_LARGO_MIN_M = 450.0
DUDOSA_GIRO_MAX = 100.0


def dudosa_util(a):
    """¿Sirve para avisar por la carretera una línea de aproximación dudosa?"""
    linea = a.get("puntos") or []
    motivos = " ".join(a.get("motivos") or [])
    if len(linea) < 2 or "vuelve" in motivos or "deja de estar" in motivos:
        return False
    if (a.get("largo_m") or 0) < DUDOSA_LARGO_MIN_M or vuelve(linea):
        return False
    rumbos = [rumbo(p[0], p[1], q[0], q[1]) for p, q in zip(linea, linea[1:]) if haversine(p[0], p[1], q[0], q[1]) > 3]
    return all(dif_ang(x, y) <= DUDOSA_GIRO_MAX for x, y in zip(rumbos, rumbos[1:]))

# Mínimos para publicar (proporción de radares con resultado y variación máxima frente a lo publicado).
MIN_RADARES = 600
MAX_VARIACION = 0.10
MIN_CON_APROXIMACION = 0.60  # de los radares con sentido resuelto, o el cálculo 3.3 no ha terminado
SENTIDOS_KM = ("creciente", "decreciente")


def _retorcida(linea, minimo=0.4):
    largo = sum(haversine(a[0], a[1], b[0], b[1]) for a, b in zip(linea, linea[1:]))
    return largo > 0 and haversine(linea[0][0], linea[0][1], linea[-1][0], linea[-1][1]) < minimo * largo


def _km(pk_m):
    return None if pk_m is None else round(pk_m / 1000, 3)


def construir(crudos, sentido, aprox, limites, tramos=None):
    """Lista de radares publicables, en el orden de las fuentes."""
    tramos = tramos or {}
    out = []
    for r in crudos:
        i = r["id"]
        s = sentido.get(i) or {}
        t = tramos.get(i)
        a = t.get("aprox") if t else aprox.get(i)
        if r.get("aproximacion_manual") and not t:  # 21/11: línea revisada a mano (radar visto por Unai)
            a = {"fiab": "manual", "puntos": r["aproximacion_manual"]}
        lim = limites.get(i) or {}
        if t and lim.get("limite") is None:
            tl = t.get("limite") or {}
            lim = {"limite": tl.get("limite"), "origen": tl.get("origen"), "fiab": tl.get("fiab")}
        linea = a.get("puntos") if a else None
        if a is None:
            fiab = None
        elif linea:
            fiab = a["fiab"]
        else:
            fiab = "dudosa"
        # 08/12/2026: en los radares del informe en PDF de la DGT (posición deducida del punto kilométrico), una
        # línea de aproximación que vuelve sobre sí misma o muy retorcida (de extremo a extremo menos del 40 % de
        # su largo) no se usa: la simulación con la lista real encontró una en la V-31 (35 %, un lazo de enlace)
        # que hacía avisar en sentido contrario y no avisar en el bueno. Esos avisan por cercanía.
        if i.startswith("dgti-") and fiab == "alta" and linea and (vuelve(linea) or _retorcida(linea)):
            fiab, linea = "dudosa", None
        sk = s.get("sentido_km")
        if t:  # radar de tramo (fase 5): el sentido del kilometraje sale del orden inicio -> fin
            r = dict(r, tipo="tramo", lat_fin=t["lat_fin"], lon_fin=t["lon_fin"], pk_fin_m=t.get("pk_fin_m"))
            pk0, pk1 = r.get("pk_m"), r.get("pk_fin_m")
            sk = None if pk0 is None or pk1 is None or pk0 == pk1 else ("creciente" if pk1 > pk0 else "decreciente")
        out.append({
            "id": i,
            "tipo": r["tipo"],
            "nombre": r.get("nombre"),
            "fuente": r["fuente"],
            "lat": r["lat"], "lon": r["lon"],
            "lat_fin": r.get("lat_fin"), "lon_fin": r.get("lon_fin"),
            "carretera": r.get("carretera"),
            "pk": _km(r.get("pk_m")),
            "sentido": r.get("destino") or r.get("sentido_oficial"),
            "sentido_km": sk if sk in SENTIDOS_KM else None,
            # 21/11: también la línea dudosa (cruce ambiguo, túnel largo, rotonda), para que la app avise solo en la
            # carretera y el sentido del radar en lugar de por cercanía en cualquier sentido (Unai: "Miraflores" de
            # la A-8 le avisó yendo en sentido contrario).
            "aproximacion": linea if fiab == "alta" or (fiab == "dudosa" and not t and dudosa_util(a))
            or (fiab == "manual" and linea) else None,
            "aproximacion_fiab": fiab,
            "limite": lim.get("limite"),
            "limite_origen": lim.get("origen"),
            "limite_fiab": lim.get("fiab"),
            "enlace": r.get("enlace_oficial"),
            "rotatoria": bool(r.get("rotatoria")),
            "sin_confirmar": bool(r.get("sin_confirmar")),
        })
        if r["tipo"] == "tramo":
            tf = t.get("fiab") if t else None
            out[-1].update({
                "pk_fin": _km(r.get("pk_fin_m")),
                "tramo": t.get("linea") if tf == "alta" else None,
                "tramo_largo": t.get("largo_m") if tf == "alta" else None,
                "tramo_fiab": tf,
            })
    return out


def grupo(ident):
    """Grupo de un radar para comparar con lo publicado: el prefijo del id (`dgt`, `eus`, `osm`, `cat`...) y, en
    los municipales y los semáforos, también la ciudad (`mun-vitoria`, `fr-madrid`...)."""
    partes = ident.split("-")
    return "-".join(partes[:2]) if partes[0] in ("mun", "fr") and len(partes) > 1 else partes[0]


def comprobar(radares, fuentes, previo=None):
    """Problemas que impiden publicar (lista vacía si todo cuadra)."""
    p = []
    n = len(radares)
    if n < MIN_RADARES:
        p.append(f"solo {n} radares (mínimo {MIN_RADARES})")
    ids = [r["id"] for r in radares]
    if len(set(ids)) != len(ids):
        p.append("identificadores repetidos")
    if previo:
        # Se compara cada grupo de radares (fuente y, en los municipales, la ciudad) con lo publicado: un grupo que
        # baja o sube más de un 10 % (y en más de 3 radares) indica una lectura rota. Un grupo que no estaba antes
        # es una fuente nueva y no se compara (19/11/2026: Cataluña y Madrid).
        antes_g, ahora_g = Counter(grupo(r["id"]) for r in previo), Counter(grupo(r["id"]) for r in radares)
        for g, antes in sorted(antes_g.items()):
            ahora = ahora_g.get(g, 0)
            if abs(ahora - antes) > 3 and abs(ahora - antes) / antes > MAX_VARIACION:
                p.append(f"{g}: {ahora} radares frente a {antes} publicados (variación mayor del {MAX_VARIACION:.0%})")
    resueltos = [r for r in radares if r["fuente"] in ("dgt", "trafikoa") and r["tipo"] != "tramo"]
    if resueltos:
        con = sum(1 for r in resueltos if r["aproximacion_fiab"] is not None)
        if con / len(resueltos) < MIN_CON_APROXIMACION:
            p.append(f"solo {con} de {len(resueltos)} radares con tramo de aproximación calculado")
    for r in radares:
        if r["limite"] is not None and not 20 <= r["limite"] <= 130:
            p.append(f"límite raro en {r['id']}: {r['limite']}")
            break
        if r["aproximacion_fiab"] == "alta" and not r["aproximacion"]:
            p.append(f"{r['id']}: fiabilidad alta sin línea")
            break
        if r.get("tramo_fiab") == "alta" and not (r.get("tramo") and r.get("tramo_largo")):
            p.append(f"{r['id']}: tramo con fiabilidad alta sin línea")
            break
    return p


def _leer(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--radares", required=True)
    ap.add_argument("--cache", default=str(Path(__file__).resolve().parents[1] / "cache"))
    ap.add_argument("--salida", default=str(Path(__file__).resolve().parents[1] / "salida"))
    ap.add_argument("--contraste", help="JSON del contraste con detector-radar.com (opcional)")
    ap.add_argument("--ahora", help="fecha y hora fijas (pruebas)")
    a = ap.parse_args(argv)

    cache, salida = Path(a.cache), Path(a.salida)
    ahora = a.ahora or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    crudos = json.loads(Path(a.radares).read_text(encoding="utf-8"))
    sentido = _leer(cache / "sentido.json", {})
    aprox = _leer(cache / "aproximacion.json", {})
    limites = _leer(cache / "limites.json", {})
    tramos = _leer(cache / "tramos.json", {})
    previo_doc = _leer(salida / "radares.json")
    previo = previo_doc["radares"] if previo_doc else None

    radares = construir(crudos["radares"], sentido, aprox, limites, tramos)
    problemas = comprobar(radares, crudos["fuentes"], previo)
    avisos = list(crudos.get("avisos") or [])

    contraste = _leer(a.contraste) if a.contraste else None
    if contraste and contraste.get("aviso"):
        avisos.append(contraste["aviso"])

    f = crudos["fuentes"]
    estado = {
        "generado": ahora,
        "ok": not problemas,
        "avisos": avisos + [f"NO PUBLICADO: {x}" for x in problemas],
        "fuentes": {
            "dgt": {"ok": True, "radares": f["dgt"]["radares"], "fecha_fuente": f["dgt"].get("publicado"),
                    "usada_copia": f["dgt"].get("usada_copia", False)},
            "trafikoa": {"ok": True, "radares": f["trafikoa"]["radares"], "fecha_fuente": None,
                         "usada_copia": f["trafikoa"].get("usada_copia", False)},
            "manual": {"ok": True, "radares": f["manual"]["radares"]},
            "municipal": {"ok": True, "radares": f.get("municipal", {}).get("radares", 0),
                          "copia_usada": f.get("municipal", {}).get("copia_usada", [])},
            "osm": {"ok": True, "radares": f.get("osm", {}).get("radares", 0)},
            "sct": {"ok": True, "radares": f.get("sct", {}).get("radares", 0),
                    "usada_copia": f.get("sct", {}).get("usada_copia", False)},
            "madrid": {"ok": True, "radares": f.get("madrid", {}).get("radares", 0),
                       "usada_copia": f.get("madrid", {}).get("usada_copia", False)},
            "fotorrojo": {"ok": True, "radares": f.get("fotorrojo", {}).get("radares", 0),
                          "por_fuente": f.get("fotorrojo", {}).get("por_fuente", {}),
                          "copia_usada": f.get("fotorrojo", {}).get("copia_usada", [])},
        },
        "radares_publicados": len(previo) if problemas and previo else len(radares),
    }
    if contraste:
        estado["contraste"] = {k: v for k, v in contraste.items() if k != "aviso"}

    salida.mkdir(parents=True, exist_ok=True)
    if not problemas:
        version = previo_doc["version"] if previo_doc and previo_doc["radares"] == radares else ahora
        doc = {"version": version, "radares": radares}
        (salida / "radares.json").write_text(
            json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (salida / "estado.json").write_text(
        json.dumps(estado, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    c = Counter((r["fuente"], r["tipo"]) for r in radares)
    print(f"{'OK' if not problemas else 'NO PUBLICADO'}: {len(radares)} radares {dict(c)}")
    print("Aproximación:", dict(Counter(r["aproximacion_fiab"] for r in radares)))
    print("Límite:", dict(Counter(r["limite_origen"] for r in radares)))
    print("Tramos:", dict(Counter(r.get("tramo_fiab") for r in radares if r["tipo"] == "tramo")))
    for x in problemas:
        print(f"ERROR: {x}", file=sys.stderr)
    return 0 if not problemas else 3


if __name__ == "__main__":
    sys.exit(main())
