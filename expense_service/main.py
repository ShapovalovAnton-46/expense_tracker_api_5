from datetime import datetime,timezone
from decimal import Decimal
from typing import Any
from fastapi import FastAPI, Depends, HTTPException, Header, Body
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .database import Base,engine,SessionLocal
from .models import Category,Account,Record
from .schemas import CategoryIn,DepositIn,RecordIn
from .auth import current_user,require_roles

app=FastAPI(title="Expense Service",version="1.0.0",description="Categories, accounts and expense records. Authentication is delegated to User Service over gRPC.")
@app.on_event("startup")
def startup(): Base.metadata.create_all(engine)
@app.get("/healthz/live")
def live(): return {"status":"alive","timestamp":datetime.now(timezone.utc).isoformat()}
@app.get("/healthz/ready")
def ready():
    try:
        with SessionLocal() as db: db.execute(select(1))
        return {"status":"ready"}
    except Exception: raise HTTPException(503,"Database unavailable")

@app.get("/category")
def categories(identity=Depends(current_user)):
    with SessionLocal() as db:
        stmt=select(Category)
        if "user" in identity["roles"]: stmt=stmt.where((Category.user_id.is_(None))|(Category.user_id==identity["user_id"]))
        return [{"id":c.id,"name":c.name,"user_id":c.user_id} for c in db.scalars(stmt.order_by(Category.id)).all()]
@app.post("/category",status_code=201)
def create_category(payload:CategoryIn,identity=Depends(require_roles("user","admin"))):
    with SessionLocal() as db:
        c=Category(name=payload.name.strip(),user_id=identity["user_id"]); db.add(c); db.commit(); db.refresh(c)
        return {"id":c.id,"name":c.name,"user_id":c.user_id}
@app.post("/category/global",status_code=201)
def create_global_category(payload:CategoryIn,identity=Depends(require_roles("admin"))):
    with SessionLocal() as db:
        c=Category(name=payload.name.strip(),user_id=None); db.add(c); db.commit(); db.refresh(c)
        return {"id":c.id,"name":c.name,"user_id":None}
@app.get("/user/{user_id}/account")
def get_account(user_id:int,identity=Depends(current_user)):
    if identity["user_id"]!=user_id and not set(identity["roles"]).intersection({"admin","auditor"}): raise HTTPException(404,"Not found")
    with SessionLocal() as db:
        a=db.scalar(select(Account).where(Account.user_id==user_id))
        if a is None:
            # Idempotent local provisioning: Expense DB owns account lifecycle.
            a=Account(user_id=user_id,balance=Decimal("0.00"))
            db.add(a); db.commit(); db.refresh(a)
        return {"id":a.id,"user_id":a.user_id,"balance":str(a.balance)}
@app.post("/account/{account_id}/deposit")
def deposit(account_id:int,payload:DepositIn,identity=Depends(require_roles("user","admin"))):
    with SessionLocal() as db:
        a=db.scalar(select(Account).where(Account.id==account_id).with_for_update())
        if a is None: raise HTTPException(404,"Account not found")
        if a.user_id!=identity["user_id"] and "admin" not in identity["roles"]: raise HTTPException(404,"Not found")
        a.balance+=payload.amount; db.commit(); db.refresh(a)
        return {"account_id":a.id,"user_id":a.user_id,"deposited_amount":str(payload.amount),"balance":str(a.balance)}

def create_record_logic(payload:dict, identity:dict):
    data=RecordIn.model_validate(payload)
    if "user" in identity["roles"] and data.user_id!=identity["user_id"]: raise HTTPException(404,"Not found")
    with SessionLocal() as db:
        category=db.get(Category,data.category_id)
        if category is None: raise HTTPException(404,"Category not found")
        if "user" in identity["roles"] and category.user_id not in (None,identity["user_id"]): raise HTTPException(404,"Category not found")
        account=db.scalar(select(Account).where(Account.user_id==data.user_id).with_for_update())
        if account is None: raise HTTPException(404,"Account not found")
        if account.balance<data.amount: raise HTTPException(400,detail={"error":"insufficient_funds","message":"Insufficient account balance","balance":str(account.balance),"required":str(data.amount)})
        account.balance-=data.amount
        record=Record(user_id=data.user_id,category_id=data.category_id,amount=data.amount)
        db.add(record); db.commit(); db.refresh(record)
        return {"record_id":record.id,"id":record.id,"user_id":record.user_id,"category_id":record.category_id,"account_id":account.id,"amount":str(record.amount),"created_at":record.created_at.isoformat(),"remaining_balance":str(account.balance),"status":"created"}

@app.post("/record",status_code=201)
def create_record(payload:RecordIn,identity=Depends(require_roles("user","admin"))):
    return create_record_logic(payload.model_dump(),identity)

