from app.repositories.user_repository import UserRepository
from app.utils.security import create_token, verify_password


class AuthService:
    def __init__(self, db):
        self.users = UserRepository(db)

    def login(self, email, password):
        user = self.users.by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            return None
        return create_token(user.id)
