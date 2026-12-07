from app.models.order import Order, OrderLine
from app.services.payment_service import PaymentStatus


class OrderRepository:
    def __init__(self, db):
        self.db = db

    def create(self, lines, total):
        order = Order(total=total, payment_status=PaymentStatus.PENDING)
        order.lines = [OrderLine(product_id=p, qty=q) for p, q in lines]
        self.db.add(order)
        self.db.commit()
        return order
