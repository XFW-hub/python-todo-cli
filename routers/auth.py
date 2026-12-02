from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from database import User, get_db
from schemas.user import UserRegister, UserResponse, TokenResponse
from security import hash_password, verify_password, create_access_token
from dependencies import get_current_user


router = APIRouter(
    prefix="/auth",
    tags=["auth"],
)


# 1. 用户注册接口
@router.post(
    "/register",
    response_model=UserResponse,
    status_code=201,
)
def register(
    payload: UserRegister,
    session: Session = Depends(get_db),
):
    # 检查用户名是否重复
    existing_user = session.scalar(
        select(User).where(
            User.username == payload.username
        )
    )

    if existing_user is not None:
        raise HTTPException(
            status_code=409,
            detail="Username already exists",
        )

    # 检查邮箱是否重复
    existing_email = session.scalar(
        select(User).where(
            User.email == payload.email
        )
    )

    if existing_email is not None:
        raise HTTPException(
            status_code=409,
            detail="Email already exists",
        )

    # 创建用户 ORM 对象
    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        is_active=True,
    )

    # 写入数据库
    try:
        session.add(user)
        session.commit()

    except IntegrityError:
        session.rollback()

        raise HTTPException(
            status_code=409,
            detail="User registration conflict",
        )

    session.refresh(user)

    return user


# 2. 用户登录接口
@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: Session = Depends(get_db),
):
    # 根据用户名查询用户
    user = session.scalar(
        select(User).where(
            User.username == form_data.username
        )
    )

    # 验证用户名和密码
    if user is None or not verify_password(
        form_data.password,
        user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 检查用户是否被禁用
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user",
        )

    # 生成 JWT
    token = create_access_token(user.id)

    return TokenResponse(
        access_token=token,
        token_type="bearer",
    )


# 3. 获取当前用户信息
@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: User = Depends(get_current_user),
):
    return current_user