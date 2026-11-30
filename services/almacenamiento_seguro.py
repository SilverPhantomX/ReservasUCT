import keyring


SERVICIO = "TurtlyUsuario"
CLAVE = "refresh_token"


def guardar_token(token):
    keyring.set_password(
        SERVICIO,
        CLAVE,
        token
    )


def recuperar_token():
    return keyring.get_password(
        SERVICIO,
        CLAVE
    )


def eliminar_token():
    if recuperar_token() is not None:
        keyring.delete_password(
            SERVICIO,
            CLAVE
        )