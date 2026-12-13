from alembic import op
import sqlalchemy as sa
revision="e0001"
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
    op.create_table("categories",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("name",sa.String(100),nullable=False),sa.Column("user_id",sa.Integer(),nullable=True))
    op.create_index("ix_categories_user_id","categories",["user_id"])
    op.create_table("accounts",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("user_id",sa.Integer(),nullable=False),sa.Column("balance",sa.Numeric(12,2),server_default="0.00",nullable=False),sa.CheckConstraint("balance >= 0",name="ck_accounts_balance_nonnegative"),sa.UniqueConstraint("user_id",name="uq_accounts_user_id"))
    op.create_index("ix_accounts_user_id","accounts",["user_id"])
    op.create_table("records",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("user_id",sa.Integer(),nullable=False),sa.Column("category_id",sa.Integer(),sa.ForeignKey("categories.id",ondelete="CASCADE"),nullable=False),sa.Column("amount",sa.Numeric(12,2),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),sa.CheckConstraint("amount > 0",name="ck_records_amount_positive"))
    op.create_index("ix_records_user_id","records",["user_id"])
    op.create_index("ix_records_category_id","records",["category_id"])
def downgrade():
    op.drop_index("ix_records_category_id",table_name="records"); op.drop_index("ix_records_user_id",table_name="records"); op.drop_table("records")
    op.drop_index("ix_accounts_user_id",table_name="accounts"); op.drop_table("accounts")
    op.drop_index("ix_categories_user_id",table_name="categories"); op.drop_table("categories")
