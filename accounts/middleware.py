"""Lightweight per-IP rate limiting for anonymous, unauthenticated endpoints.

DRF's throttles never run for anonymous users on permission-protected API
views (``permission_denied`` raises ``NotAuthenticated`` before
``check_throttles``), so the login form — the main anonymous attack surface —
needs its own guard. Public registration is guarded the same way, with a
separate cache bucket so the two budgets cannot starve each other. Client IPs
come from ``REMOTE_ADDR``; ``X-Forwarded-For`` is only read when the direct peer
is an explicitly trusted proxy (``RISE_TRUSTED_PROXY_IPS``).
"""

import os
import time

from django.core.cache import cache
from django.http import HttpResponse

WINDOW_SECONDS = 300
MAX_ATTEMPTS = 10
# X-Forwarded-For is attacker-controlled unless the request really came through
# a proxy we own. Opt in with a comma-separated allowlist of proxy IPs.
TRUSTED_PROXY_IPS = frozenset(
    ip.strip()
    for ip in os.environ.get("RISE_TRUSTED_PROXY_IPS", "").split(",")
    if ip.strip()
)

PROTECTED_POSTS = {
    '/login': (
        'ratelimit:login:{ip}',
        'Too many sign-in attempts. Please wait a few minutes and try again.',
    ),
    '/register': (
        'ratelimit:register:{ip}',
        'Too many registration attempts. Please wait a few minutes and try again.',
    ),
}
# Kept for callers that import the original login key.
CACHE_KEY = PROTECTED_POSTS['/login'][0]


def client_ip(request):
    """Return the client IP without trusting attacker-controlled headers."""
    remote = request.META.get('REMOTE_ADDR', 'unknown')
    if remote not in TRUSTED_PROXY_IPS:
        return remote
    hops = [
        hop.strip()
        for hop in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')
        if hop.strip()
    ]
    # The rightmost hop was added by the proxy we trust.
    return hops[-1] if hops else remote


class LoginRateLimitMiddleware:
    """Throttle anonymous login and registration POSTs per client IP."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        protected = self._protected_post(request)
        if protected:
            key_template, message = protected
            if not self._allow(self._client_ip(request), key_template):
                return HttpResponse(message, status=429, content_type='text/plain')
        return self.get_response(request)

    @staticmethod
    def _protected_post(request):
        if request.method != 'POST':
            return None
        return PROTECTED_POSTS.get(request.path.rstrip('/'))

    @staticmethod
    def _client_ip(request):
        return client_ip(request)

    @staticmethod
    def _allow(ident, key_template=CACHE_KEY):
        key = key_template.format(ip=ident)
        now = time.time()
        history = [stamp for stamp in cache.get(key, []) if stamp > now - WINDOW_SECONDS]
        if len(history) >= MAX_ATTEMPTS:
            cache.set(key, history, WINDOW_SECONDS)
            return False
        history.append(now)
        cache.set(key, history, WINDOW_SECONDS)
        return True
