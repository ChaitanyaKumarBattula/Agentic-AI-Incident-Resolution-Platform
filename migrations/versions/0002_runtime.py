"""Add runtime idempotency key and case indexes; retain V2 design schema."""
from alembic import op
revision='0002_runtime'
down_revision='0001_initial'
branch_labels=None
depends_on=None

def upgrade():
    op.execute('ALTER TABLE cases ADD COLUMN source_key text UNIQUE')
    op.execute('CREATE INDEX ix_audit_case_seq ON audit_events(case_id,seq)')
    op.execute('CREATE INDEX ix_grants_case ON grants(case_id)')

def downgrade():
    op.execute('DROP INDEX ix_grants_case')
    op.execute('DROP INDEX ix_audit_case_seq')
    op.execute('ALTER TABLE cases DROP COLUMN source_key')
