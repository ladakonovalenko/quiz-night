"""Health probes of the platform (Kubernetes kubelet, Cloud Run) are answered by IP.

A probe calls the container directly at its own address, so the Host header is an IP
(or missing), never one of ALLOWED_HOSTS, and Django would answer 400 Bad Request: the
platform would then restart a healthy instance. For GET /health and /ready that did not
come through a proxy (no X-Forwarded-For: a client on the internet always passes one),
the Host is set to the first allowed host before anything reads it. Both answers carry
no data worth protecting; every other path keeps the strict host check.
"""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.http.request import split_domain_port, validate_host

PROBE_PATHS = frozenset({"/health", "/ready"})


class ProbeHostMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if (
            request.path in PROBE_PATHS
            and request.method in {"GET", "HEAD"}
            and "HTTP_X_FORWARDED_FOR" not in request.META
        ):
            allowed = [h for h in settings.ALLOWED_HOSTS if h != "*" and not h.startswith(".")]
            domain, _ = split_domain_port(request.META.get("HTTP_HOST", ""))
            if allowed and not validate_host(domain, settings.ALLOWED_HOSTS):
                request.META["HTTP_HOST"] = allowed[0]
        return self.get_response(request)
