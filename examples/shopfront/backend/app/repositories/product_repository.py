from app.models.product import Product


class ProductRepository:
    def __init__(self, db):
        self.db = db

    def all(self):
        return self.db.query(Product).all()

    def get(self, product_id):
        return self.db.get(Product, product_id)
