from fastapi import FastAPI, HTTPException, Header
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .database import Base, engine, SessionLocal
from .models import User
from .schemas import RegisterIn, LoginIn, UserOut, TokenOut
from common.security import hash_password, verify_password, create_access_token, JWT_EXPIRE_MINUTES, decode_access_token
from jwt import InvalidTokenError
from .auth_grpc import serve_grpc, validate

app = FastAPI(title="User Service", version="1.0.0", description="User credentials, JWT issuing and token validation.")
_grpc_server = None
@app.on_event("startup")
def startup():
    global _grpc_server
    Base.metadata.create_all(engine)
    _grpc_server = serve_grpc()
@app.on_event("shutdown")
def shutdown():
    if _grpc_server:
        _grpc_server.stop(grace=2)

@app.post("/register", response_model=UserOut, status_code=201)
def register(payload: RegisterIn):
    with SessionLocal() as db:
        user = User(name=payload.name.strip(), username=payload.username.lower(), password_hash=hash_password(payload.password), role="user")
        db.add(user)
        try:
            db.commit(); db.refresh(user)
            return user
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, detail={"error":"username_exists","message":"This username is already registered"})

@app.post("/login", response_model=TokenOut)
def login(payload: LoginIn):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == payload.username.lower()))
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(401, detail={"error":"invalid_credentials","message":"Invalid username or password"})
        return TokenOut(access_token=create_access_token(user.id, user.role), expires_in=JWT_EXPIRE_MINUTES*60)

@app.get("/users", response_model=list[UserOut])
def users(authorization: str | None = Header(default=None)):
    token = authorization.removeprefix("Bearer ").strip() if authorization else ""
    current = validate(token)
    if current is None: raise HTTPException(401, "Unauthorized")
    if current.role not in ("admin","auditor"): raise HTTPException(403, "Forbidden")
    with SessionLocal() as db: return db.scalars(select(User).order_by(User.id)).all()

@app.get("/user/{user_id}", response_model=UserOut)
def get_user(user_id: int, authorization: str | None = Header(default=None)):
    token = authorization.removeprefix("Bearer ").strip() if authorization else ""
    current = validate(token)
    if current is None: raise HTTPException(401, "Unauthorized")
    if current.id != user_id and current.role not in ("admin","auditor"): raise HTTPException(404, "Not found")
    with SessionLocal() as db:
        user=db.get(User,user_id)
        if user is None: raise HTTPException(404,"User not found")
        return user

@app.get("/healthz/live")
def live(): return {"status":"alive"}
@app.get("/healthz/ready")
def ready():
    try:
        with SessionLocal() as db: db.execute(select(1))
        return {"status":"ready"}
    except Exception: raise HTTPException(503,"Database unavailable")
