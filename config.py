import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    PROJECT_NAME: str = "GallGall Price API"
    JWT_SECRET: str = os.getenv("JWT_SECRET", "gallgall-super-secret-2026")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    DATABASE_URL: str = os.getenv("DATABASE_URL",
                                  "postgresql://user:password@db:5432/gallgall")
    REDIS_HOST: str = os.getenv("REDIS_HOST", "cache")
    REDIS_PORT: int = 6379

    # Hardcoded reference date as per requirements
    REFERENCE_DATE: str = "2026-04-29"


settings = Settings()