import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.config import get_settings

_password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_answer_key(question_id: int, option_position: int, option_text: str) -> str:
    """Ключ ответа хранится как HMAC-SHA-256; без серверного pepper его не восстановить."""

    pepper = get_settings().answer_key_pepper
    message = f"{question_id}:{option_position}:{option_text.strip()}".encode()
    return hmac.new(pepper.encode("utf-8"), message, hashlib.sha256).hexdigest()


def check_answer_key(
    stored_hash: str, question_id: int, option_position: int, option_text: str
) -> bool:
    candidate = hash_answer_key(question_id, option_position, option_text)
    return hmac.compare_digest(candidate, stored_hash)
