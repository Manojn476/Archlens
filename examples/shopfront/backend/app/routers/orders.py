from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.order_service import OrderService

router = APIRouter(prefix="/orders", tags=["orders"])


class OrderLine(BaseModel):
    product_id: int
    qty: int


class OrderIn(BaseModel):
    items: list[OrderLine]


@router.post("", status_code=201)
def place_order(body: OrderIn, db: Session = Depends(get_db)):
    return OrderService(db).place([(l.product_id, l.qty) for l in body.items])
