import logging

from django.apps import AppConfig

from .middleware import client_ip as _client_ip

logger = logging.getLogger('rise.auth')


def _audit_ip(request):
    """Client IP for audit logs, using the same trusted-proxy rule as throttling."""
    return _client_ip(request) if request is not None else '-'


class AccountsConfig(AppConfig):
    name = 'accounts'

    def ready(self):
        from django.contrib.auth.signals import (
            user_logged_in,
            user_login_failed,
            user_logged_out,
        )
        from django.dispatch import receiver

        @receiver(user_logged_in)
        def log_login_success(sender, request, user, **kwargs):
            logger.info(
                'login.success user=%s role=%s ip=%s',
                user.get_username(),
                getattr(user, 'role', '-'),
                _audit_ip(request),
            )

        @receiver(user_login_failed)
        def log_login_failed(sender, credentials, request=None, **kwargs):
            logger.warning(
                'login.failed username=%s ip=%s',
                (credentials or {}).get('username', '-'),
                _audit_ip(request),
            )

        @receiver(user_logged_out)
        def log_logout(sender, request, user, **kwargs):
            logger.info(
                'login.logout user=%s ip=%s',
                user.get_username() if user else '-',
                _audit_ip(request),
            )
