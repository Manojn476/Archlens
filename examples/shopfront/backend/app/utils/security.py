import time

import jwt
from passlib.hash import bcrypt

from app.config import settings


def verify_password(plain, hashed):
    return bcrypt.verify(plain, hashed)


def create_token(user_id):
    payload = {"sub": str(user_id), "exp": int(time.time()) + 3600}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
