from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlsplit

import requests

from services.api_client import API_URL, TransporteAndroid


class TransporteAndroidTest(TestCase):
    @patch("services.api_client._depuracion_android", return_value=True)
    @patch.object(requests.Session, "send")
    def test_http_solo_en_debug_y_para_el_host_configurado(self, enviar, debug):
        host = urlsplit(API_URL).hostname
        permitido = requests.Request("GET", f"http://{host}/health/db").prepare()
        with TransporteAndroid() as transporte:
            transporte.send(permitido)
            enviar.assert_called_once_with(permitido)
            for url in (f"http://{host}:8080/", "http://example.invalid/"):
                with self.assertRaises(requests.exceptions.InvalidURL):
                    transporte.send(requests.Request("GET", url).prepare())
            debug.return_value = False
            with self.assertRaises(requests.exceptions.InvalidURL):
                transporte.send(permitido)
            seguro = requests.Request("GET", "https://example.invalid/").prepare()
            transporte.send(seguro)
            enviar.assert_called_with(seguro)
