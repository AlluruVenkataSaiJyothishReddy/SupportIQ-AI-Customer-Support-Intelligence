from sqlalchemy import create_engine

from alembic import context
from app.core.config import get_settings
from app.models import Base

# Tests pass a URL explicitly; otherwise it comes from the application settings.
url = context.config.attributes.get("url") or get_settings().database_url.get_secret_value()

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported")

engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
