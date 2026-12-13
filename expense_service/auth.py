from fastapi import Header,HTTPException
from .grpc_client import validate_user
def current_user(authorization: str|None=Header(default=None)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401,detail={"error":"unauthorized","message":"Bearer token required"})
    token=authorization[7:].strip()
    identity=validate_user(token)
    if identity is None: raise HTTPException(401,detail={"error":"unauthorized","message":"Invalid token or gRPC auth service unavailable"})
    return identity
def require_roles(*roles):
    def dependency(identity=__import__("fastapi").Depends(current_user)):
        if not set(identity["roles"]).intersection(roles):
            raise HTTPException(403,detail={"error":"forbidden","message":"Insufficient role"})
        return identity
    return dependency
