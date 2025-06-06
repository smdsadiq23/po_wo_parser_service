# app/core/config.py
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    DATABASE_URL: str
    MYSQL_AUTH_DB_URL: str
    AES_SECRET_KEY: str
    AES_INIT_VECTOR: str
    JWT_SECRET: str
    APP_NAME: str = "PO/WO Parser Service"
    DEBUG: bool = True

    class Config:
        env_file = ".env"
        extra = "forbid"

settings = Settings()
