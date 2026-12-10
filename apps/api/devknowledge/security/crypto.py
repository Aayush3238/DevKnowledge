"""Encryption for provider credentials stored in the database."""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from devknowledge.config import Settings


class TokenCipher:
    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode("utf-8"))

    def encrypt(self, plaintext: str) -> bytes:
        return self._fernet.encrypt(plaintext.encode("utf-8"))

    def decrypt(self, ciphertext: bytes) -> str:
        try:
            return self._fernet.decrypt(ciphertext).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Stored credential could not be decrypted") from exc


def build_cipher(settings: Settings) -> TokenCipher:
    if not settings.encryption_key:
        raise ValueError("ENCRYPTION_KEY is required before storing provider credentials")
    return TokenCipher(settings.encryption_key)
