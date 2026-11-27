"""
数据库层 —— MySQL（默认）/ SQLite（可切）
密码通过 .env 文件或环境变量注入，严禁硬编码
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

# 加载 .env（项目根目录）
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

# 兼容：passlib 可能没装，bcrypt 已经有了
try:
    from passlib.context import CryptContext  # noqa: F401
except ImportError:
    # 用 bcrypt 直接封装
    import bcrypt as _bcrypt

    class CryptContext:
        def __init__(self, schemes: list[str] | str, deprecated: str = "auto"):
            pass

        def hash(self, password: str) -> str:
            return _bcrypt.hashpw(password.encode(), _bcrypt.gensalt()).decode()

        def verify(self, password: str, hashed: str) -> bool:
            try:
                return _bcrypt.checkpw(password.encode(), hashed.encode())
            except Exception:
                return False


# ============================================================
# 数据库配置 —— 密码从 .env / 环境变量读，启动时校验
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent          # 项目根

DB_PROVIDER = os.environ.get("DB_PROVIDER", "mysql").lower()

if DB_PROVIDER == "mysql":
    # 必须显式提供密码，禁止硬编码默认值
    MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASS = os.environ.get("MYSQL_PASS")
    MYSQL_DB   = os.environ.get("MYSQL_DB",   "socratic_probe")
    if not MYSQL_PASS:
        raise RuntimeError("❌ 未设置 MYSQL_PASS！请在 .env 文件或环境变量中配置数据库密码")
    DATABASE_URL = (
        f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASS}"
        f"@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}"
        f"?charset=utf8mb4"
    )
else:
    DATA_DIR = BASE_DIR / "database"
    DATA_DIR.mkdir(exist_ok=True)
    DB_PATH = DATA_DIR / "app.db"
    DATABASE_URL = f"sqlite:///{DB_PATH}"

# JWT 密钥 —— 从 .env 读，生产环境务必换掉
SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-in-prod-please")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ============================================================
# ORM
# ============================================================

class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(120), unique=True, index=True, nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    nickname: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class ProbeSession(Base):
    """追问会话 —— 每次 start 生成一条"""
    __tablename__ = "probe_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[str] = mapped_column(String(2000), nullable=False)
    answer: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    nodes_json: Mapped[str | None] = mapped_column(String(1000), nullable=True)  # JSON 数组存节点
    status: Mapped[str] = mapped_column(String(20), default="active")  # active / ended
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ProbeRound(Base):
    """追问中的每一轮对话"""
    __tablename__ = "probe_rounds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)  # 对应 probe_sessions.id
    round_index: Mapped[int] = mapped_column(Integer, nullable=False)
    user_response: Mapped[str] = mapped_column(String(2000), nullable=False)
    ai_probe: Mapped[str] = mapped_column(String(2000), nullable=False)
    quality: Mapped[str | None] = mapped_column(String(5), nullable=True)  # A/B/C/D
    probe_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


engine = __import__("sqlalchemy").create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DB_PROVIDER == "sqlite" else {},
    pool_pre_ping=True,  # MySQL 连接断开自动重连
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    """启动时建表（幂等）"""
    Base.metadata.create_all(bind=engine)


# ============================================================
# 密码 & JWT
# ============================================================

def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return pwd_context.verify(password, hashed)


def create_access_token(user_id: int, username: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {"sub": str(user_id), "username": username, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None


# ============================================================
# DB 依赖
# ============================================================

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
