"""Field-level encryption for sensitive data at rest.

Uses Fernet (symmetric AES-128-CBC with HMAC) to encrypt/decrypt
sensitive fields before they are stored in the database. The encryption
key is derived from the application's SECRET_KEY so no separate key
management is required for simple deployments.

For production, consider using a dedicated key management service
(HashiCorp Vault, AWS KMS, etc.) and replacing the derive function.
"""

import base64
import hashlib
import os
from typing import Optional

from cryptography.fernet import Fernet


def _derive_fernet_key(secret_key: str, salt: bytes) -> bytes:
    """Derive a 32-byte Fernet key from the application SECRET_KEY using PBKDF2.

    Args:
        secret_key: The application's SECRET_KEY.
        salt: A random salt.

    Returns:
        A 32-byte url-safe base64 key suitable for Fernet.
    """
    kdf = hashlib.pbkdf2_hmac('sha256', secret_key.encode('utf-8'), salt, 100000, dklen=32)
    return base64.urlsafe_b64encode(kdf)


def encrypt_field(plaintext: str, secret_key: str) -> str:
    """Encrypt a string value for storage, prepending a salt.

    Args:
        plaintext: The plaintext value to encrypt.
        secret_key: Application SECRET_KEY (used to derive Fernet key).

    Returns:
        A string in the format "salt.ciphertext".
    """
    salt = os.urandom(16)
    key = _derive_fernet_key(secret_key, salt)
    f = Fernet(key)
    ciphertext = f.encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return f"{base64.urlsafe_b64encode(salt).decode('utf-8')}.{ciphertext}"


def decrypt_field(salt_and_ciphertext: str, secret_key: str) -> Optional[str]:
    """Decrypt a previously encrypted string value.

    Args:
        salt_and_ciphertext: The "salt.ciphertext" string.
        secret_key: Application SECRET_KEY.

    Returns:
        Decrypted plaintext, or None if decryption fails.
    """
    try:
        salt_b64, ciphertext = salt_and_ciphertext.split('.')
        salt = base64.urlsafe_b64decode(salt_b64)
        key = _derive_fernet_key(secret_key, salt)
        f = Fernet(key)
        return f.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except Exception:
        return None
