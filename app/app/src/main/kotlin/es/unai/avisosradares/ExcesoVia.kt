package es.unai.avisosradares

/**
 * Pitido por exceso sobre el límite de la vía (Unai, 21/12/2026): "haz que pite por exceso de velocidad si me paso
 * 20 km/h hasta límite 50 y si me paso 30 km/h a partir de 60 incluido".
 *
 * - Margen: 20 km/h con límites por debajo de 60 (30, 40, 50) y 30 km/h desde 60 (60 a 120). Pita al pasar de
 *   límite + margen (71 en un 50, 91 en un 60, 151 en un 120): son las cifras a partir de las que la multa lleva
 *   puntos **[sin verificar]** (criterio de Claude para "me paso": estrictamente por encima).
 * - Un solo pitido por episodio (Unai no quiere muchos pitidos, 08/12). Vuelve a armarse al bajar [REARME_KMH] por
 *   debajo del umbral o al cambiar el límite.
 * - Para no pitar por un salto del GPS o un límite de la vía que cambia un momento, el exceso tiene que durar al
 *   menos [DURACION_MINIMA_MS] (criterio de Claude **[sin verificar]**).
 * - Con un aviso de radar o un tramo en curso no pita: ahí ya suenan los pitidos de exceso del radar.
 *
 * Código puro, con prueba (`ExcesoViaTest`).
 */
class VigiaExcesoVia {
    companion object {
        const val REARME_KMH = 5
        const val DURACION_MINIMA_MS = 3_000L

        /** Margen sobre el límite a partir del cual pita. */
        fun margen(limite: Int): Int = if (limite < 60) 20 else 30

        /** Velocidad a partir de la cual (estrictamente por encima) pita. */
        fun umbral(limite: Int): Int = limite + margen(limite)
    }

    private var limiteAnterior: Int? = null
    private var pitado = false
    private var desdeMs: Long? = null

    /**
     * Devuelve true si toca pitar ahora. [limite]: límite de la vía (nulo si no se sabe); [radarEnCurso]: hay un aviso
     * de radar o un tramo activo.
     */
    fun procesa(tMs: Long, velocidad: Double?, limite: Int?, radarEnCurso: Boolean): Boolean {
        if (limite != limiteAnterior) {
            limiteAnterior = limite
            pitado = false
            desdeMs = null
        }
        if (limite == null || velocidad == null) {
            desdeMs = null
            return false
        }
        val u = umbral(limite)
        if (velocidad <= u - REARME_KMH) pitado = false
        if (velocidad <= u) {
            desdeMs = null
            return false
        }
        val desde = desdeMs ?: tMs.also { desdeMs = it }
        if (pitado || radarEnCurso || tMs - desde < DURACION_MINIMA_MS) return false
        pitado = true
        return true
    }

    fun reinicia() {
        limiteAnterior = null
        pitado = false
        desdeMs = null
    }
}

/**
 * Exceso sobre el límite de la vía para la notificación de Android Auto (Unai, 01/01/2027: "no quiero notificaciones
 * de velocidad excedida si no pasa de 20 o 30 como tengo las alertas por sonido"). Mismas reglas que el pitido
 * ([VigiaExcesoVia]): empieza al pasar de límite + margen durante [VigiaExcesoVia.DURACION_MINIMA_MS] y acaba al bajar
 * [VigiaExcesoVia.REARME_KMH] por debajo de ese umbral o al cambiar el límite. Va aparte para que funcione también con
 * el pitido apagado en el modo pro. Código puro, con prueba (`ExcesoViaTest`).
 */
class ExcesoViaSostenido {
    private var limiteAnterior: Int? = null
    private var enExceso = false
    private var desdeMs: Long? = null

    /** Devuelve true mientras dura el exceso. [limite]: límite de la vía (nulo si no se sabe). */
    fun procesa(tMs: Long, velocidad: Double?, limite: Int?): Boolean {
        if (limite != limiteAnterior) {
            limiteAnterior = limite
            enExceso = false
            desdeMs = null
        }
        if (limite == null || velocidad == null) {
            desdeMs = null
            return enExceso
        }
        val u = VigiaExcesoVia.umbral(limite)
        if (velocidad <= u - VigiaExcesoVia.REARME_KMH) enExceso = false
        if (velocidad <= u) {
            desdeMs = null
            return enExceso
        }
        val desde = desdeMs ?: tMs.also { desdeMs = it }
        if (tMs - desde >= VigiaExcesoVia.DURACION_MINIMA_MS) enExceso = true
        return enExceso
    }
}
