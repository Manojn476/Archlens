from app.repositories.product_repository import ProductRepository


class ProductService:
    def __init__(self, db):
        self.repo = ProductRepository(db)

    def list_available(self):
        return [p for p in self.repo.all() if p.stock > 0]

    def get(self, product_id):
        return self.repo.get(product_id)

    def reserve(self, product_id, qty):
        product = self.repo.get(product_id)
        if product is None or product.stock < qty:
            raise ValueError("Not enough stock")
        product.stock -= qty
        return product
