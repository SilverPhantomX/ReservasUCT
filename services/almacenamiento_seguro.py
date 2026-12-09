from kivy.utils import platform

SERVICIO = "TurtlyUsuario"
CLAVE = "refresh_token"

_token_memoria = None

if platform != "android":
    import keyring


def guardar_token(token):
    global _token_memoria

    if platform == "android":
        _token_memoria = token
    else:
        keyring.set_password(SERVICIO, CLAVE, token)


def recuperar_token():
    if platform == "android":
        return _token_memoria

    return keyring.get_password(SERVICIO, CLAVE)


def eliminar_token():
    global _token_memoria

    if platform == "android":
        _token_memoria = None
    else:
        if recuperar_token() is not None:
            keyring.delete_password(SERVICIO, CLAVE)