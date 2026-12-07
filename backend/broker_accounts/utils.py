from cryptography.fernet import Fernet
from django.conf import settings

cipher = Fernet(settings.BROKER_ENCRYPTION_KEY)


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