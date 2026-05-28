from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from jose import jwt

from config import settings


class JWTService:
    """Сервис для работы с JWT токенами"""

    def __init__(self):
        self.secret_key = settings.JWT_SECRET
        self.algorithm = settings.JWT_ALGORITHM
        self.access_token_expire_minutes = getattr(settings, "JWT_EXPIRE_MINUTES", 60 * 24 * 7)

    def create_access_token(
        self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None
    ) -> str:
        """
        Создает JWT токен

        Args:
            data: Данные для токена (минимум: {"sub": user_id})
            expires_delta: Время жизни токена

        Returns:
            JWT токен
        """
        to_encode = data.copy()

        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(
                minutes=self.access_token_expire_minutes
            )

        to_encode.update({"exp": expire})

        return jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)

    def decode_token(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Декодирует и проверяет JWT токен

        Returns:
            Данные токена или None если токен невалидный
        """
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            return payload
        except jwt.JWTError:
            return None

    def get_user_id_from_token(self, token: str) -> Optional[int]:
        """Извлекает user_id из токена"""
        payload = self.decode_token(token)
        if payload and "sub" in payload:
            try:
                return int(payload["sub"])
            except (ValueError, TypeError):
                return None
        return None


# Создаем единственный экземпляр
jwt_service = JWTService()
