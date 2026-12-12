from datetime import datetime

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.scrollview import MDScrollView

from services.reserva_service import (
    formatear_fecha_hora_iso,
    formatear_hora_iso,
    formatear_precio,
    parsear_iso_local,
)
from views.componentes import (
    ajustar_ancho,
    banner,
    boton_contorno,
    boton_principal,
    chip,
    estado_vacio,
    fila_icono,
    tarjeta,
)
from views.estilos import AZUL, AZUL_SUAVE, BLANCO, FONDO, GRIS_TEXTO, NARANJO, VERDE


class ConfirmacionReservaScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(theme_bg_color="Custom", md_bg_color=FONDO, **kwargs)
        self.reserva = None

        raiz = MDBoxLayout(orientation="vertical")
        raiz.add_widget(banner("Resultado de reserva", "Resumen de tu solicitud"))

        self.contenido = MDBoxLayout(
            orientation="vertical",
            adaptive_height=True,
            spacing=dp(14),
        )
        ajustar_ancho(self.contenido)

        scroll = MDScrollView()
        scroll.add_widget(self.contenido)
        raiz.add_widget(scroll)
        self.add_widget(raiz)

        self._renderizar_vacio()

    def _renderizar_vacio(self):
        self.contenido.clear_widgets()
        self.contenido.add_widget(
            estado_vacio(
                "ticket-confirmation-outline",
                "Sin reserva reciente",
                "Cuando realices una reserva verás aquí su comprobante y código de acceso.",
            )
        )
        self.contenido.add_widget(
            boton_contorno("VOLVER AL INICIO", AZUL, lambda *_: setattr(self.manager, "current", "inicio"))
        )

    def mostrar_resultado(
        self,
        reserva,
        establecimiento=None,
        servicio=None,
        recurso=None,
        reglas=None,
        horario_slot=None,
    ):
        self.reserva = reserva
        self.contenido.clear_widgets()
        if not reserva:
            self._renderizar_vacio()
            return

        # Marcar perfil como desactualizado para que recargue el resumen al visitarlo
        try:
            self.manager.get_screen("perfil").cargado = False
        except Exception:
            pass

        est_info = reserva.get("establecimiento") or establecimiento or {}
        srv_info = reserva.get("servicio") or servicio or {}
        rec_info = reserva.get("recurso") or recurso or {}

        zona = est_info.get("zona_horaria") or (establecimiento or {}).get("zona_horaria")
        tz_respaldo = None
        if horario_slot and horario_slot.get("fecha_inicio"):
            try:
                tz_respaldo = datetime.fromisoformat(
                    horario_slot["fecha_inicio"].replace("Z", "+00:00")
                ).tzinfo
            except ValueError:
                tz_respaldo = None

        estado = reserva.get("estado", "Pendiente")
        confirmada = estado == "Confirmada"
        color_estado = VERDE if confirmada else NARANJO
        icono_estado = "check-circle" if confirmada else "clock-outline"
        titulo_estado = "¡Reserva confirmada!" if confirmada else "Reserva pendiente de confirmación"

        # Cabecera visual del resultado
        cabecera = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        cabecera.add_widget(
            MDIcon(
                icon=icono_estado,
                theme_icon_color="Custom",
                icon_color=color_estado,
                theme_font_size="Custom",
                font_size=dp(56),
                pos_hint={"center_x": 0.5},
            )
        )
        cabecera.add_widget(
            MDLabel(
                text=titulo_estado,
                halign="center",
                bold=True,
                adaptive_height=True,
                font_style="Headline",
                role="small",
            )
        )
        caja_chip = MDBoxLayout(adaptive_size=True, pos_hint={"center_x": 0.5})
        caja_chip.add_widget(chip(estado, color_estado))
        cabecera.add_widget(caja_chip)

        if not confirmada and reserva.get("fecha_expiracion"):
            expira = formatear_fecha_hora_iso(reserva["fecha_expiracion"], zona, tz_respaldo)
            cabecera.add_widget(
                MDLabel(
                    text=f"El establecimiento tiene hasta el {expira} para confirmar tu reserva.",
                    halign="center",
                    adaptive_height=True,
                    theme_text_color="Custom",
                    text_color=GRIS_TEXTO,
                    font_style="Body",
                    role="small",
                )
            )
        elif not confirmada:
            cabecera.add_widget(
                MDLabel(
                    text="Recibirás confirmación cuando el establecimiento apruebe tu solicitud.",
                    halign="center",
                    adaptive_height=True,
                    theme_text_color="Custom",
                    text_color=GRIS_TEXTO,
                    font_style="Body",
                    role="small",
                )
            )

        self.contenido.add_widget(tarjeta(cabecera, color=BLANCO))

        # Código de acceso si aplica
        codigo = reserva.get("codigo_acceso")
        if codigo:
            bloque_codigo = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
            bloque_codigo.add_widget(
                MDLabel(
                    text="Código de acceso",
                    halign="center",
                    adaptive_height=True,
                    theme_text_color="Custom",
                    text_color=GRIS_TEXTO,
                )
            )
            bloque_codigo.add_widget(
                MDLabel(
                    text=str(codigo),
                    halign="center",
                    bold=True,
                    adaptive_height=True,
                    font_style="Headline",
                    role="medium",
                    theme_text_color="Custom",
                    text_color=AZUL,
                )
            )
            self.contenido.add_widget(tarjeta(bloque_codigo, color=AZUL_SUAVE))

        # Detalle completo de la reserva
        inicio_dt = parsear_iso_local(reserva["fecha_inicio"], zona, tz_respaldo)
        fecha_texto = inicio_dt.strftime("%d/%m/%Y")
        hora_inicio = inicio_dt.strftime("%H:%M")
        hora_termino = formatear_hora_iso(reserva["fecha_termino"], zona, tz_respaldo)
        precio = formatear_precio(reserva.get("precio", 0), reserva.get("moneda", "CLP"))

        nombre_recurso = rec_info.get("nombre") or f"Recurso #{reserva.get('id_recurso', '')}"
        if rec_info.get("tipo"):
            nombre_recurso = f"{nombre_recurso} ({rec_info['tipo']})"

        detalles = [
            MDLabel(
                text=f"Comprobante #{reserva.get('id_reserva', '')}",
                bold=True,
                adaptive_height=True,
                font_style="Title",
                role="small",
            ),
            fila_icono("store-outline", est_info.get("nombre", "Establecimiento")),
            fila_icono("room-service-outline", srv_info.get("nombre", "Servicio")),
            fila_icono("door-open", nombre_recurso),
            fila_icono("calendar-outline", f"Fecha: {fecha_texto}"),
            fila_icono("clock-outline", f"Horario: {hora_inicio} - {hora_termino}"),
            fila_icono(
                "account-group-outline",
                f"Personas: {reserva.get('cantidad_personas', 1)}",
            ),
            fila_icono("cash", f"Total: {precio}"),
        ]

        ubicacion = ", ".join(est_info[k] for k in ("direccion", "ciudad") if est_info.get(k))
        if ubicacion:
            detalles.append(fila_icono("map-marker-outline", ubicacion))
        if reserva.get("motivo"):
            detalles.append(fila_icono("text-box-outline", f"Motivo: {reserva['motivo']}"))
        if reserva.get("observaciones"):
            detalles.append(fila_icono("note-text-outline", f"Observaciones: {reserva['observaciones']}"))

        self.contenido.add_widget(tarjeta(*detalles, color=BLANCO))

        # Botones de navegación
        self.contenido.add_widget(
            boton_principal(
                "VER MIS RESERVAS",
                lambda *_: setattr(self.manager, "current", "reservas"),
                icono="ticket-outline",
            )
        )
        self.contenido.add_widget(
            boton_contorno(
                "VOLVER AL INICIO",
                AZUL,
                lambda *_: setattr(self.manager, "current", "inicio"),
                icono="home-outline",
            )
        )
