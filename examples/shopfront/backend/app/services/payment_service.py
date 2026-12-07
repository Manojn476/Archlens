import enum

from app.utils.retry import retry


class PaymentStatus(str, enum.Enum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"


class PaymentService:
    @retry(times=3)
    def charge(self, order):
        from app.services.order_service import OrderService  # noqa: F401  (type hints only)
        if order.total <= 0:
            order.payment_status = PaymentStatus.FAILED
            return False
        order.payment_status = PaymentStatus.PAID
        return True
