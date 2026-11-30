import requests

from config.api_config import API_URL, API_TIMEOUT


class APIClient:

    def __init__(self):
        self.base_url = API_URL
        self.timeout = API_TIMEOUT

    def get(self, endpoint, **kwargs):
        return requests.get(
            f"{self.base_url}{endpoint}",
            timeout=self.timeout,
            **kwargs
        )

    def post(self, endpoint, datos=None, **kwargs):
        return requests.post(
            f"{self.base_url}{endpoint}",
            json=datos,
            timeout=self.timeout,
            **kwargs
        )