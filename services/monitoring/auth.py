"""DB-backed account authentication. Legacy bearer automation remains in main.identity."""
import hashlib
import os
import secrets
import threading
import time
from datetime import timedelta, timezone
from dataclasses import dataclass
from typing import Literal

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError

from services.monitoring.models import ApiUser, UserSession, AuditLog, utcnow

COOKIE = 'netops_session'
ROLES = {'viewer':0, 'operator':1, 'admin':2}


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return f'scrypt${salt}${digest}'


def verify_password(password, encoded):
    try:
        _, salt, _ = encoded.split('$')
        return secrets.compare_digest(password_hash(password, salt), encoded)
    except (ValueError, TypeError):
        return False


class LoginInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class UserInput(LoginInput):
    username: str = Field(min_length=3, max_length=80, pattern=r'^[a-zA-Z0-9_.-]+$')
    password: str = Field(min_length=12, max_length=256)
    role: Literal['admin', 'operator', 'viewer']


@dataclass
class Principal:
    username: str
    role: str
    csrf_token: str


class Accounts:
    def __init__(self, sessions):
        self.sessions = sessions
        self.lock = threading.Lock()
        self.attempts = {}
        self.dummy_hash = password_hash(secrets.token_urlsafe(32))

    @staticmethod
    def origin(request):
        origin = request.headers.get('origin')
        if origin and origin.rstrip('/') != str(request.base_url).rstrip('/'):
            raise HTTPException(403, 'Nguồn yêu cầu không hợp lệ.')

    def bootstrap(self, session):
        username = os.getenv('NETOPS_ADMIN_USERNAME', '').strip()
        password = os.getenv('NETOPS_ADMIN_PASSWORD', '')
        if session.scalar(select(ApiUser.id).where(ApiUser.role=='admin').limit(1)) is not None:
            return
        if not username or len(password) < 12:
            raise HTTPException(503, 'Chưa khởi tạo tài khoản. Quản trị viên cần cấu hình NETOPS_ADMIN_USERNAME và NETOPS_ADMIN_PASSWORD ở backend.')
        session.add(ApiUser(username=username, password_hash=password_hash(password), role='admin', enabled=True))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # Another API process completed the same bootstrap.

    def authenticate(self, request):
        raw = request.cookies.get(COOKIE, '')
        if not raw or len(raw) > 128:
            raise HTTPException(401, 'Vui lòng đăng nhập.')
        with self.sessions() as session:
            stored = session.get(UserSession, hashlib.sha256(raw.encode()).hexdigest())
            expires = stored.expires_at.replace(tzinfo=timezone.utc) if stored and stored.expires_at.tzinfo is None else stored.expires_at if stored else None
            user = session.get(ApiUser, stored.user_id) if stored else None
            if not stored or expires <= utcnow() or not user or not user.enabled or user.role not in ROLES:
                raise HTTPException(401, 'Phiên đăng nhập đã hết hạn hoặc bị thu hồi.')
            if request.method not in ('GET', 'HEAD', 'OPTIONS'):
                self.origin(request)
                if not secrets.compare_digest(request.headers.get('x-csrf-token', ''), stored.csrf_token):
                    raise HTTPException(403, 'CSRF token không hợp lệ. Tải lại trang rồi thử lại.')
            return Principal(user.username, user.role, stored.csrf_token)

    def install(self, app, get_session, admin):
        @app.post('/api/v2/auth/login')
        def login(data: LoginInput, request: Request):
            self.origin(request)
            ip = request.client.host if request.client else 'unknown'
            with self.lock:
                now = time.monotonic()
                self.attempts = {k:v for k,v in self.attempts.items() if v[1] > now}
                count, end = self.attempts.get(ip, (0, now+60))
                if count >= 10:
                    raise HTTPException(429, 'Thử đăng nhập quá nhiều lần. Vui lòng chờ một phút.')
                self.attempts[ip] = (count+1, end)
            with self.sessions() as session:
                with self.lock:
                    self.bootstrap(session)
                user = session.scalar(select(ApiUser).where(ApiUser.username == data.username))
                valid = verify_password(data.password, user.password_hash if user else self.dummy_hash)
                if not valid or not user or not user.enabled or user.role not in ROLES:
                    raise HTTPException(401, 'Tên đăng nhập hoặc mật khẩu không đúng.')
                raw, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
                old = request.cookies.get(COOKIE, '')
                if old:
                    session.execute(delete(UserSession).where(UserSession.token_hash == hashlib.sha256(old.encode()).hexdigest()))
                session.execute(delete(UserSession).where(UserSession.expires_at <= utcnow()))
                session.add(UserSession(token_hash=hashlib.sha256(raw.encode()).hexdigest(), user_id=user.id,
                                        csrf_token=csrf, expires_at=utcnow()+timedelta(hours=8)))
                session.add(AuditLog(actor=user.username, action='auth.login', object_type='user', object_id=user.id, detail={'role':user.role}))
                session.commit()
                response = JSONResponse({'username':user.username, 'role':user.role, 'csrf_token':csrf}, headers={'Cache-Control':'no-store'})
                response.set_cookie(COOKIE, raw, max_age=28800, httponly=True, samesite='lax',
                                    secure=os.getenv('NETOPS_COOKIE_SECURE', '0') == '1', path='/')
                return response

        @app.post('/api/v2/auth/logout', status_code=204)
        def logout(request: Request):
            self.authenticate(request)
            with self.sessions() as session:
                session.execute(delete(UserSession).where(UserSession.token_hash == hashlib.sha256(request.cookies[COOKIE].encode()).hexdigest()))
                session.commit()
            response = Response(status_code=204)
            response.delete_cookie(COOKIE, path='/')
            return response

        from fastapi import Depends

        @app.get('/api/v2/users')
        def users(actor=Depends(admin), session=Depends(get_session)):
            return [{'id':u.id, 'username':u.username, 'role':u.role, 'enabled':u.enabled}
                    for u in session.scalars(select(ApiUser).order_by(ApiUser.id).limit(500))]

        @app.post('/api/v2/users', status_code=201)
        def create_user(data: UserInput, actor=Depends(admin), session=Depends(get_session)):
            user = ApiUser(username=data.username, password_hash=password_hash(data.password), role=data.role, enabled=True)
            session.add(user)
            try:
                session.flush()
                session.add(AuditLog(actor=actor, action='user.create', object_type='user', object_id=user.id, detail={'username':user.username, 'role':user.role}))
                session.commit()
            except IntegrityError:
                session.rollback()
                raise HTTPException(409, 'Tên đăng nhập đã tồn tại.')
            return {'id':user.id, 'username':user.username, 'role':user.role, 'enabled':user.enabled}
