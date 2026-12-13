import os, grpc
from generated import auth_pb2, auth_pb2_grpc
_channel=None
def validate_user(token: str):
    global _channel
    target=os.getenv("USER_GRPC_TARGET","localhost:50051")
    if _channel is None: _channel=grpc.insecure_channel(target)
    stub=auth_pb2_grpc.AuthServiceStub(_channel)
    try:
        response=stub.ValidateToken(auth_pb2.ValidateTokenRequest(token=token),
             metadata=(("authorization", "Bearer "+token),), timeout=5)
        if not response.is_valid: return None
        return {"user_id":int(response.user_id),"roles":list(response.roles)}
    except grpc.RpcError:
        return None
