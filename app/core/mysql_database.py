from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import OperationalError
from app.core.config import settings

# Get the encoded URL
db_url = settings.MYSQL_AUTH_DB_URL

# Raise early if not built
if not db_url:
    raise ValueError("MYSQL_AUTH_DB_URL could not be constructed from environment variables")

# Create engine
try:
    mysql_engine = create_engine(db_url, pool_pre_ping=True)
    MySQLSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=mysql_engine)
except Exception as e:
    raise RuntimeError(f"Failed to create SQLAlchemy engine: {e}") from e

# Optional: Test connection on startup
try:
    with mysql_engine.connect() as conn:
        print("✅ Successfully connected to MySQL database")
except OperationalError as e:
    raise RuntimeError("❌ Failed to connect to MySQL database") from e


def get_mysql_db():
    db = MySQLSessionLocal()
    try:
        yield db
    finally:
        db.close()