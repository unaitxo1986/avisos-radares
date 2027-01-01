package es.unai.avisosradares

/**
 * Aviso emergente en la pantalla de Android Auto (fase 7). Android Auto no deja a una app ponerse al lado del mapa
 * de Google Maps, pero sí enseña un aviso emergente (notificación de importancia alta) encima de lo que haya.
 * Código puro, con pruebas: qué texto lleva y cuándo salta (con aviso), se actualiza (en silencio) o se quita.
 *
 * Unai (18/11): el aviso tiene que ir cambiando con los metros que quedan y, en los tramos, con la media. Se
 * actualiza cada segundo con la misma distancia que la ventana flotante (de 10 en 10 m). Como Android Auto quita
 * el aviso emergente al cabo de unos segundos, se renueva cada [ParametrosAvisoCoche.repetirMs] mientras dure el
 * aviso, en los radares y en los tramos (Unai, 18/11: "actualizaría cada 2-3 segundos para que nunca se esconda").
 */
class ParametrosAvisoCoche(
    /** Como mucho una actualización por segundo. */
    val actualizarMs: Long = 1000,
    /** Se renueva para que no se esconda mientras siga el aviso (Unai, 18/11). */
    val repetirMs: Long = 3_000,
)

/** Título y texto del aviso: "RADAR · 460 m" y "Límite 80 · vas a 92 km/h"; en un tramo, la media y lo que falta. */
fun textosAvisoCoche(aviso: AvisoActivo, velocidadKmh: Double?): Pair<String, String> {
    val titulo = if (aviso.enTramo) {
        "TRAMO · media ${aviso.mediaKmh?.toInt() ?: "--"} · fin a ${textoDistancia(aviso.distanciaM)}"
    } else {
        "${etiquetaAviso(aviso.radar, aviso.porCarretera)} · ${textoDistancia(aviso.distanciaM)}"
    }
    val limite = if (aviso.radar.semaforo) "Cámara de semáforo en rojo" else aviso.radar.limite?.let { "Límite $it" } ?: "Límite desconocido"
    val vas = velocidadKmh?.let { " · vas a ${it.toInt()} km/h" } ?: ""
    val exceso = if (aviso.exceso) "¡POR ENCIMA! · " else ""
    return titulo to "$exceso$limite$vas"
}

/**
 * MOSTRAR: aviso nuevo (radar nuevo o exceso), se quita el anterior y salta. RENOVAR: el mismo aviso se vuelve a
 * publicar con aviso emergente, sin quitarlo antes, para que no se esconda. ACTUALIZAR: cambian los textos, en
 * silencio. QUITAR: ya no hay aviso.
 */
enum class AccionAvisoCoche { NADA, MOSTRAR, RENOVAR, ACTUALIZAR, QUITAR }

/**
 * Lo que está en la pantalla del coche: de qué radar, si era de exceso, qué textos, cuándo se cambió y cuándo
 * saltó por última vez.
 */
data class EstadoAvisoCoche(
    val radarId: String,
    val exceso: Boolean,
    val textos: String,
    val cambiadoMs: Long,
    val saltadoMs: Long,
)

/**
 * - Radar nuevo, o el mismo radar pasa a exceso: MOSTRAR (salta el aviso emergente).
 * - Aviso que sigue [ParametrosAvisoCoche.repetirMs] después de saltar: RENOVAR.
 * - Cambian los textos (metros, media, velocidad): ACTUALIZAR en silencio, como mucho cada segundo.
 * - Sin aviso: QUITAR.
 */
fun decidirAvisoCoche(
    anterior: EstadoAvisoCoche?,
    aviso: AvisoActivo?,
    textos: String,
    ahoraMs: Long,
    p: ParametrosAvisoCoche = ParametrosAvisoCoche(),
): Pair<AccionAvisoCoche, EstadoAvisoCoche?> =
    decidirAvisoCocheClave(anterior, aviso?.radar?.id, aviso?.exceso ?: false, textos, ahoraMs, p)

/**
 * Lo mismo con una clave cualquiera: el id del radar o, sin aviso, "via-90" para el límite de la vía (08/12/2026,
 * Unai: "una notificación cada vez que cambie la velocidad"). Cambia la clave (otro radar u otro límite de la vía):
 * MOSTRAR; se pasa al exceso: MOSTRAR; si no, con [fijo] (radares), RENOVAR cada 3 s y ACTUALIZAR en silencio.
 * El límite de la vía va sin [fijo] desde el 11/12/2026 (Unai: "la notificación permanente de límite en Android Auto
 * molesta la visualización"): salta al cambiar el límite o al pasarse y Android Auto lo esconde a los pocos segundos.
 * "Pasarse" es, desde el 01/01/2027, lo mismo que para el pitido: más de 20 km/h hasta 50 y más de 30 desde 60.
 */
fun decidirAvisoCocheClave(
    anterior: EstadoAvisoCoche?,
    clave: String?,
    exceso: Boolean,
    textos: String,
    ahoraMs: Long,
    p: ParametrosAvisoCoche = ParametrosAvisoCoche(),
    fijo: Boolean = true,
): Pair<AccionAvisoCoche, EstadoAvisoCoche?> {
    if (clave == null) return (if (anterior != null) AccionAvisoCoche.QUITAR else AccionAvisoCoche.NADA) to null
    val salta = EstadoAvisoCoche(clave, exceso, textos, ahoraMs, ahoraMs)
    return when {
        anterior == null || anterior.radarId != clave -> AccionAvisoCoche.MOSTRAR to salta
        exceso && !anterior.exceso -> AccionAvisoCoche.MOSTRAR to salta
        // Sin [fijo] (el límite de la vía desde el 11/12): ni se renueva ni se actualiza; Android Auto lo esconde solo.
        !fijo -> AccionAvisoCoche.NADA to anterior.copy(exceso = anterior.exceso && exceso)
        ahoraMs - anterior.saltadoMs >= p.repetirMs -> AccionAvisoCoche.RENOVAR to salta
        textos != anterior.textos && ahoraMs - anterior.cambiadoMs >= p.actualizarMs ->
            AccionAvisoCoche.ACTUALIZAR to anterior.copy(exceso = exceso, textos = textos, cambiadoMs = ahoraMs)
        // Nada que enseñar: se conserva el estado (también si vuelve a ir por debajo del límite).
        else -> AccionAvisoCoche.NADA to anterior.copy(exceso = anterior.exceso && exceso)
    }
}

/**
 * Aviso del límite de la vía en Android Auto, sin radar cerca: "VÍA · límite 90" y "vas a 87 km/h". [exceso]: se pasa
 * del límite más del margen del pitido (ver [ExcesoViaSostenido]); por debajo de ese margen no se dice nada.
 */
fun textosViaCoche(limite: Int, velocidadKmh: Double?, exceso: Boolean = false): Pair<String, String> {
    val vel = velocidadKmh?.toInt()
    val vas = vel?.let { "vas a $it km/h" } ?: "sin velocidad"
    return "VÍA · límite $limite" to (if (exceso) "¡POR ENCIMA! · $vas" else vas)
}
