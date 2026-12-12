from functools import lru_cache
from kivy.utils import platform


@lru_cache(maxsize=1)
def configurar_graficos():
    if platform != "android":
        return

    from kivy.lang import Builder
    from kivymd.uix.behaviors.ripple_behavior import (
        CircularRippleBehavior, M3CommonRipple, RectangularRippleBehavior,
    )
    def sin_ripple(self, *_):
        return None

    # Abarca los controles creados por KivyMD en KV y evita también que el
    # ripple M3 cree su FBO antes de que el usuario toque el control.
    Builder.load_string("""
<RectangularRippleBehavior,CircularRippleBehavior,M3CommonRipple,MDSwitch>:
    ripple_effect: False
""")
    RectangularRippleBehavior.call_ripple_animation_methods = sin_ripple
    CircularRippleBehavior.call_ripple_animation_methods = sin_ripple
    M3CommonRipple.call_ripple_animation_methods = sin_ripple
    M3CommonRipple.init_fbos = sin_ripple
