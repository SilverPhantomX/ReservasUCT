import requests


def obtener_perfil(sesion):
    """
    Pide al backend los datos del usuario y el resumen de sus reservas.
    Devuelve (errores, perfil, resumen); si hay errores, perfil y resumen son None.
    """
    try:
        perfil = sesion.get("/auth/perfil")
        resumen = sesion.get("/reservas/mis-reservas/resumen")
        if getattr(sesion, "acceso_local", lambda: False)() and perfil is not None and perfil.status_code == 200:
            return [], perfil.json(), resumen.json() if resumen is not None and resumen.status_code == 200 else {}

        if perfil is None or resumen is None:
            return ["Tu sesión expiró. Vuelve a iniciar sesión."], None, None

        if perfil.status_code != 200 or resumen.status_code != 200:
            return ["No se pudo cargar el perfil."], None, None

        sesion.usuario = perfil.json()
        return [], sesion.usuario, resumen.json()

    except requests.exceptions.RequestException:
        return ["No se pudo conectar con el servidor."], None, None
