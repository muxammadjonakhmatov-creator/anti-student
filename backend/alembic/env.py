from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import settings
from app.core.database import Base, get_sqlalchemy_url
from app.modules.analysis.models import AIUsage, AssignmentAnalysis, ClarificationItem  # noqa: F401
from app.modules.assignments.models import Assignment  # noqa: F401
from app.modules.auth.models import (
    AuthActionToken,
    AuthRateLimit,
    FileCleanupTask,
    User,
    UserSession,
)  # noqa: F401
from app.modules.documents.models import GeneratedDocument  # noqa: F401
from app.modules.drafts.models import AssignmentDraft  # noqa: F401
from app.modules.files.models import AssignmentFile  # noqa: F401
from app.modules.reminders.models import AssignmentReminder  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

db_url = get_sqlalchemy_url(settings.database_url)
config.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=db_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(db_url, poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
