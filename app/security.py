import hashlib
import hmac

from app.config import settings

_TOKEN_CONTEXT = b"class-pulse-admin-v1"


def admin_token() -> str:
    return hmac.new(settings.admin_password.encode(), _TOKEN_CONTEXT, hashlib.sha256).hexdigest()


def verify_password(candidate: str) -> bool:
    return hmac.compare_digest(candidate.encode(), settings.admin_password.encode())


def verify_admin_token(candidate: str) -> bool:
    return hmac.compare_digest(candidate, admin_token())
