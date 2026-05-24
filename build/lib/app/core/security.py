from urllib.parse import urlparse

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings

security_scheme = HTTPBearer(auto_error=False)


def sanitize_url_for_log(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.hostname or "unknown-host"
    path = parsed.path or "/"
    return f"{parsed.scheme}://{host}{path}?[redacted]"


def verify_internal_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> None:
    if credentials is None or credentials.credentials != get_settings().internal_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
        )
