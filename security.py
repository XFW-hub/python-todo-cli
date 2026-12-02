import os
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash


# 1. 加载环境变量
load_dotenv()

SECRET_KEY = os.environ["JWT_SECRET_KEY"]

ALGORITHM = os.getenv(
    "JWT_ALGORITHM", "HS256"
)

ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)


# 2. 创建密码哈希工具
password_hasher = PasswordHash.recommended()


# 3. 密码哈希
def hash_password(password: str) -> str:
    return password_hasher.hash(password)


# 4. 密码验证
def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    return password_hasher.verify(
        plain_password,
        hashed_password,
    )


# 5. 生成 JWT
def create_access_token(
    user_id: int,
    expires_minutes: int = ACCESS_TOKEN_EXPIRE_MINUTES,
) -> str:

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes
    )

    payload = {
        "sub": str(user_id),
        "exp": expire,
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


# 6. 验证并解析 JWT
def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        SECRET_KEY,
        algorithms=[ALGORITHM],
        options={"require": ["sub", "exp"]},
    )