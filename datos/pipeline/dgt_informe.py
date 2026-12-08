"""Informe de cinemómetros de la DGT (PDF de su web): radares que faltan en el XML del NAP (08/12/2026).

El XML de radares del NAP (`dgt.py`) sigue publicado el 18/12/2025 y no trae los radares que la DGT ha puesto
en marcha después: falta, por ejemplo, el radar de tramo de Saltacaballo (A-8, Castro Urdiales), que funciona
desde el 6/9/2025. La DGT publica en su web un "informe de cinemómetros" en PDF, más reciente (el leído el
08/12/2026 es del 03/08/2026), con provincia, carretera, tipo, punto kilométrico, longitud de los tramos y
sentido de cada radar fijo, de tramo y móvil. **No trae coordenadas.**

Comprobado con el PDF del 03/08/2026 (833 radares fijos y de tramo):
- En los tramos, el punto kilométrico es el de la **cámara de fin** y entre paréntesis va la longitud; el
  inicio está a esa distancia hacia atrás en su sentido (creciente: pk - largo; decreciente: pk + largo).
  Cuadra con los 47 tramos del XML que están en los dos.
- Ni el PDF contiene todo el XML ni al revés: la regla es **añadir del PDF solo lo que falta en el XML**
  y no quitar nada del XML.

La posición de cada radar que falta se saca de su punto kilométrico (`ubicar`): los hitos kilométricos de
CartoCiudad (IGN, oficial) del km entero anterior y del siguiente, y el punto a esa fracción por la ruta de
OSRM entre los dos. Decisión de Claude con el permiso de Unai ("haz todo lo que consideres", 08/12/2026),
que cambia para estos radares la del 18/11 de no deducir posiciones del kilometraje (cabinas del BOPV).

Solo librería estándar: el PDF se lee a mano (flujos comprimidos con zlib, texto con fuentes WinAnsi).
"""
import math
import re
import zlib

FUENTE = "dgt"
PREFIJO_ID = "dgti"
PAGINA = "https://www.dgt.es/conoce-el-estado-del-trafico/vigilancia-y-control/equipos-y-tramos-de-vigilancia/"
PAGINAS = (PAGINA, "https://www.dgt.es/conoce-el-estado-del-trafico/vigilancia-y-control/equipos-ytramos-de-vigilancia/")
BASE = "https://www.dgt.es"
# El último conocido, por si la página no se puede leer.
URL_CONOCIDA = ("https://www.dgt.es/export/sites/web-DGT/.galleries/downloads/conoce-el-estado-del-trafico/"
                "informacion-e-incidencias-de-trafico/INFORME_CINEMOMETROS_WEB_OK_20260803_extra.pdf")

TOL_FIJO_M = 150     # mismo radar fijo si está en la misma carretera a menos de esto
TOL_TRAMO_M = 300    # mismo tramo si inicio y fin están a menos de esto
# Segunda pasada: un fijo del informe que no ha encontrado pareja y tiene en la misma carretera, con el mismo
# sentido y a menos de esto, un fijo del XML que tampoco la ha encontrado, se da por el mismo radar con el
# kilometraje cambiado (A-1 24,000 / 24,396; A-7 1049,2 / 1049,4...): se queda el del XML, con coordenadas.
TOL_FIJO_MOVIDO_M = 700


class ErrorInforme(Exception):
    """El PDF no tiene la forma esperada."""


# ---------------------------------------------------------------- lectura del PDF

def _flujos(datos: bytes):
    """Contenido descomprimido de cada flujo del PDF que se pueda descomprimir."""
    for m in re.finditer(rb"stream\r?\n", datos):
        ini = m.end()
        fin = datos.find(b"endstream", ini)
        if fin < 0:
            continue
        cab = datos[max(0, m.start() - 300):m.start()]
        if b"FlateDecode" not in cab:
            continue
        try:
            yield zlib.decompressobj().decompress(datos[ini:fin])
        except zlib.error:
            continue


def _cadena(s: bytes, i: int):
    """Lee una cadena literal `( ... )` que empieza en s[i] == '('. Devuelve (bytes, posición siguiente)."""
    out = bytearray()
    nivel = 0
    i += 1
    while i < len(s):
        c = s[i]
        if c == 0x5C:  # barra invertida
            i += 1
            e = s[i:i + 1]
            if e in b"01234567":
                j = i
                while j < len(s) and j < i + 3 and s[j:j + 1] in b"01234567":
                    j += 1
                out.append(int(s[i:j], 8) & 0xFF)
                i = j
                continue
            out += {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}.get(e, e)
            i += 1
            continue
        if c == 0x28:
            nivel += 1
        elif c == 0x29:
            if nivel == 0:
                return bytes(out), i + 1
            nivel -= 1
        out.append(c)
        i += 1
    return bytes(out), i


