"""One language for the API: English, as in the FastAPI version (audit P-01).

LANGUAGE_CODE is "uk", so the Django admin (the quiz editor) speaks Ukrainian. Django
and DRF translate their own messages ("This field is required", "Method not allowed")
into that language too, while our own and Pydantic's messages are English: the API
answered in two languages at once. The frontend shows its own texts by error code; the
message is for developers and logs, so the API keeps it English.
"""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.utils import translation


class ApiInEnglishMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response
        self.admin_prefix = "/" + settings.APP.admin_url

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path.startswith(self.admin_prefix):
            return self.get_response(request)
        with translation.override("en"):
            return self.get_response(request)
