import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, pool

# === Импорты ===
from config import settings
from db.base import Base
from models.chat import Chat  # noqa
from models.feed_action import FeedAction  # noqa
from models.match import Match  # noqa
from models.message import Message  # noqa
from models.payment import Payment  # noqa
from models.user import User  # noqa
from models.user_dataset import UserDataset  # noqa
from models.user_profile import UserProfile  # noqa
from models.user_report import UserReport  # noqa

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# === Добавляем корень проекта в sys.path (для плоской структуры) ===
sys.path.insert(0, str(Path(__file__).parent.parent))

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = Base.metadata


# other values from the config, defined by the needs of .env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = settings.DATABASE_URL
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    ВАЖНО: Создаём СИХНХРОННЫЙ движок для миграций,
    так как Alembic не работает с async engine напрямую.
    """

    # Берём URL из настроек и меняем драйвер на синхронный для миграций
    # postgresql+asyncpg -> postgresql+psycopg2
    sync_url = settings.DATABASE_URL.replace("+asyncpg", "+psycopg2")

    connectable = create_engine(
        sync_url,
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
