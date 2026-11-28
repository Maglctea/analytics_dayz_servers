"""Allow server cards whose network endpoints are unknown."""

from alembic import op

revision = '009'
down_revision = '008'


def upgrade() -> None:
    for table in ('pvp_servers', 'pve_servers'):
        for column in ('address', 'port', 'query_port'):
            op.alter_column(table, column, nullable=True)


def downgrade() -> None:
    for table in ('pvp_servers', 'pve_servers'):
        for column in ('address', 'port', 'query_port'):
            op.alter_column(table, column, nullable=False)
