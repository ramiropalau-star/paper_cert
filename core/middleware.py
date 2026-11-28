import ipaddress
import logging
import uuid

from django.conf import settings
from django.http import HttpResponseForbidden, JsonResponse

from core.logging import request_id_var

logger = logging.getLogger(__name__)


class RequestIdMiddleware:
    """Propagate ``X-Request-ID`` (or a generated id) through the request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        request.request_id = request_id
        token = request_id_var.set(request_id)
        try:
            return self.get_response(request)
        finally:
            request_id_var.reset(token)


class RequestSizeLimitMiddleware:
    """Reject requests whose declared body exceeds the total request cap.

    This bounds the whole multipart body; the per-file cap stays in
    ``validate_upload`` so multi-file uploads are not rejected early.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        limit = settings.APP.get("request_max_bytes")
        raw_length = request.META.get("CONTENT_LENGTH", "")
        if limit and raw_length:
            try:
                content_length = int(raw_length)
            except (TypeError, ValueError):
                content_length = 0
            if content_length > int(limit):
                return JsonResponse(
                    {
                        "error": "request_too_large",
                        "limit_bytes": int(limit),
                    },
                    status=413,
                )
        return self.get_response(request)


# Machine-to-machine endpoints: they authenticate with tokens/signatures,
# not browser sessions, and must keep working from the docker network.
_EXEMPT_PATHS = ("/healthz", "/readyz")
_EXEMPT_PREFIXES = ("/internal/",)


_DEFAULT_TRUSTED_PROXIES = ("127.0.0.1", "::1")


def _is_trusted_proxy(remote_addr: str, trusted_entries) -> bool:
    if not remote_addr:
        return False
    try:
        remote_ip = ipaddress.ip_address(remote_addr)
    except ValueError:
        return False
    mapped = getattr(remote_ip, "ipv4_mapped", None)
    if mapped is not None:
        remote_ip = mapped
    for entry in trusted_entries or _DEFAULT_TRUSTED_PROXIES:
        try:
            net = ipaddress.ip_network(str(entry), strict=False)
            if remote_ip in net:
                return True
        except (ValueError, TypeError):
            continue
    return False


def _client_ip(request) -> str:
    remote_addr = request.META.get("REMOTE_ADDR", "").strip()
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "").strip()
    if forwarded:
        trusted = settings.APP.get("trusted_proxies") or _DEFAULT_TRUSTED_PROXIES
        if _is_trusted_proxy(remote_addr, trusted):
            return forwarded.split(",")[0].strip()
        logger.warning(
            "Ignored untrusted X-Forwarded-For '%s' from remote addr %s",
            forwarded,
            remote_addr,
        )
    return remote_addr


def _ip_allowed(client_ip: str, entries) -> bool:
    try:
        client = ipaddress.ip_address(client_ip)
    except ValueError:
        return False
    mapped = getattr(client, "ipv4_mapped", None)
    if mapped is not None:
        client = mapped
    for entry in entries:
        try:
            network = ipaddress.ip_network(str(entry), strict=False)
        except ValueError:
            continue
        try:
            if client in network:
                return True
        except TypeError:
            continue
    return False


class AllowedNetworksMiddleware:
    """Restrict browser access to the configured network ranges.

    ``APP["allowed_networks"]`` is a list of CIDRs (or plain IPs). Empty
    means allow every client (default). Internal API and health endpoints
    are always exempt — they are token-guarded and called container-to-
    container.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        entries = settings.APP.get("allowed_networks") or []
        if not entries:
            return self.get_response(request)
        path = request.path
        if path in _EXEMPT_PATHS or path.startswith(_EXEMPT_PREFIXES):
            return self.get_response(request)
        client_ip = _client_ip(request)
        if not _ip_allowed(client_ip, entries):
            logger.warning("Blocked request from %s to %s", client_ip, path)
            return HttpResponseForbidden("Acceso restringido a la red permitida.")
        return self.get_response(request)
