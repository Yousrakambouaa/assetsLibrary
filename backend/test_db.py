
from sqlalchemy import text
from app.database import engine

try:
    with engine.connect() as connection:
        result = connection.execute(
            text("SELECT current_database()")
        )

        print("Database connection successful!")
        print(f"Connected to: {result.scalar()}")

except Exception as error:
    print(f"Connection failed: {error}")
    raise SystemExit(1)
