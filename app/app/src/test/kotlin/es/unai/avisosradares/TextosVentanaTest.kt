package es.unai.avisosradares

import org.junit.Assert.assertEquals
import org.junit.Test

class TextosVentanaTest {

    private fun radar(tipo: String = "fijo", rotatoria: Boolean = false) =
        Radar("r", tipo, null, null, null, 43.0, -2.0, null, 80, null, null, rotatoria = rotatoria)

    @Test
    fun distanciaRedondeadaYEnKilometros() {
        assertEquals("460 m", textoDistancia(467.9))
        assertEquals("0 m", textoDistancia(4.0))
        assertEquals("990 m", textoDistancia(999.0))
        assertEquals("1,2 km", textoDistancia(1234.0))
    }

    @Test
    fun etiquetaSegunElTipoYElSentido() {
        assertEquals("RADAR", etiquetaAviso(radar(), porCarretera = true))
        assertEquals("RADAR?", etiquetaAviso(radar(), porCarretera = false))
        assertEquals("TRAMO?", etiquetaAviso(radar("tramo"), porCarretera = false))
        assertEquals("SEMÁFORO?", etiquetaAviso(radar("fotorrojo"), porCarretera = false))
        assertEquals("RADAR? rotatorio", etiquetaAviso(radar(rotatoria = true), porCarretera = false))
    }

    @Test
    fun widgetConLimiteDeLaViaSinAviso() {
        val c = contenidoWidget(true, 97.6, null, 90)
        assertEquals("97", c.velocidad)
        assertEquals(90, c.limite)
        assertEquals("VÍA", c.abajo)
        assertEquals(EstadoWidget.NORMAL, c.estado)
        assertEquals(true, c.pasado)
        // Sin respuesta de TomTom todavía: señal con "?" y sin rojo.
        val s = contenidoWidget(true, 50.0, null, null)
        assertEquals(null, s.limite)
        assertEquals(false, s.pasado)
    }

    @Test
    fun widgetConAvisoComoLaVentana() {
        val a = AvisoActivo(radar(), 467.0, porCarretera = true, exceso = false)
        val c = contenidoWidget(true, 78.0, a, 120)
        assertEquals(80, c.limite)  // manda el límite del radar, no el de la vía
        assertEquals("460 m", c.arriba)
        assertEquals("RADAR", c.abajo)
        assertEquals(EstadoWidget.AVISO, c.estado)
        assertEquals(false, c.pasado)
        val t = AvisoActivo(radar("tramo"), 2300.0, porCarretera = true, exceso = true, mediaKmh = 85.0, enTramo = true)
        val ct = contenidoWidget(true, 70.0, t, null)
        assertEquals("media 85", ct.arriba)
        assertEquals(true, ct.pasado)  // en un tramo cuenta la media, no la velocidad del momento
        assertEquals(EstadoWidget.EXCESO, ct.estado)
    }

    @Test
    fun widgetParadoYSemaforo() {
        assertEquals(EstadoWidget.PARADO, contenidoWidget(false, 50.0, null, 90).estado)
        val f = contenidoWidget(true, 40.0, AvisoActivo(radar("fotorrojo"), 100.0, porCarretera = false, exceso = false), 50)
        assertEquals(null, f.limite)
        assertEquals(true, f.semaforo)
        assertEquals(false, f.pasado)
    }
}
