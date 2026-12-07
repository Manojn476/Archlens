from app.repositories.order_repository import OrderRepository
from app.services.payment_service import PaymentService
from app.services.product_service import ProductService


class OrderService:
    def __init__(self, db):
        self.orders = OrderRepository(db)
        self.products = ProductService(db)
        self.payments = PaymentService()

    def place(self, lines):
        total = 0
        for product_id, qty in lines:
            product = self.products.reserve(product_id, qty)
            total += product.price * qty
        order = self.orders.create(lines, total)
        self.payments.charge(order)
        return order
