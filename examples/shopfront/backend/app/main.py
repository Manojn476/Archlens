from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import Base, engine
from app.routers import auth, orders, products

app = FastAPI(title=settings.app_name)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins)
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(auth.router)


@app.on_event("startup")
def create_tables():
    Base.metadata.create_all(bind=engine)
