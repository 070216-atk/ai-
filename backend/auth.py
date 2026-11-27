"""
认证模块 —— 注册 / 登录 / JWT 校验
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import database as db

router = APIRouter(prefix="/api/auth", tags=["auth"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


# ============================================================
# 请求/响应模型
# ============================================================

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str | None = Field(default=None, max_length=120)
    password: str = Field(..., min_length=6, max_length=100)
    nickname: str | None = Field(default=None, max_length=50)


class LoginRequest(BaseModel):
    # 前端传 JSON；同时保留 OAuth2 form 兼容性下面再处理
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str


class UserInfo(BaseModel):
    id: int
    username: str
    email: str
    nickname: str | None


# ============================================================
# 注册 & 登录
# ============================================================

@router.post("/register", response_model=TokenResponse)
def register(req: RegisterRequest, session: Session = Depends(db.get_db)):
    # 用户名唯一性（邮箱可选，只在提供时检查）
    q = db.User.username == req.username
    if req.email:
        q = (q) | (db.User.email == req.email)
    existing = session.query(db.User).filter(q).first()
    if existing:
        raise HTTPException(status_code=400, detail="用户名或邮箱已被注册")

    user = db.User(
        username=req.username,
        email=req.email or None,
        hashed_password=db.hash_password(req.password),
        nickname=req.nickname or req.username,
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    token = db.create_access_token(user.id, user.username)
    return TokenResponse(access_token=token, user_id=user.id, username=user.username)


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, session: Session = Depends(db.get_db)):
    user = session.query(db.User).filter(db.User.username == req.username).first()
    if not user or not db.verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = db.create_access_token(user.id, user.username)
    return TokenResponse(access_token=token, user_id=user.id, username=user.username)


# ============================================================
# 当前用户依赖 & 用户信息
# ============================================================

def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    session: Session = Depends(db.get_db),
) -> db.User:
    """FastAPI 依赖：从 Bearer token 解析当前用户。缺失或无效则 401。"""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = db.decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token 无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = session.get(db.User, int(payload["sub"]))
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    return user


@router.get("/me", response_model=UserInfo)
def me(current: db.User = Depends(get_current_user)):
    return UserInfo(
        id=current.id,
        username=current.username,
        email=current.email,
        nickname=current.nickname,
    )
