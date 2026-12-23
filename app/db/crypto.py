"""Database column types that encrypt their contents."""

import base64
import hashlib
import hmac
import json
from functools import lru_cache

from cryptography.fernet import Fernet
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from app.config import get_settings


@lru_cache
def _cipher() -> Fernet:
    secret = get_settings().pii_encryption_key.get_secret_value()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def keyed_hash(purpose: str, value: str) -> str:
    """A one-way hash that cannot be reversed by trying every phone number without our key."""
    secret = get_settings().pii_encryption_key.get_secret_value().encode()
    return hmac.new(secret, f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


class EncryptedText(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else _cipher().encrypt(value.encode()).decode()

    def process_result_value(self, value, dialect):
        return None if value is None else _cipher().decrypt(value.encode()).decode()


class EncryptedJSON(EncryptedText):
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return super().process_bind_param(json.dumps(value, ensure_ascii=False), dialect)

    def process_result_value(self, value, dialect):
        text = super().process_result_value(value, dialect)
        return None if text is None else json.loads(text)
