from app.models.user import User


class UserRepository:
    def __init__(self, db):
        self.db = db

    def by_email(self, email):
        return self.db.query(User).filter(User.email == email).first()
