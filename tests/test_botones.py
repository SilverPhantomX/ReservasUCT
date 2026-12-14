import unittest

from kivy.app import App
from kivy.base import EventLoop
from kivy.core.window import Window
from kivy.input.motionevent import MotionEvent
from kivy.metrics import dp
from kivymd.app import MDApp
from kivymd.uix.label import MDLabel

from views.estilos import AZUL, GRIS_TEXTO
from views.inicio import InicioScreen


class AppPrueba(MDApp):
    pass


class Toque(MotionEvent):
    def depack(self, posicion):
        self.sx, self.sy = posicion
        self.profile = ["pos"]
        super().depack(posicion)

    def enviar(self, fase):
        EventLoop.post_dispatch_input(fase, self)


class ComprobacionBotones(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, App, "_running_app", App.get_running_app())
        self.app = AppPrueba()

    def renderizar(self, pantalla, ancho=320, alto=620):
        pantalla.size_hint = (None, None)
        pantalla.size = (dp(ancho), dp(alto))
        Window.add_widget(pantalla)
        self.addCleanup(Window.remove_widget, pantalla)
        self.dibujar()

    @staticmethod
    def dibujar():
        for _ in range(4):
            EventLoop.idle()

    def comprobar_boton(self, boton):
        self.assertIsNone(boton.size_hint_y)
        self.assertAlmostEqual(boton.height, dp(48))
        self.assertAlmostEqual(boton.etiqueta.center_y, boton.height / 2)
        self.assertLessEqual(boton.etiqueta.right, boton.width)
        if boton.icono:
            self.assertAlmostEqual(boton.icono.center_y, boton.height / 2)
            self.assertLess(boton.icono.right, boton.etiqueta.x)

    def test_catalogo_separa_botones_y_distingue_deshabilitado(self):
        pantalla = InicioScreen()
        pantalla._mostrar(pantalla.limpiar_filtros, True)
        self.renderizar(pantalla)
        mas, limpiar = pantalla.mas, pantalla.limpiar_filtros
        self.comprobar_boton(mas)
        self.comprobar_boton(limpiar)
        self.assertGreaterEqual(mas.y - limpiar.top, dp(12))
        self.assertNotEqual(mas.line_color, AZUL)
        self.assertEqual(tuple(mas.etiqueta.disabled_color), GRIS_TEXTO)
        self.assertEqual(limpiar.line_color, AZUL)
        self.assertGreater(mas.radius[0], 0)

    def test_catalogo_pulsa_una_vez_en_el_borde_y_respeta_deshabilitado(self):
        acciones = []
        pantalla = InicioScreen()
        self.renderizar(pantalla)
        boton = pantalla.mas
        boton.bind(on_release=lambda *_: acciones.append("más"))
        x, y = boton.to_window(boton.right - dp(5), boton.center_y)
        posicion = (x / (Window.width - 1), y / (Window.height - 1))
        toque = Toque("prueba", 0, posicion, is_touch=True, type_id="touch")
        toque.enviar("begin")
        toque.enviar("end")
        self.dibujar()
        self.assertEqual(acciones, [])

        boton.disabled = False
        pantalla.procesando = True
        toque = Toque("prueba", 1, posicion, is_touch=True, type_id="touch")
        toque.enviar("begin")
        toque.enviar("end")
        self.dibujar()
        self.assertEqual(acciones, ["más"])

    def test_arrastrar_el_catalogo_sobre_el_boton_no_lo_activa(self):
        acciones = []
        pantalla = InicioScreen()
        pantalla.lista.add_widget(MDLabel(size_hint_y=None, height=dp(740)))
        pantalla.cuerpo.parent.scroll_y = 0
        pantalla.procesando = True
        boton = pantalla.mas
        boton.disabled = False
        boton.bind(on_release=lambda *_: acciones.append("más"))
        self.renderizar(pantalla)

        x, y = boton.to_window(boton.center_x, boton.top - dp(5))
        toque = Toque(
            "prueba", 0, (x / (Window.width - 1), y / (Window.height - 1)),
            is_touch=True, type_id="touch",
        )
        toque.enviar("begin")
        toque.move((toque.sx, (y - dp(36)) / (Window.height - 1)))
        toque.enviar("update")
        toque.enviar("end")
        self.dibujar()
        self.assertEqual(acciones, [])
        self.assertGreater(pantalla.cuerpo.parent.scroll_y, 0)
