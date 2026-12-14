"""Ajusta el contenido al área visible de la superficie SDL en Android."""

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.utils import platform

from services.logging_seguro import registrar_error_tarea
from views.estilos import AZUL


def caja_visible(superficie, visible, tamano):
    x, y, ancho, alto = superficie
    izq, sup, der, inf = visible
    izquierda = max(x, izq)
    arriba = max(y, sup)
    derecha = min(x + ancho, der)
    abajo = min(y + alto, inf)
    if derecha <= izquierda or abajo <= arriba or not ancho or not alto:
        return None

    sx, sy = tamano[0] / ancho, tamano[1] / alto
    return ((izquierda - x) * sx, (y + alto - abajo) * sy,
            (derecha - izquierda) * sx, (abajo - arriba) * sy)


def preparar_area_android(raiz):
    if platform != "android":
        return None

    try:
        from android.runnable import run_on_ui_thread
        from jnius import autoclass

        actividad = autoclass("org.kivy.android.PythonActivity")
        sdk = autoclass("android.os.Build$VERSION").SDK_INT
        rectangulo = autoclass("android.graphics.Rect")
        tipos = autoclass("android.view.WindowInsets$Type") if sdk >= 30 else None
    except Exception as error:
        registrar_error_tarea(error)
        Window.softinput_mode = "resize"
        return None

    Window.clearcolor = AZUL
    Window.softinput_mode = ""
    estado = {"geometria": None, "foco": None, "pendiente": False, "configurado": False}

    def aplicar(superficie, visible, teclado):
        estado["pendiente"] = False
        if raiz.parent is None:
            return
        caja = caja_visible(superficie, visible, Window.size)
        if caja is None:
            return
        cambio = caja != estado["geometria"]
        if cambio:
            estado["geometria"] = caja
            raiz.size_hint = (None, None)
            raiz.pos, raiz.size = caja[:2], caja[2:]

        if teclado is None:
            teclado = Window.keyboard_height > 0
        campo = next((w for w in raiz.walk() if isinstance(w, TextInput) and w.focus), None) if teclado else None
        if campo is not None and (cambio or campo is not estado["foco"]):
            padre = campo.parent
            while padre is not None and not isinstance(padre, ScrollView):
                padre = padre.parent
            if padre is not None:
                Clock.schedule_once(lambda _: padre.scroll_to(campo, padding=12) if campo.focus else None, 0)
        estado["foco"] = campo

    @run_on_ui_thread
    def consultar():
        try:
            ventana = actividad.mActivity.getWindow()
            decor = ventana.getDecorView()
            superficie = actividad.getSurface()
            if not estado["configurado"]:
                color = autoclass("android.graphics.Color").parseColor("#02A88A")
                ventana.setStatusBarColor(color)
                ventana.setNavigationBarColor(color)
                decor.setSystemUiVisibility(decor.getSystemUiVisibility() & ~(8192 | 16))
                ventana.setSoftInputMode(16)  # SOFT_INPUT_ADJUST_RESIZE
                estado["configurado"] = True
            posicion = [0, 0]
            superficie.getLocationOnScreen(posicion)
            limites_sdl = (*posicion, superficie.getWidth(), superficie.getHeight())
            marco = rectangulo()
            decor.getWindowVisibleDisplayFrame(marco)
            insets = decor.getRootWindowInsets() if tipos is not None else None
            teclado = None
            if insets is not None:
                limites = ventana.getWindowManager().getCurrentWindowMetrics().getBounds()
                barras = insets.getInsets(tipos.systemBars() | tipos.displayCutout())
                ime = insets.getInsets(tipos.ime())
                teclado = bool(insets.isVisible(tipos.ime()))
                visible = (
                    limites.left + barras.left, limites.top + barras.top,
                    limites.right - barras.right, limites.bottom - max(barras.bottom, ime.bottom),
                )
            else:
                visible = (marco.left, marco.top, marco.right, marco.bottom)
            Clock.schedule_once(lambda _: aplicar(limites_sdl, visible, teclado), 0)
        except Exception as error:
            registrar_error_tarea(error)
            def recuperar(_):
                evento.cancel()
                raiz.size_hint = (1, 1)
                raiz.pos = (0, 0)
                Window.softinput_mode = "resize"

            Clock.schedule_once(recuperar, 0)

    def sondear(_):
        if not estado["pendiente"]:
            estado["pendiente"] = True
            consultar()

    evento = Clock.schedule_interval(sondear, 0.12)
    return evento
