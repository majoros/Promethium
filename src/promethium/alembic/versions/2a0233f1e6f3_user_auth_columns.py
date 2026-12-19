"""user auth columns

Revision ID: 2a0233f1e6f3
Revises: ff5ed29b26af
Create Date: 2026-12-19 13:24:03.333698-05:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2a0233f1e6f3'
down_revision: Union[str, Sequence[str], None] = 'ff5ed29b26af'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('password_hash', sa.String(), nullable=True))
    op.add_column('users', sa.Column('auth_provider', sa.String(), nullable=True))
    op.add_column('users', sa.Column('provider_subject', sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'provider_subject')
    op.drop_column('users', 'auth_provider')
    op.drop_column('users', 'password_hash')
