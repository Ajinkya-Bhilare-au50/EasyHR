"""payslips

Revision ID: 8c41e2a7d5f0
Revises: 503b64e9f3cd
Create Date: 2026-12-01 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '8c41e2a7d5f0'
down_revision: Union[str, Sequence[str], None] = '503b64e9f3cd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('payslips',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('company_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('year', sa.Integer(), nullable=False),
    sa.Column('month', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('employee', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('annual_ctc', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('days_in_month', sa.Integer(), nullable=False),
    sa.Column('payable_days', sa.Numeric(precision=5, scale=1), nullable=False),
    sa.Column('lop_days', sa.Numeric(precision=5, scale=1), nullable=False),
    sa.Column('day_counts', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('base_earnings', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('full_month_gross', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('adjustments', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('tds', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('earnings', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('deductions', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('gross', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('total_deductions', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('net', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('finalized_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finalized_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['finalized_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'year', 'month')
    )
    op.create_index(op.f('ix_payslips_company_id'), 'payslips', ['company_id'], unique=False)
    op.create_index(op.f('ix_payslips_user_id'), 'payslips', ['user_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_payslips_user_id'), table_name='payslips')
    op.drop_index(op.f('ix_payslips_company_id'), table_name='payslips')
    op.drop_table('payslips')
