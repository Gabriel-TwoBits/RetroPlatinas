import os
from datetime import timedelta

from .base import *  # noqa: F401, F403

DEBUG = False

ALLOWED_HOSTS = os.environ["DJANGO_ALLOWED_HOSTS"].split(",")
PRIVACY_CONTACT_EMAIL = os.environ["PRIVACY_CONTACT_EMAIL"]

if not SECRET_KEY:  # noqa: F405
    raise ValueError("DJANGO_SECRET_KEY env var must be set in production")

# The site is reached only through a Cloudflare Tunnel, which ends TLS and names the client.
# TRADEOFF: both headers are trusted as sent, which holds only while no port of the web container
# is published; check the address against Cloudflare's ranges if it ever is.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CLIENT_IP_HEADER = "HTTP_CF_CONNECTING_IP"

SECURE_SSL_REDIRECT = True
# The container's health check calls in plain HTTP from inside.
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# TRADEOFF: browsers keep HSTS for its whole duration, so it starts short; raise it to a year once
# the domain has served HTTPS for a while.
SECURE_HSTS_SECONDS = int(timedelta(days=1).total_seconds())
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Hashed names, so browsers can cache the files for good; collectstatic writes them.
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

SMTP_SUBMISSION_PORT = 587
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ["DJANGO_EMAIL_HOST"]
EMAIL_PORT = int(os.environ.get("DJANGO_EMAIL_PORT", SMTP_SUBMISSION_PORT))
EMAIL_HOST_USER = os.environ["DJANGO_EMAIL_HOST_USER"]
EMAIL_HOST_PASSWORD = os.environ["DJANGO_EMAIL_HOST_PASSWORD"]
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = os.environ["DJANGO_DEFAULT_FROM_EMAIL"]
SERVER_EMAIL = DEFAULT_FROM_EMAIL
