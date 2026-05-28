import random
from typing import List

from core.logger import logger
from models import UserDataset
from schemas.feed import FeedItemResponse


class AIService:
    """Сервис для AI-рекомендаций (заглушка)"""

    async def get_recommendations(
        self, user_id: int, dataset: UserDataset, limit: int = 20
    ) -> List[FeedItemResponse]:
        """
        Заглушка AI-рекомендаций для мужчин.
        Возвращает девушек с фото и весами совместимости.
        """
        logger.info(f"AI recommendations requested for user {user_id}")

        # TODO: Здесь будет реальная нейронка

        # Заглушка: возвращаем тестовые данные
        recommendations = []
        for i in range(limit):
            # Генерируем тестовые данные
            age = random.randint(20, 35)
            city = random.choice(["Москва", "СПб", "Казань", "Сочи", "Екатеринбург"])
            interests = random.sample(
                ["спорт", "музыка", "кино", "путешествия", "йога", "чтение", "танцы", "рисование"],
                3,
            )

            feed_item = FeedItemResponse(
                user_id=1000 + i,  # тестовые ID
                first_name=f"Анна_{i}",
                age=age,
                city=city,
                interests=interests,
                about=f"Люблю {', '.join(interests)}. Живу в {city}. Ищу серьезные отношения.",
                # Девушки с фото!
                avatar_url=f"/uploads/avatars/test_girl_{i}.jpg",
                photo_preview_url=f"/uploads/previews/test_girl_{i}.jpg",
                # Данные AI
                compatibility=f"{random.randint(70, 98)}%",
                score=round(random.uniform(0.6, 0.99), 2),
                matched_criteria=random.sample(
                    ["age", "city", "interests", "lifestyle", "values"], 2
                ),
                recommendation_reason=random.choice(
                    [
                        "Высокая совместимость по интересам",
                        "Ищет того же, что и вы",
                        "Живет рядом с вами",
                        "Общие ценности",
                        "Отличное совпадение по характеру",
                    ]
                ),
                # Метаданные
                has_photo=True,
                is_ai_recommended=True,
            )
            recommendations.append(feed_item)

        return recommendations


# Создаем единственный экземпляр
ai_service = AIService()
