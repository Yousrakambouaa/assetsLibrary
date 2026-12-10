"""Read-only connectivity probe using the application's existing engine."""

from sqlalchemy import text

from app.database import engine


def check_database_connection() -> bool:
    with engine.connect() as connection:
        return connection.execute(text("SELECT 1")).scalar_one() == 1
