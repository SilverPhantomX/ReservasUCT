from kivy.metrics import dp
from kivymd.uix.anchorlayout import MDAnchorLayout
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonIcon, MDButtonText
from views.estilos import AZUL

PESTANA_DE = {'inicio': 'inicio', 'calendario': 'calendario',
              'formulario': 'calendario', 'reservas': 'reservas', 'perfil': 'perfil'}


class BarraNavegacion(MDBoxLayout):
    def __init__(self, screen_manager, **kwargs):
        super().__init__(size_hint_y=None, height=0, md_bg_color=AZUL, **kwargs)
        self.sm = screen_manager
        self.items = {}
        for icono, texto, destino in (
            ('home', 'Inicio', 'inicio'), ('calendar', 'Calendario', 'calendario'),
            ('ticket-outline', 'Reservas', 'reservas'), ('account', 'Perfil', 'perfil')
        ):
            ico = MDButtonIcon(icon=icono, theme_icon_color='Custom', icon_color=(1, 1, 1, 1))
            lbl = MDButtonText(text=texto, theme_text_color='Custom')
            boton = MDButton(ico, lbl, style='text', theme_width='Custom',
                             size_hint_x=1,
                             on_release=lambda _, d=destino: self.navegar(d))
            zona = MDAnchorLayout(size_hint_x=1, anchor_x='center', anchor_y='center')
            zona.add_widget(boton)
            self.add_widget(zona)
            self.items[destino] = ico, lbl
        self.sm.bind(current=self.marcar)
        self.marcar()

    def navegar(self, destino):
        if not self.disabled and self.sm.current != destino:
            self.sm.current = destino

    def marcar(self, *args):
        activa = PESTANA_DE.get(self.sm.current)
        visible = activa is not None
        self.opacity = int(visible)
        self.disabled = not visible
        self.height = dp(70) if visible else 0
        for destino, (ico, lbl) in self.items.items():
            color = (1, 1, 1, 1 if destino == activa else 0.65)
            ico.icon_color = lbl.text_color = color
