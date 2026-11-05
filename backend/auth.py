"""Password hashing + JWT issuing/verification, and the FastAPI
dependencies that replace trusting a client-supplied id.

Before this module existed, every endpoint took a *_id straight from the
request body or path and trusted it -- nothing stopped one student from
submitting a quiz as another by just changing a number in the JSON. Now
the caller's identity comes only from a signed JWT (via the
Authorization: Bearer <token> header); _require_role in main.py/admin.py
used to look a given id up and check its role, and require_role here does
the same thing but against the token's owner, not a number the client
chose.
"""
import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

import models
from database import get_db

# In production this MUST be set to a long random value (e.g. `openssl rand
# -hex 32`) via the JWT_SECRET environment variable -- every token is
# forgeable by anyone who knows the secret. The dev fallback below only
# exists so the prototype still runs with zero setup on a laptop. When
# ENV=production the app refuses to start without a real secret, so a deploy
# can never silently run on the publicly-known dev one.
DEV_JWT_SECRET = "dev-only-insecure-secret-do-not-use-in-production"
JWT_SECRET = os.environ.get("JWT_SECRET")
if os.environ.get("ENV", "").strip().lower() == "production":
    if not JWT_SECRET or JWT_SECRET == DEV_JWT_SECRET:
        raise RuntimeError(
            "JWT_SECRET must be set to a long random value when ENV=production "
            "(e.g. `openssl rand -hex 32`). Refusing to start with the insecure dev default."
        )
elif not JWT_SECRET:
    JWT_SECRET = DEV_JWT_SECRET
    print(
        "WARNING: JWT_SECRET is not set -- using an insecure development "
        "default. Set the JWT_SECRET environment variable (and ENV=production) "
        "before deploying this anywhere real."
    )
JWT_ALGORITHM = "HS256"
TOKEN_LIFETIME = timedelta(days=7)

_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        # Malformed hash (e.g. a row that predates login) -- never a match.
        return False


def create_access_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + TOKEN_LIFETIME,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db),
) -> models.User:
    if credentials is None:
        raise HTTPException(401, "Not authenticated -- include an Authorization: Bearer <token> header.")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Invalid or expired token -- log in again.")
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(401, "This token's user no longer exists.")
    request.state.user_id = user.id  # so the request log can say who made the call
    return user


def require_role(*roles: str):
    """Dependency factory: require_role("facilitator", "admin") rejects
    anyone whose token doesn't belong to one of those roles, the same gate
    _require_role used to apply to a client-supplied id."""

    def _dependency(user: models.User = Depends(get_current_user)) -> models.User:
        if user.role not in roles:
            raise HTTPException(403, f"Role '{user.role}' cannot do this.")
        return user

    return _dependency
