"""One place for calls to outside services, so failures look the same everywhere."""
import requests

HEADERS = {"User-Agent": "weather-truck-routing/1.0 (github.com/Zaimr49/weather-truck-routing)"}


class UpstreamError(Exception):
    """An outside service failed. The message is safe to show to the user."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def request_json(service: str, method: str, url: str, **kwargs):
    try:
        response = requests.request(method, url, headers=HEADERS, timeout=25, **kwargs)
    except requests.RequestException as error:
        raise UpstreamError(f"The {service} service could not be reached. Please try again.") from error
    if response.status_code == 429:
        raise UpstreamError(f"The free {service} service is at its limit. Wait a minute and try again.", 429)
    if not response.ok:
        raise UpstreamError(f"The {service} service could not answer this request.", response.status_code)
    try:
        return response.json()
    except ValueError as error:
        raise UpstreamError(f"The {service} service sent an unreadable answer.") from error