@app.get("/record")
def list_records(user_id:int|None=None,category_id:int|None=None,identity=Depends(current_user)):
    if user_id is None and category_id is None: raise HTTPException(400,detail={"error":"invalid_request","message":"At least one query parameter is required"})
    if "user" in identity["roles"]:
        if user_id is not None and user_id!=identity["user_id"]: raise HTTPException(404,"Not found")
        user_id=identity["user_id"]
    with SessionLocal() as db:
        stmt=select(Record,Account).join(Account,Account.user_id==Record.user_id)
        if user_id is not None: stmt=stmt.where(Record.user_id==user_id)
        if category_id is not None: stmt=stmt.where(Record.category_id==category_id)
        return [{"id":r.id,"user_id":r.user_id,"category_id":r.category_id,"account_id":a.id,"amount":str(r.amount),"created_at":r.created_at.isoformat(),"remaining_balance":str(a.balance)} for r,a in db.execute(stmt.order_by(Record.id)).all()]

@app.get("/record/{record_id}")
def get_record(record_id:int,identity=Depends(current_user)):
    with SessionLocal() as db:
        r=db.get(Record,record_id)
        if r is None: raise HTTPException(404,"Record not found")
        if r.user_id!=identity["user_id"] and not set(identity["roles"]).intersection({"admin","auditor"}): raise HTTPException(404,"Not found")
        a=db.scalar(select(Account).where(Account.user_id==r.user_id))
        return {"id":r.id,"user_id":r.user_id,"category_id":r.category_id,"account_id":a.id,"amount":str(r.amount),"created_at":r.created_at.isoformat(),"remaining_balance":str(a.balance)}
@app.delete("/record/{record_id}",status_code=204)
def delete_record(record_id:int,identity=Depends(require_roles("user","admin"))):
    with SessionLocal() as db:
        r=db.get(Record,record_id)
        if r is None: raise HTTPException(404,"Record not found")
        if r.user_id!=identity["user_id"] and "admin" not in identity["roles"]: raise HTTPException(404,"Not found")
        db.delete(r); db.commit()
        return JSONResponse(status_code=204,content=None)

# JSON-RPC 2.0: supports single requests and batches. Notifications (no id) return no response.
def rpc_error(code:int,message:str,request_id:Any):
    return {"jsonrpc":"2.0","error":{"code":code,"message":message},"id":request_id}
def handle_rpc(item:Any,identity:dict):
    if not isinstance(item,dict): return rpc_error(-32600,"Invalid Request",None)
    request_id=item.get("id")
    if item.get("jsonrpc")!="2.0" or not isinstance(item.get("method"),str):
        return rpc_error(-32600,"Invalid Request",request_id)
    if "id" not in item: return None
    method=item["method"]
    params=item.get("params",{})
    if not isinstance(params,dict): return rpc_error(-32602,"Invalid params",request_id)
    try:
        if method=="create_record":
            if not set(identity["roles"]).intersection({"user","admin"}):
                return rpc_error(-32003,"Forbidden",request_id)
            result=create_record_logic(params,identity)
            return {"jsonrpc":"2.0","result":{"record_id":result["record_id"],"status":"created"},"id":request_id}
        if method=="list_records":
            user_id=params.get("user_id")
            category_id=params.get("category_id")
            if user_id is None and category_id is None: return rpc_error(-32602,"user_id or category_id is required",request_id)
            if "user" in identity["roles"]: user_id=identity["user_id"]
            with SessionLocal() as db:
                stmt=select(Record)
                if user_id is not None: stmt=stmt.where(Record.user_id==int(user_id))
                if category_id is not None: stmt=stmt.where(Record.category_id==int(category_id))
                result=[{"record_id":r.id,"user_id":r.user_id,"category_id":r.category_id,"amount":str(r.amount)} for r in db.scalars(stmt.order_by(Record.id)).all()]
            return {"jsonrpc":"2.0","result":result,"id":request_id}
        return rpc_error(-32601,"Method not found",request_id)
    except HTTPException as exc:
        detail=exc.detail
        message=detail.get("message",str(detail)) if isinstance(detail,dict) else str(detail)
        code=-32000 if exc.status_code>=400 else 0
        return rpc_error(code,message,request_id)
    except Exception:
        return rpc_error(-32602,"Invalid params",request_id)

@app.post("/rpc")
async def json_rpc(payload: Any = Body(...), identity=Depends(current_user)):
    if isinstance(payload,list):
        if not payload: return JSONResponse(status_code=400,content=rpc_error(-32600,"Invalid Request",None))
        responses=[r for r in (handle_rpc(item,identity) for item in payload) if r is not None]
        if not responses: return JSONResponse(status_code=204,content=None)
        return JSONResponse(content=responses)
    response=handle_rpc(payload,identity)
    if response is None: return JSONResponse(status_code=204,content=None)
    return JSONResponse(content=response)
