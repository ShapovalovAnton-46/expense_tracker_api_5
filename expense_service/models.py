from datetime import datetime
from decimal import Decimal
from sqlalchemy import Integer,String,Numeric,DateTime,ForeignKey,CheckConstraint,UniqueConstraint,func
from sqlalchemy.orm import Mapped,mapped_column
from .database import Base
class Category(Base):
    __tablename__="categories"
    id:Mapped[int]=mapped_column(Integer,primary_key=True)
    name:Mapped[str]=mapped_column(String(100),nullable=False)
    user_id:Mapped[int|None]=mapped_column(Integer,nullable=True,index=True)
class Account(Base):
    __tablename__="accounts"
    __table_args__=(CheckConstraint("balance >= 0",name="ck_accounts_balance_nonnegative"),UniqueConstraint("user_id",name="uq_accounts_user_id"))
    id:Mapped[int]=mapped_column(Integer,primary_key=True)
    user_id:Mapped[int]=mapped_column(Integer,nullable=False,index=True)
    balance:Mapped[Decimal]=mapped_column(Numeric(12,2),nullable=False,default=Decimal("0.00"),server_default="0.00")
class Record(Base):
    __tablename__="records"
    __table_args__=(CheckConstraint("amount > 0",name="ck_records_amount_positive"),)
    id:Mapped[int]=mapped_column(Integer,primary_key=True)
    user_id:Mapped[int]=mapped_column(Integer,nullable=False,index=True)
    category_id:Mapped[int]=mapped_column(ForeignKey("categories.id",ondelete="CASCADE"),nullable=False,index=True)
    amount:Mapped[Decimal]=mapped_column(Numeric(12,2),nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())
