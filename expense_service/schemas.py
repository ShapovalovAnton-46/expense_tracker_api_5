from decimal import Decimal
from pydantic import BaseModel,Field,ConfigDict
class CategoryIn(BaseModel):
    name:str=Field(min_length=1,max_length=100)
class DepositIn(BaseModel):
    amount:Decimal=Field(gt=0,max_digits=12,decimal_places=2)
class RecordIn(BaseModel):
    user_id:int=Field(gt=0)
    category_id:int=Field(gt=0)
    amount:Decimal=Field(gt=0,max_digits=12,decimal_places=2)
