from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel, MDIcon
from views.estilos import AZUL, BLANCO, BORDE, GRIS_TEXTO

PESTANA_DE = {'inicio': 'inicio', 'detalle_establecimiento': 'inicio',
              'calendario': 'calendario', 'formulario': 'calendario',
              'confirmacion_reserva': 'calendario', 'reservas': 'reservas', 'detalle_reserva': 'reservas', 'perfil': 'perfil'}


class Pestana(ButtonBehavior, MDBoxLayout):
    """Botón de la barra: ícono arriba y texto pequeño abajo, para que quepa en pantallas angostas."""
    def on_state(self, _, estado):
        self.md_bg_color = BORDE if estado == "down" else BLANCO


class BarraNavegacion(MDBoxLayout):
    def __init__(self, screen_manager, sesion_activa, **kwargs):
        super().__init__(size_hint_y=None, height=0, md_bg_color=BLANCO,
                         line_color=BORDE, **kwargs)
        self.sm = screen_manager
        self.sesion_activa = sesion_activa
        self.items = {}
        for icono, texto, destino in (
            ('home', 'Inicio', 'inicio'), ('calendar', 'Calendario', 'calendario'),
            ('ticket-outline', 'Reservas', 'reservas'), ('account', 'Perfil', 'perfil')
        ):
            ico = MDIcon(icon=icono, theme_text_color='Custom', pos_hint={'center_x': 0.5})
            lbl = MDLabel(text=texto, halign='center', adaptive_height=True,
                          font_style='Label', role='small', theme_text_color='Custom')
            pestana = Pestana(orientation='vertical', padding=(0, dp(10), 0, dp(8)), spacing=dp(2),
                              on_release=lambda _, d=destino: self.navegar(d))
            pestana.add_widget(ico)
            pestana.add_widget(lbl)
            self.add_widget(pestana)
            self.items[destino] = ico, lbl
        self.sm.bind(current=self.marcar)
        self.marcar()

    def navegar(self, destino):
        if self.sesion_activa() and not self.disabled and self.sm.current != destino:
            if destino == "calendario":
                self.sm.get_screen(destino).abrir_personal()
            self.sm.current = destino

    def marcar(self, *args):
        activa = PESTANA_DE.get(self.sm.current)
        visible = activa is not None and self.sesion_activa()
        self.opacity = int(visible)
        self.disabled = not visible
        self.height = dp(64) if visible else 0
        # La pestaña activa queda en el color principal y en negrita; las demás en gris.
        for destino, (ico, lbl) in self.items.items():
            color = AZUL if destino == activa else GRIS_TEXTO
            ico.text_color = lbl.text_color = color
            lbl.bold = destino == activa