_NUM = re.compile(rb"[-+]?(?:\d+\.?\d*|\.\d+)")


def textos(flujo: bytes):
    """Trozos de texto [(x, y, texto)] de un flujo de contenido: uno por posición (`Tm`, `Td`) dentro de cada
    bloque BT ... ET. Se recorre el flujo entero con un analizador sencillo para no confundir los operadores
    con letras dentro de las cadenas ("CARRETERA" contiene "ET")."""
    res = []
    x = y = None
    partes = []
    nums = []

    def soltar():
        if partes and x is not None:
            res.append((x, y, b"".join(partes)))
        partes.clear()

    b = flujo
    i = 0
    n = len(b)
    while i < n:
        c = b[i:i + 1]
        if c == b"(":
            s, i = _cadena(b, i)
            partes.append(s)
            continue
        if c == b"<" and b[i:i + 2] != b"<<":  # cadena hexadecimal (no la usa este PDF, pero por si acaso)
            j = b.find(b">", i)
            try:
                partes.append(bytes.fromhex(b[i + 1:j].decode("ascii")))
            except ValueError:
                pass
            i = j + 1
            continue
        if c in b"[]<>{} \r\n\t":
            i += 1
            continue
        m = _NUM.match(b, i)
        if m:
            nums.append(float(m.group()))
            i = m.end()
            continue
        m = re.match(rb"/[^\s/\[\]()<>]+|[A-Za-z'\"*]+", b[i:i + 40])
        if not m:
            i += 1
            continue
        op = m.group()
        i += len(op)
        if op == b"BT":
            x = y = None
            partes.clear()
        elif op == b"ET":
            soltar()
            x = y = None
        elif op == b"Tm" and len(nums) >= 6:
            soltar()
            x, y = nums[-2], nums[-1]
        elif op == b"Td" and len(nums) >= 2 and x is not None:
            soltar()
            x, y = x + nums[-2], y + nums[-1]
        if not op.startswith(b"/"):
            nums = []
    return [(x, y, t.decode("cp1252", "replace").strip()) for x, y, t in res if t.strip()]


_RE_TIPO = re.compile(r"^Radar (Fijo|Tramo|M[óo]vil)$")
_RE_PK = re.compile(r"^\d+(?:\.\d+)?$")
_RE_LARGO = re.compile(r"^\((\d+(?:\.\d{3})*) m\)$")
_RE_FECHA = re.compile(r"^\d\d/\d\d/\d{4}$")


CABECERA = ("PROVINCIA", "CARRETERA", "TIPO", "PK", "SENTIDO")


def _cabecera(trozos):
    """Posición x de cada columna según la cabecera (solo está en la primera página), o None."""
    cab = {t: x for x, y, t in trozos if t in CABECERA}
    return cab if len(cab) == len(CABECERA) else None


def _filas_flujo(trozos, cab):
    """Agrupa los trozos de un flujo en filas (provincia, carretera, tipo, pk, sentido, fecha): cada fila empieza
    en la columna de la provincia. Los números del PK van alineados a la derecha y empiezan antes que su
    cabecera, así que su columna va de poco después del tipo hasta el sentido."""
    lim = [cab["CARRETERA"] - 5, cab["TIPO"] - 5, cab["TIPO"] + 20, cab["SENTIDO"] - 5, cab["SENTIDO"] + 40]

    def col(x):
        for k, l in enumerate(lim):
            if x < l:
                return k
        return 5

    trozos = [(x, round(y, 1), t) for x, y, t in trozos if t not in CABECERA and not t.startswith("FECHA_")]
    anclas = sorted({y for x, y, t in trozos if col(x) == 0}, reverse=True)
    filas = {a: [[] for _ in range(6)] for a in anclas}
    for x, y, t in trozos:
        # La fila es la de la provincia a la misma altura o, si no hay, la más cercana por encima (las celdas
        # partidas en dos líneas, como la longitud de los tramos, caen unos puntos más abajo).
        cand = [a for a in anclas if 0 <= round(a - y, 1) <= 12]
        if not cand:
            continue
        filas[min(cand)][col(x)].append((-y, x, t))
    return [[" ".join(t for _, _, t in sorted(c)) for c in filas[a]] for a in anclas]


def _numero_dgt(texto):
    """'1.082' (miles con punto) -> 1082."""
    return int(texto.replace(".", ""))


