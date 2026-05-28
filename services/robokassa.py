import decimal
import hashlib
import urllib.parse
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from config import settings
from core.logger import logger


def calculate_signature(*args, algorithm: str = "md5") -> str:
    """Создать подпись (MD5 или SHA256)"""
    data = ":".join(str(arg) for arg in args).encode()
    if algorithm.lower() == "sha256":
        return hashlib.sha256(data).hexdigest()
    return hashlib.md5(data).hexdigest()


def parse_response(query_string: str) -> Dict[str, Any]:
    """Разобрать параметры из строки запроса"""
    params = {}
    parsed = urlparse(query_string)
    query = parsed.query if parsed.query else query_string
    for key, value in parse_qs(query).items():
        params[key] = value[0] if len(value) == 1 else value
    return params


def get_plan_display_name(plan: str) -> str:
    """Человекочитаемое название плана"""
    plan_names = {
        "monthly": "1 месяц",
        "bimonthly": "2 месяца",
        "quarterly": "3 месяца",
    }
    return plan_names.get(plan, plan)


def check_signature_result(
    order_number: int,
    received_sum: decimal.Decimal,
    received_signature: str,
    password: str,
    algorithm: str = "md5",
) -> bool:
    """Проверить подпись от Robokassa"""
    signature = calculate_signature(received_sum, order_number, password, algorithm=algorithm)
    return signature.lower() == received_signature.lower()


class RobokassaService:
    """Сервис для работы с Robokassa"""

    def __init__(self):
        self.merchant_login = settings.ROBOKASSA_MERCHANT_LOGIN
        self.is_test = settings.ROBOKASSA_TEST_MODE
        if self.is_test and hasattr(settings, "ROBOKASSA_TEST_PASSWORD1"):
            self.password1 = settings.ROBOKASSA_TEST_PASSWORD1
            self.password2 = settings.ROBOKASSA_TEST_PASSWORD2
            logger.info("Robokassa initialized in TEST mode")
        else:
            self.password1 = settings.ROBOKASSA_PASSWORD1
            self.password2 = settings.ROBOKASSA_PASSWORD2
            logger.info("Robokassa initialized in PRODUCTION mode")

        self.payment_url = (
            settings.ROBOKASSA_PAYMENT_URL or "https://auth.robokassa.ru/Merchant/Index.aspx"
        )
        self.hash_algorithm = "md5"

    def generate_payment_link(
        self,
        inv_id: int,
        out_sum: decimal.Decimal,
        description: str,
        email: Optional[str] = None,
        success_url: Optional[str] = None,
        fail_url: Optional[str] = None,
    ) -> str:
        """Сгенерировать ссылку на оплату"""
        signature = calculate_signature(
            self.merchant_login, out_sum, inv_id, self.password1, algorithm=self.hash_algorithm
        )
        data = {
            "MerchantLogin": self.merchant_login,
            "OutSum": str(out_sum),
            "InvId": inv_id,
            "Description": description,
            "SignatureValue": signature,
            "Culture": "ru",
            "Encoding": "utf-8",
        }
        if self.is_test:
            data["IsTest"] = "1"
        if email:
            data["Email"] = email

        # Правильная логика: если передан success_url — используем его, иначе из настроек
        data["SuccessURL"] = success_url if success_url else settings.PAYMENT_SUCCESS_URL
        data["FailURL"] = fail_url if fail_url else settings.PAYMENT_CANCEL_URL

        return f"{self.payment_url}?{urllib.parse.urlencode(data)}"

    def verify_callback(self, params: Dict[str, Any]) -> bool:
        """Проверить вебхук (Result URL, Пароль #2)"""
        try:
            out_sum = decimal.Decimal(str(params.get("OutSum", "0")))
            inv_id = int(params.get("InvId", "0"))
            signature = str(params.get("SignatureValue", ""))
            return check_signature_result(
                inv_id, out_sum, signature, self.password2, algorithm=self.hash_algorithm
            )
        except (ValueError, TypeError, decimal.InvalidOperation):
            return False

    def verify_success(self, params: Dict[str, Any]) -> bool:
        """Проверить возврат (Success URL, Пароль #1)"""
        try:
            out_sum = decimal.Decimal(str(params.get("OutSum", "0")))
            inv_id = int(params.get("InvId", "0"))
            signature = str(params.get("SignatureValue", ""))
            return check_signature_result(
                inv_id, out_sum, signature, self.password1, algorithm=self.hash_algorithm
            )
        except (ValueError, TypeError, decimal.InvalidOperation):
            return False

    def generate_callback_response(self, inv_id: int) -> str:
        """Ответ для Result URL: строго OK{inv_id}"""
        return f"OK{inv_id}"


# Синглтон
robokassa_service = RobokassaService()
