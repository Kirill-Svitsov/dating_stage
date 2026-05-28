from typing import Any, Dict, Optional

import httpx

from config import settings
from core.logger import logger


class PersonaService:
    """Сервис для работы с Persona API"""

    def __init__(self):
        self.api_key = settings.PERSONA_API_KEY
        self.api_url = settings.PERSONA_API_URL  # https://api.withpersona.com/api/v1
        self.inquiry_template_id = settings.PERSONA_TEMPLATE_ID

    async def _generate_one_time_link(self, inquiry_id: str) -> Optional[str]:
        """
        Генерирует one-time link для существующего inquiry.
        Это отдельный вызов API, который нужно делать ПОСЛЕ создания inquiry.
        """
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.api_url}/inquiries/{inquiry_id}/generate-one-time-link",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Persona-Version": "2023-01-05",
                    },
                )
                if response.status_code in (200, 201):
                    data = response.json()
                    otl = data.get("meta", {}).get("one-time-link")
                    logger.info(f"Generated one-time-link: {otl}")
                    return otl
                else:
                    logger.error(
                        f"Failed to generate OTL: {response.status_code} - {response.text}"
                    )
                    return None
        except Exception as e:
            logger.error(f"Error generating one-time-link: {e}")
            return None

    async def create_session(
        self, user_id: int, return_url: Optional[str] = None
    ) -> Optional[dict]:
        """Создаёт новый inquiry и возвращает данные для виджета."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.api_url}/inquiries",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                        "Persona-Version": "2023-01-05",
                    },
                    json={
                        "data": {
                            "attributes": {
                                "inquiry-template-id": self.inquiry_template_id,
                                "reference-id": str(user_id),
                                # "redirect-uri": return_url,
                            }
                        }
                    },
                )
                if response.status_code not in (200, 201):
                    logger.error(
                        f"Persona API error on create: {response.status_code} - {response.text}"
                    )
                    return None

                data = response.json()
                inquiry_id = data["data"]["id"]
                logger.info(f"Persona inquiry created: {inquiry_id}")
                # отдельный запрос на создание токена
                one_time_link = await self._generate_one_time_link(inquiry_id)
                return {
                    "inquiry_id": inquiry_id,
                    "session_token": one_time_link,
                    "verification_url": f"https://withpersona.com/verify?inquiry-id={inquiry_id}",
                }
        except Exception as e:
            logger.error(f"Persona service error in create_session: {e}")
            return None

    def get_verification_url(self, inquiry_id: str) -> str:
        """
        Возвращает URL для прохождения верификации по inquiry_id.
        """
        return f"https://withpersona.com/verify?inquiry-id={inquiry_id}"

    async def get_inquiry_status(self, inquiry_id: str) -> Optional[Dict[str, Any]]:
        """Получает статус верификации по inquiry_id"""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.api_url}/inquiries/{inquiry_id}",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Persona-Version": "2023-01-05",
                    },
                )

                if response.status_code == 200:
                    return response.json()
                else:
                    logger.error(f"Failed to get inquiry status: {response.status_code}")
                    return None

        except Exception as e:
            logger.error(f"Persona service error in get_inquiry_status: {e}")
            return None


# Singleton instance
persona_service = PersonaService()
