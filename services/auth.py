from typing import Any, Dict, Optional, Tuple

import bcrypt


class PasswordService:
    """Сервис для работы с паролями"""

    @staticmethod
    def hash_password(password: str) -> str:
        """Хеширует пароль с солью"""
        salt = bcrypt.gensalt()
        hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
        return hashed.decode("utf-8")

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Проверяет соответствие пароля хешу"""
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))

    @staticmethod
    def validate_password_strength(
        password: str,
    ) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """
        Проверяет сложность пароля

        Returns:
            (is_valid, error_message, requirements)
            - is_valid: True если пароль надёжный
            - error_message: сообщение об ошибке (если is_valid=False)
            - requirements: словарь с требованиями (если is_valid=False)
        """
        missing = []

        if len(password) < 8:
            missing.append("минимум 8 символов")

        if not any(c.isupper() for c in password):
            missing.append("заглавную букву")

        if not any(c.islower() for c in password):
            missing.append("строчную букву")

        if not any(c.isdigit() for c in password):
            missing.append("цифру")

        if missing:
            requirements = {
                "min_length": 8,
                "require_uppercase": True,
                "require_lowercase": True,
                "require_digit": True,
                "missing": missing,
            }
            return False, f"Пароль должен содержать: {', '.join(missing)}", requirements

        return True, None, None


# Создаем экземпляр для удобного импорта
password_service = PasswordService()
