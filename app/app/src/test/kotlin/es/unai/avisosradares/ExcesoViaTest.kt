package es.unai.avisosradares

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ExcesoViaTest {

    /** Pasa velocidades de segundo en segundo y devuelve en qué segundos pita. */
    private fun pitidos(v: VigiaExcesoVia, velocidades: List<Double>, limite: Int?, radar: Boolean = false, desde: Int = 0): List<Int> =
        velocidades.mapIndexedNotNull { i, vel -> if (v.procesa((desde + i) * 1000L, vel, limite, radar)) desde + i else null }

    @Test
    fun margenes() {
        assertEquals(50, VigiaExcesoVia.umbral(30))
        assertEquals(70, VigiaExcesoVia.umbral(50))
        assertEquals(90, VigiaExcesoVia.umbral(60))
        assertEquals(150, VigiaExcesoVia.umbral(120))
    }

    @Test
    fun enUn50PitaA71PeroNoA70() {
        assertTrue(pitidos(VigiaExcesoVia(), List(10) { 70.0 }, 50).isEmpty())
        assertEquals(listOf(3), pitidos(VigiaExcesoVia(), List(10) { 71.0 }, 50))
    }

    @Test
    fun enUn60PitaA91PeroNoA85() {
        assertTrue(pitidos(VigiaExcesoVia(), List(10) { 85.0 }, 60).isEmpty())
        assertEquals(listOf(3), pitidos(VigiaExcesoVia(), List(10) { 91.0 }, 60))
    }

    @Test
    fun unSoloPitidoPorEpisodioYSeRearmaAlBajar() {
        val v = VigiaExcesoVia()
        // 100 en un 60 durante 20 s: un pitido; baja a 88 (no basta para rearmar) y vuelve: nada.
        assertEquals(listOf(3), pitidos(v, List(20) { 100.0 }, 60))
        assertTrue(pitidos(v, List(5) { 88.0 } + List(10) { 100.0 }, 60, desde = 20).isEmpty())
        // Baja a 84 (5 por debajo de 90) y vuelve a pasarse: pita otra vez.
        assertEquals(listOf(43), pitidos(v, List(5) { 84.0 } + List(10) { 100.0 }, 60, desde = 35))
    }

    @Test
    fun unPicoCortoNoPita() {
        assertTrue(pitidos(VigiaExcesoVia(), listOf(60.0, 95.0, 96.0, 60.0, 60.0), 60).isEmpty())
    }

    @Test
    fun alBajarElLimitePitaDeNuevo() {
        val v = VigiaExcesoVia()
        assertEquals(listOf(3), pitidos(v, List(10) { 160.0 }, 120))
        // Entra en un 80 sin frenar: nuevo límite, nuevo pitido.
        assertEquals(listOf(13), pitidos(v, List(10) { 140.0 }, 80, desde = 10))
    }

    @Test
    fun conRadarEnCursoNoPitaYAlAcabarSi() {
        val v = VigiaExcesoVia()
        assertTrue(pitidos(v, List(10) { 100.0 }, 50, radar = true).isEmpty())
        assertEquals(listOf(10), pitidos(v, List(3) { 100.0 }, 50, desde = 10))
    }

    @Test
    fun sinLimiteOSinVelocidadNoPita() {
        val v = VigiaExcesoVia()
        assertTrue(pitidos(v, List(10) { 200.0 }, null).isEmpty())
        assertFalse(v.procesa(20_000L, null, 50, false))
    }
}
