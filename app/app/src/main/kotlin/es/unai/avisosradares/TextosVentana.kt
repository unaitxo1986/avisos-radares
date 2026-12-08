package es.unai.avisosradares

import java.util.Locale

/**
 * Textos de la ventana flotante, en código puro para poder probarlos.
 */

/** Distancia que queda hasta el radar: de 10 en 10 m por debajo de 1 km; "1,2 km" por encima. */
fun textoDistancia(metros: Double): String =
    if (metros >= 1000) String.format(Locale.ROOT, "%.1f km", metros / 1000).replace('.', ',')
    else "${(metros / 10).toInt() * 10} m"

/**
 * Qué es lo que viene, debajo de la señal: "RADAR"; "RADAR?" si el aviso es por cercanía (sentido sin
 * confirmar); "TRAMO" en los radares de tramo; "SEMÁFORO" en los foto rojo; "rotatorio" en las cabinas que
 * pueden estar vacías; "sin confirmar" en las cámaras que solo están en OpenStreetMap.
 */
fun etiquetaAviso(radar: Radar, porCarretera: Boolean): String {
    val tipo = when (radar.tipo) {
        "tramo", "tramo_extremo" -> "TRAMO"
        "fotorrojo" -> "SEMÁFORO"
        else -> "RADAR"
    }
    val sentido = if (porCarretera) "" else "?"
    val rotatoria = if (radar.rotatoria) " rotatorio" else ""
    val sinConfirmar = if (radar.sinConfirmar) " sin confirmar" else ""
    return "$tipo$sentido$rotatoria$sinConfirmar"
}

/**
 * Los dos textos de la columna del aviso, bajo la señal del límite: arriba (grande) y abajo (pequeño).
 * - Radar: "460 m" y "RADAR".
 * - Dentro de un radar de tramo (fase 5): la velocidad media desde la cámara de inicio ("media 97"; "media --"
 *   los primeros metros) y lo que falta hasta la cámara de fin ("fin a 2,3 km").
 */
fun textosAviso(aviso: AvisoActivo): Pair<String, String> =
    if (aviso.enTramo) {
        "media ${aviso.mediaKmh?.toInt() ?: "--"}" to "fin a ${textoDistancia(aviso.distanciaM)}"
    } else {
        textoDistancia(aviso.distanciaM) to etiquetaAviso(aviso.radar, aviso.porCarretera)
    }

/** Recorrido para "Simular paso por un tramo": su tramo de aproximación (si lo hay) seguido de la línea del tramo. */
fun lineaParaSimularTramo(radar: Radar): List<DoubleArray> {
    val tramo = requireNotNull(radar.tramo)
    val aprox = radar.linea ?: return tramo
    return aprox.dropLast(1) + tramo
}

/** Estado del widget del límite de la vía (08/12/2026): da el color del fondo, como la ventana flotante. */
enum class EstadoWidget { PARADO, NORMAL, AVISO, EXCESO }

/**
 * Lo que enseña el widget (pantalla de inicio y, cuando Android Auto los admita, el panel de widgets del coche):
 * la velocidad y, siempre que se sepa, una señal con el límite. Con un aviso de radar, como la ventana flotante:
 * la señal del radar y la distancia (o la media del tramo). Sin aviso, el límite de la vía de TomTom con "VÍA";
 * si aún no se sabe, la señal con "?". La velocidad va en rojo ([pasado]) si supera el límite enseñado.
 */
data class ContenidoWidget(
    val velocidad: String,
    val limite: Int?,
    val semaforo: Boolean,
    val arriba: String,
    val abajo: String,
    val estado: EstadoWidget,
    val pasado: Boolean,
)

fun contenidoWidget(enMarcha: Boolean, velocidadKmh: Double?, aviso: AvisoActivo?, limiteVia: Int?): ContenidoWidget {
    if (!enMarcha) return ContenidoWidget("--", null, false, "", "PARADO", EstadoWidget.PARADO, false)
    val vel = velocidadKmh?.toInt()
    val textoVel = vel?.toString() ?: "--"
    if (aviso != null) {
        val (arriba, abajo) = textosAviso(aviso)
        val lim = if (aviso.radar.semaforo) null else aviso.radar.limite
        val pasado = vel != null && lim != null && (if (aviso.enTramo) (aviso.mediaKmh ?: 0.0) > lim else vel > lim)
        return ContenidoWidget(textoVel, lim, aviso.radar.semaforo, arriba, abajo,
            if (aviso.exceso) EstadoWidget.EXCESO else EstadoWidget.AVISO, pasado)
    }
    return ContenidoWidget(textoVel, limiteVia, false, "", "VÍA", EstadoWidget.NORMAL,
        vel != null && limiteVia != null && vel > limiteVia)
}
