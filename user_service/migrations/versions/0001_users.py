from alembic import op
import sqlalchemy as sa
revision="u0001"
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
    op.create_table("users",
      sa.Column("id",sa.Integer(),primary_key=True),
      sa.Column("name",sa.String(100),nullable=False),
      sa.Column("username",sa.String(50),nullable=False),
      sa.Column("password_hash",sa.String(255),nullable=False),
      sa.Column("role",sa.String(20),server_default="user",nullable=False),
      sa.UniqueConstraint("username"),
      sa.CheckConstraint("role IN ('user','auditor','admin')",name="ck_users_role"))
    op.create_index("ix_users_username","users",["username"],unique=True)
def downgrade():
    op.drop_index("ix_users_username",table_name="users")
    op.drop_table("users")
