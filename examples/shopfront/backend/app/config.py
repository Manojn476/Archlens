import os
from pydantic import BaseModel


class Settings(BaseModel):
    app_name: str = "Shopfront API"
    database_url: str = os.getenv("DATABASE_URL", "postgresql://shop:shop@db/shop")
    jwt_secret: str = os.getenv("JWT_SECRET", "change-me")
    cors_origins: list[str] = ["http://localhost:5173"]


settings = Settings()
