"""Optional allocated-traffic credit with transactional refunds (MySQL deployment)."""
from pathlib import Path
from alembic import op
import sqlalchemy as sa

revision = 'a110ca710021'
down_revision = '48a6bcb8bba1'
branch_labels = None
depends_on = None

def upgrade():
    if op.get_bind().dialect.name != 'mysql':
        raise RuntimeError('This allocation-credit migration currently requires MySQL; do not enable it on another backend.')
    op.add_column('admins', sa.Column('allocation_billing', sa.Boolean(), nullable=False, server_default=sa.text('0')))
    op.add_column('admins', sa.Column('allocation_initialized', sa.Boolean(), nullable=False, server_default=sa.text('0')))
    op.add_column('admins', sa.Column('allocation_used_traffic', sa.BigInteger(), nullable=False, server_default=sa.text('0')))
    sql = Path(__file__).with_suffix('.sql').read_text()
    parts = sql.split('\nCREATE TRIGGER ')
    op.execute(sa.text(parts[0]))
    for part in parts[1:]:
        op.execute(sa.text('CREATE TRIGGER ' + part))

def downgrade():
    raise RuntimeError('Allocation credit contains financial history. Use the documented rollback procedure; do not discard this data automatically.')
