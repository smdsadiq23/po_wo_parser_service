# app/core/config.py
from pydantic_settings import BaseSettings
import urllib.parse

class Settings(BaseSettings):
    ALLOWED_ORIGINS: list = ["http://localhost:3000"]
    DATABASE_URL: str
    MYSQL_USER: str
    MYSQL_PASSWORD: str
    MYSQL_HOST: str
    MYSQL_PORT: str
    MYSQL_DATABASE: str
    AES_SECRET_KEY: str
    AES_INIT_VECTOR: str
    JWT_SECRET: str
    APP_NAME: str = "PO/WO Parser Service"
    DEBUG: bool = True

    @property
    def MYSQL_AUTH_DB_URL(self) -> str:
        encoded_password = urllib.parse.quote_plus(self.MYSQL_PASSWORD)
        return f"mysql+pymysql://{self.MYSQL_USER}:{encoded_password}@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}"

    class Config:
        env_file = ".env"
        extra = "forbid"

settings = Settings()
