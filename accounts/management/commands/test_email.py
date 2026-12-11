"""Verify the configured RISE email backend by sending a test message."""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Send a test email to confirm password-reset mail is configured."

    def add_arguments(self, parser):
        parser.add_argument(
            "to",
            nargs="?",
            help="Recipient address (defaults to the configured sender).",
        )

    def handle(self, *args, **options):
        recipient = options.get("to") or settings.EMAIL_HOST_USER or settings.DEFAULT_FROM_EMAIL
        using_smtp = "smtp" in settings.EMAIL_BACKEND.lower()

        self.stdout.write("Email backend : %s" % settings.EMAIL_BACKEND)
        if using_smtp:
            self.stdout.write(
                "SMTP server   : %s:%s (TLS=%s, SSL=%s)"
                % (
                    settings.EMAIL_HOST,
                    settings.EMAIL_PORT,
                    settings.EMAIL_USE_TLS,
                    settings.EMAIL_USE_SSL,
                )
            )
            if not all(
                [settings.EMAIL_HOST, settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD]
            ):
                raise CommandError(
                    "SMTP is selected but host, user, or password is missing. "
                    "Copy .env.example to .env and set RISE_EMAIL_HOST, "
                    "RISE_EMAIL_HOST_USER and RISE_EMAIL_HOST_PASSWORD."
                )
        else:
            self.stdout.write(
                self.style.WARNING(
                    "Console backend is active: no real email will be delivered. "
                    "Fill in RISE_EMAIL_* in .env to enable SMTP."
                )
            )

        subject = "RISE email test"
        text_body = (
            "Hello,\n\n"
            "This is a test message from the RISE Student Support System. "
            "If you received it, password-reset emails are working correctly.\n\n"
            "— RISE, Guimba Senior High School\n"
        )
        html_body = """
        <div style="margin:0;padding:24px;background:#f3f7f4;font-family:Arial,sans-serif;">
          <div style="max-width:560px;margin:0 auto;background:#ffffff;border-radius:14px;
                      padding:32px;border:1px solid #dfe8e2;">
            <div style="font-size:20px;font-weight:800;color:#0f4d2c;">RISE</div>
            <div style="font-size:12px;color:#6b7d72;">Guimba Senior High School</div>
            <h1 style="font-size:22px;color:#123a25;margin:24px 0 10px;">Email test successful</h1>
            <p style="font-size:14px;line-height:1.6;color:#3d4d44;">
              Hello, this is a test message from the RISE Student Support System.
              If you received it, password-reset emails are working correctly.
            </p>
            <p style="font-size:12px;color:#6b7d72;margin-top:28px;">— RISE</p>
          </div>
        </div>
        """
        message = EmailMultiAlternatives(
            subject, text_body, settings.DEFAULT_FROM_EMAIL, [recipient]
        )
        message.attach_alternative(html_body, "text/html")

        self.stdout.write("From          : %s" % settings.DEFAULT_FROM_EMAIL)
        self.stdout.write("To            : %s" % recipient)

        try:
            sent = message.send(fail_silently=False)
        except Exception as exc:
            raise CommandError(
                "Failed to send email: %s\n"
                "Checks: Gmail needs an App Password (not the account password); "
                "port 587 uses TLS, port 465 uses SSL; some networks block SMTP."
                % exc
            ) from exc

        if not sent:
            raise CommandError("The email backend reported that no message was sent.")

        self.stdout.write(self.style.SUCCESS("Test email sent successfully."))
        if not using_smtp:
            self.stdout.write("The message was printed in the runserver terminal.")
