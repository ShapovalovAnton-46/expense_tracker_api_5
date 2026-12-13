import os
import grpc
from sqlalchemy import select
from .database import SessionLocal
from .models import User
from common.security import decode_access_token
from generated import auth_pb2, auth_pb2_grpc

def validate(token: str):
    try:
        claims = decode_access_token(token)
        uid = int(claims["sub"])
        roles = claims.get("roles", [])
        with SessionLocal() as db:
            user = db.get(User, uid)
            if user is None or roles != [user.role]:
                return None
            return user
    except Exception:
        return None

class RBACServerInterceptor(grpc.ServerInterceptor):
    def __init__(self, method_roles_map):
        self.method_roles_map = method_roles_map

    def intercept_service(self, continuation, handler_call_details):
        handler = continuation(handler_call_details)
        if handler is None:
            return None
        required = self.method_roles_map.get(handler_call_details.method, [])
        if not required:
            return handler
        def authorize(context):
            metadata = dict(handler_call_details.invocation_metadata or ())
            raw = metadata.get("authorization", "")
            token = raw[7:] if raw.lower().startswith("bearer ") else raw
            user = validate(token)
            if user is None:
                context.abort(grpc.StatusCode.UNAUTHENTICATED, "Invalid or expired access token")
            if user.role not in required:
                context.abort(grpc.StatusCode.PERMISSION_DENIED, "Role is not allowed")
        if handler.unary_unary:
            def unary_unary(request, context):
                authorize(context)
                return handler.unary_unary(request, context)
            return grpc.unary_unary_rpc_method_handler(unary_unary, request_deserializer=handler.request_deserializer, response_serializer=handler.response_serializer)
        return handler

class AuthServicer(auth_pb2_grpc.AuthServiceServicer):
    def ValidateToken(self, request, context):
        user = validate(request.token)
        if user is None:
            return auth_pb2.ValidateTokenResponse(is_valid=False)
        return auth_pb2.ValidateTokenResponse(is_valid=True, user_id=str(user.id), roles=[user.role])

def serve_grpc():
    server = grpc.server(
        __import__("concurrent.futures").futures.ThreadPoolExecutor(max_workers=10),
        interceptors=[RBACServerInterceptor({"/auth.AuthService/ValidateToken": ["user", "auditor", "admin"]})]
    )
    auth_pb2_grpc.add_AuthServiceServicer_to_server(AuthServicer(), server)
    port = int(os.getenv("GRPC_PORT", "50051"))
    server.add_insecure_port(f"[::]:{port}")
    server.start()
    return server
