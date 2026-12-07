import base64
import hashlib

from cryptography.fernet import Fernet
from django.conf import settings


def _build_cipher(raw_key):
    if isinstance(raw_key, str):
        raw_key = raw_key.strip().encode("utf-8")
    try:
        return Fernet(raw_key)
    except Exception:
        # Derive a valid 32-byte URL-safe base64 Fernet key if a custom passphrase was provided
        derived = base64.urlsafe_b64encode(hashlib.sha256(raw_key).digest())
        return Fernet(derived)


cipher = _build_cipher(settings.BROKER_ENCRYPTION_KEY)


def encrypt(value):

    if not value:
        return value

    return cipher.encrypt(
        value.encode()
    ).decode()


def decrypt(value):

    if not value:
        return value

    return cipher.decrypt(
        value.encode()
    ).decode()