def filas(datos: bytes):
    """Radares fijos y de tramo del informe: [{provincia, carretera, tipo, pk_m, largo_m, sentido, fecha}]."""
    if not datos.startswith(b"%PDF"):
        raise ErrorInforme("no es un PDF")
    res = []
    vistos = set()
    trozos = [textos(f) for f in _flujos(datos) if b"BT" in f and b"Tf" in f]
    cab = next((c for c in map(_cabecera, trozos) if c), None)
    if cab is None:
        raise ErrorInforme("no se encontró la cabecera de la tabla")
    for t in trozos:
        for prov, car, tipo, pk, sen, fecha in _filas_flujo(t, cab):
            m = _RE_TIPO.match(tipo)
            if not m or m.group(1).lower().startswith("m"):
                continue  # radares móviles: fuera (regla del proyecto)
            trozos_pk = pk.split()
            if not trozos_pk or not _RE_PK.match(trozos_pk[0]):
                raise ErrorInforme(f"punto kilométrico raro: {prov} {car} {pk!r}")
            largo = None
            if len(trozos_pk) > 1:
                ml = _RE_LARGO.match(" ".join(trozos_pk[1:]))
                if not ml:
                    raise ErrorInforme(f"longitud rara: {prov} {car} {pk!r}")
                largo = _numero_dgt(ml.group(1))
            s = sen.strip().lower()
            if s not in ("creciente", "decreciente", "ambos"):
                raise ErrorInforme(f"sentido raro: {prov} {car} {sen!r}")
            r = {"provincia": prov.strip(), "carretera": car.strip(), "tipo": m.group(1).lower(),
                 "pk_m": round(float(trozos_pk[0]) * 1000), "largo_m": largo, "sentido": s,
                 "fecha": fecha.strip() if _RE_FECHA.match(fecha.strip()) else None}
            if r["tipo"] == "tramo" and not largo:
                raise ErrorInforme(f"tramo sin longitud: {prov} {car} {pk!r}")
            clave = (r["carretera"], r["tipo"], r["pk_m"], r["largo_m"], r["sentido"], r["provincia"])
            if clave in vistos:
                continue
            vistos.add(clave)
            res.append(r)
    if not res:
        raise ErrorInforme("no se encontró ninguna fila de radares")
    return res


def buscar_url(html: str):
    """Enlace al informe de cinemómetros más reciente dentro de una página de la DGT, o None."""
    enlaces = re.findall(r"""["']([^"']*INFORME_CINEMOMETROS[^"']*\.pdf)["']""", html, re.I)
    if not enlaces:
        return None

    def fecha(u):
        m = re.search(r"(20\d{6})", u)
        return m.group(1) if m else ""
    u = max(enlaces, key=fecha)
    return u if u.startswith("http") else BASE + (u if u.startswith("/") else "/" + u)


# ---------------------------------------------------------------- comparación con el XML

_ROMANOS = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5", "VI": "6"}


def norma_carretera(c):
    """Nombre de carretera comparable entre fuentes: mayúsculas, sin espacios, N-IV = N-4, sin 'BUS-VAO'."""
    c = (c or "").upper().replace(" ", "").replace("BUS-VAO", "")
    m = re.match(r"^N-(I|II|III|IV|V|VI)$", c)
    return "N-" + _ROMANOS[m.group(1)] if m else c


def inicio_tramo(f):
    """Punto kilométrico (m) del inicio de un tramo del informe (el pk publicado es el del fin)."""
    return f["pk_m"] - f["largo_m"] if f["sentido"] == "creciente" else f["pk_m"] + f["largo_m"]


