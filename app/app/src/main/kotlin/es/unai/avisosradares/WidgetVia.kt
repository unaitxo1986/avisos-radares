package es.unai.avisosradares

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.os.SystemClock
import android.widget.RemoteViews

/**
 * Widget "Límite de la vía" (08/12/2026; Unai: "la velocidad de la vía la quiero siempre", también con Google
 * Maps en grande en Android Auto). Enseña la velocidad y la señal con el límite de la vía según TomTom o, con un
 * aviso, la del radar y la distancia (ver [contenidoWidget]).
 *
 * Se pone en la pantalla de inicio del móvil como cualquier widget. **Android Auto está preparando "widgets del
 * coche"** (anunciados en mayo de 2026; el 7/12/2026 aún no habían llegado a los usuarios): los widgets del móvil
 * aparecen junto a la tarjeta de música, encima de Google Maps. Cuando le lleguen a Unai, este widget es el que
 * se elige. **[sin verificar]** si Android Auto admitirá widgets de cualquier app y cada cuánto los repinta.
 *
 * El dibujo es un solo mapa de bits (como la ventana y la pantalla del coche, sin diseños XML complicados). El
 * servicio lo repinta cuando cambia lo que enseña, como mucho una vez por segundo.
 */
class WidgetVia : AppWidgetProvider() {

    override fun onUpdate(context: Context, gestor: AppWidgetManager, ids: IntArray) {
        ultimo = null
        pintar(context, contenidoWidget(ServicioRadares.enMarcha, ServicioRadares.velocidadKmh,
            ServicioRadares.avisoActual, null), forzar = true)
    }

    companion object {
        private const val ANCHO = 420
        private const val ALTO = 180
        private var ultimo: ContenidoWidget? = null
        private var ultimoMs = 0L

        /** Repinta todos los widgets puestos, si lo que enseñan ha cambiado (como mucho una vez por segundo). */
        fun pintar(ctx: Context, c: ContenidoWidget, forzar: Boolean = false) {
            val ahora = SystemClock.elapsedRealtime()
            if (!forzar && (c == ultimo || ahora - ultimoMs < 900)) return
            try {
                val gestor = AppWidgetManager.getInstance(ctx) ?: return
                val ids = gestor.getAppWidgetIds(ComponentName(ctx, WidgetVia::class.java))
                if (ids.isEmpty()) return
                val vistas = RemoteViews(ctx.packageName, R.layout.widget_via)
                vistas.setImageViewBitmap(R.id.widget_via_imagen, dibujar(c))
                val abrir = PendingIntent.getActivity(ctx, 7, Intent(ctx, MainActivity::class.java),
                    PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
                vistas.setOnClickPendingIntent(R.id.widget_via_imagen, abrir)
                gestor.updateAppWidget(ids, vistas)
                ultimo = c
                ultimoMs = ahora
            } catch (e: Throwable) {
                Registro.anota(ctx, "WIDGET", "no se pudo pintar: ${e.message}")
            }
        }

        private val letra = Typeface.create("sans-serif-condensed", Typeface.BOLD_ITALIC)

        private fun dibujar(c: ContenidoWidget): Bitmap {
            val bmp = Bitmap.createBitmap(ANCHO, ALTO, Bitmap.Config.ARGB_8888)
            val lienzo = Canvas(bmp)
            val fondo = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                color = when (c.estado) {
                    EstadoWidget.PARADO -> Color.parseColor("#E61A1A22")
                    EstadoWidget.NORMAL -> Color.parseColor("#E61B5E20")
                    EstadoWidget.AVISO -> Color.parseColor("#F0E65100")
                    EstadoWidget.EXCESO -> Color.parseColor("#F0B71C1C")
                }
            }
            lienzo.drawRoundRect(RectF(0f, 0f, ANCHO.toFloat(), ALTO.toFloat()), 36f, 36f, fondo)

            // Izquierda: la velocidad (roja si pasa del límite enseñado) y "km/h".
            val vel = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                typeface = letra
                textAlign = Paint.Align.CENTER
                color = if (c.pasado) Color.parseColor("#FF5252") else Color.WHITE
                textSize = if (c.velocidad.length >= 3) 96f else 112f
                if (c.pasado) setShadowLayer(6f, 0f, 0f, Color.BLACK)
            }
            val xVel = ANCHO * 0.29f
            lienzo.drawText(c.velocidad, xVel, ALTO * 0.62f, vel)
            val kmh = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                typeface = letra
                textAlign = Paint.Align.CENTER
                color = Color.parseColor("#CCFFFFFF")
                textSize = 30f
            }
            lienzo.drawText("km/h", xVel, ALTO * 0.86f, kmh)

            // Derecha: la señal (o el semáforo) y, debajo, la distancia y qué es ("VÍA", "RADAR"...).
            val xSenal = ANCHO * 0.74f
            val conTextoArriba = c.arriba.isNotEmpty()
            val d = if (conTextoArriba) 104f else 122f
            val ySenal = if (conTextoArriba) 62f else 74f
            if (c.estado == EstadoWidget.PARADO) {
                dibujarSenal(lienzo, xSenal, ySenal, d, null)
            } else {
                dibujarSenal(lienzo, xSenal, ySenal, d, c.limite, c.semaforo)
            }
            val txt = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                typeface = letra
                textAlign = Paint.Align.CENTER
                color = Color.WHITE
            }
            if (conTextoArriba) {
                txt.textSize = 30f
                lienzo.drawText(c.arriba, xSenal, ALTO - 34f, txt)
                txt.textSize = 22f
                lienzo.drawText(c.abajo, xSenal, ALTO - 10f, txt)
            } else {
                txt.textSize = 28f
                lienzo.drawText(c.abajo, xSenal, ALTO - 14f, txt)
            }
            return bmp
        }
    }
}