def faltan(filas_informe, radares_xml):
    """Filas del informe que no están en el XML (misma carretera y punto kilométrico; en los tramos, inicio y
    fin). Cada radar del XML se empareja con una fila como mucho."""
    por_car = {}
    for r in radares_xml:
        if r.get("pk_m") is None:
            continue
        por_car.setdefault(norma_carretera(r.get("carretera")), []).append(r)
    usados = set()
    out = []
    # Primero los fijos con sentido, para que un "ambos" no se quede el radar de otro.
    for f in sorted(filas_informe, key=lambda f: (f["tipo"], f["sentido"] == "ambos")):
        mejor = None
        for r in por_car.get(norma_carretera(f["carretera"]), []):
            if r["id"] in usados:
                continue
            if f["tipo"] == "tramo":
                if r["tipo"] != "tramo" or r.get("pk_fin_m") is None:
                    continue
                d = max(abs(r["pk_m"] - inicio_tramo(f)), abs(r["pk_fin_m"] - f["pk_m"]))
                if d > TOL_TRAMO_M:
                    continue
            else:
                if r["tipo"] == "tramo":
                    continue
                d = abs(r["pk_m"] - f["pk_m"])
                if d > TOL_FIJO_M:
                    continue
                so = r.get("sentido_oficial")
                if f["sentido"] != "ambos" and so in ("creciente", "decreciente") and so != f["sentido"]:
                    continue
            if mejor is None or d < mejor[0]:
                mejor = (d, r)
        if mejor:
            usados.add(mejor[1]["id"])
        else:
            out.append(f)
    # Segunda pasada (ver TOL_FIJO_MOVIDO_M).
    quedan = []
    for f in out:
        if f["tipo"] == "fijo" and f["sentido"] != "ambos":
            cand = [r for r in por_car.get(norma_carretera(f["carretera"]), [])
                    if r["id"] not in usados and r["tipo"] != "tramo" and r.get("sentido_oficial") == f["sentido"]
                    and abs(r["pk_m"] - f["pk_m"]) <= TOL_FIJO_MOVIDO_M]
            if cand:
                usados.add(min(cand, key=lambda r: abs(r["pk_m"] - f["pk_m"]))["id"])
                continue
        quedan.append(f)
    return quedan


def ident(f):
    """Identificador estable de un radar del informe."""
    car = norma_carretera(f["carretera"]).replace("/", "")
    return f"{PREFIJO_ID}-{car}-{f['pk_m']}-{f['sentido'][0]}" + ("-tramo" if f["tipo"] == "tramo" else "")


# ---------------------------------------------------------------- posición a partir del punto kilométrico

def _dist(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(min(1.0, math.sqrt(h)))


def _rumbo(a, b):
    la1, la2 = math.radians(a[0]), math.radians(b[0])
    dl = math.radians(b[1] - a[1])
    y = math.sin(dl) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def _hitos(serv, carretera, km):
    """Posiciones (lat, lon) del hito 'carretera km N' en CartoCiudad, solo los de esa misma carretera. Suele
    haber uno por calzada, a pocos metros: se conservan por separado (antes se promediaban y el punto caía en la
    mediana, entre las dos calzadas, y la ruta de OSRM no salía; 08/12/2026)."""
    if km < 0:
        return []
    pts = serv.punto_km(carretera, km)
    nc = norma_carretera(carretera)
    buenos = []
    for p in pts:
        m = re.match(r"^\s*(\S+)\s+km\s+(\d+)", p.get("dir") or "", re.I)
        if m and norma_carretera(m.group(1)) == nc and int(m.group(2)) == int(km):
            q = (p["lat"], p["lon"])
            if all(_dist(q, b) > 5 for b in buenos):
                buenos.append(q)
    return buenos


def _ruta(serv, a, b, d):
    """Ruta de OSRM de a hacia b que no dé rodeos; prueba varios rumbos de salida (en curva, la recta a b no
    coincide con la carretera y OSRM, que admite 25° de margen, no encuentra la calzada)."""
    r0 = _rumbo(a, b)
    for desvio in (0, 30, -30, 60, -60):
        try:
            ruta = serv.ruta_geom(a, (r0 + desvio) % 360, b)
        except Exception:  # noqa: BLE001 - sin ruta con ese rumbo se prueba otro
            ruta = None
        if ruta and ruta.get("puntos") and len(ruta["puntos"]) >= 2 and ruta["dist"] <= max(1.6 * d, d + 400):
            return ruta
    return None


def _punto_en_linea(pts, metros):
    """Punto a `metros` desde el principio de la línea (o el último si es más corta)."""
    hecho = 0.0
    for a, b in zip(pts, pts[1:]):
        d = _dist(a, b)
        if hecho + d >= metros and d > 0:
            f = (metros - hecho) / d
            return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        hecho += d
    return tuple(pts[-1])


def ubicar(serv, carretera, pk_m, sentido=None):
    """Posición (lat, lon, detalle) de un punto kilométrico, o None si no se puede.

    Busca en CartoCiudad los hitos del km entero anterior (N) y del siguiente (N+1) de esa carretera; si hay
    varias parejas (carreteras con el mismo nombre en dos sitios), se queda con la de hitos más cercanos entre
    sí, que tienen que estar a menos de 2,5 km. El punto es el de la fracción de km por la ruta de OSRM de N a
    N+1 (por carretera, así que cae en una calzada); sin ruta, en línea recta. Si falta N+1, se usa N-1 y se
    sigue la ruta de N-1 a N más allá de N en línea recta (raro; queda anotado en el detalle).

    Con `sentido` decreciente la ruta va de N+1 a N, así que el punto cae en la calzada por la que se circula en
    ese sentido (en autovía, la otra calzada puede estar a decenas de metros; 08/12/2026)."""
    km = pk_m // 1000
    resto = pk_m - km * 1000
    a_s, b_s = _hitos(serv, carretera, km), _hitos(serv, carretera, km + 1)
    extrapola = False
    if not a_s or not b_s:
        if a_s and not b_s:
            b_s, a_s = a_s, _hitos(serv, carretera, km - 1)
            resto += 1000
            extrapola = True
        if not a_s or not b_s:
            return None
    pares = sorted(((_dist(a, b), a, b) for a in a_s for b in b_s), key=lambda t: t[0])
    pares = [t for t in pares if 200 <= t[0] <= 2500]
    if not pares:
        return None
    d, a, b = pares[0]
    if resto == 0 and not extrapola:
        return (round(a[0], 6), round(a[1], 6), f"hito km {km} de CartoCiudad")
    ruta = None
    al_reves = sentido == "decreciente" and not extrapola
    for d_, a_, b_ in pares[:4]:  # una pareja por calzada; la primera con ruta buena
        ruta = _ruta(serv, b_, a_, d_) if al_reves else _ruta(serv, a_, b_, d_)
        if ruta:
            d, a, b = d_, a_, b_
            break
    if ruta and al_reves:
        p = _punto_en_linea(ruta["puntos"], (1000 - resto) * ruta["dist"] / 1000.0)
        return (round(p[0], 6), round(p[1], 6), f"km {km}+{resto} por la ruta entre hitos de CartoCiudad (decreciente)")
    if ruta:
        largo = ruta["dist"]
        escala = largo / 1000.0  # la ruta mide algo distinto de 1 km: se reparte en proporción
        if extrapola:
            if resto <= 1000:
                p = _punto_en_linea(ruta["puntos"], resto * escala)
            else:  # más allá de N: prolonga en línea recta en la dirección del último trozo
                q1, q2 = ruta["puntos"][-2], ruta["puntos"][-1]
                dd = _dist(q1, q2) or 1
                f = (resto - 1000) * escala / dd
                p = (q2[0] + (q2[0] - q1[0]) * f, q2[1] + (q2[1] - q1[1]) * f)
            return (round(p[0], 6), round(p[1], 6), f"km {km - 1}-{km} de CartoCiudad prolongado")
        p = _punto_en_linea(ruta["puntos"], resto * escala)
        return (round(p[0], 6), round(p[1], 6), f"km {km}+{resto} por la ruta entre hitos de CartoCiudad")
    f = resto / 1000.0
    p = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
    return (round(p[0], 6), round(p[1], 6), f"km {km}+{resto} en línea recta entre hitos de CartoCiudad")


# ---------------------------------------------------------------- radares crudos

def radares(copia):
    """Radares crudos (formato de leer_fuentes) de la copia `datos/fuentes/dgt_informe.json`: solo los que
    faltan en el XML y tienen posición."""
    out = []
    enlace = copia.get("url") or URL_CONOCIDA
    for e in copia.get("faltan", []):
        f = e["fila"]
        if f["tipo"] == "fijo":
            if not e.get("pos"):
                continue
            la, lo = e["pos"][:2]
            out.append({
                "id": ident(f), "fuente": FUENTE, "tipo": "fijo", "nombre": None,
                "lat": la, "lon": lo, "lat_fin": None, "lon_fin": None,
                "municipio": None, "limite_oficial": None, "limite_texto": None,
                "carretera": f["carretera"], "pk_m": f["pk_m"],
                "sentido_oficial": None if f["sentido"] == "ambos" else f["sentido"],
                "destino": None, "provincia_ine": None, "provincia": f["provincia"], "tipo_via": None,
                "enlace_oficial": enlace, "posicion": e["pos"][2],
            })
        else:
            if not e.get("pos") or not e.get("pos_fin"):
                continue
            out.append({
                "id": ident(f), "fuente": FUENTE, "tipo": "tramo", "nombre": None,
                "lat": e["pos"][0], "lon": e["pos"][1], "lat_fin": e["pos_fin"][0], "lon_fin": e["pos_fin"][1],
                "municipio": None, "limite_oficial": None, "limite_texto": None,
                "carretera": f["carretera"], "pk_m": inicio_tramo(f), "pk_fin_m": f["pk_m"],
                "sentido_oficial": f["sentido"], "destino": None, "provincia_ine": None,
                "provincia": f["provincia"], "tipo_via": None, "enlace_oficial": enlace,
                "posicion": e["pos"][2] + " / " + e["pos_fin"][2],
            })
    return out
