import json
from typing import Any, Dict, Optional, Tuple

import redis.asyncio as redis
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from core.logger import logger
from db.crud.user_profile import get_profile_by_user_id, update_profile
from models.user import User
from schemas.user_profile import FemaleProfileUpdate, MaleProfileUpdate

ONBOARDING_TTL = 7 * 24 * 60 * 60  # 7 дней

# Шаги для мужчин
MALE_STEPS = [
    "photo_selection",
    "my_photos",
    "basic_info",
    "about_self",
    "culture_travel_goals",
    "looking_for_privacy",
    "family_spirituality",
    "additional_social",
    "voice",
]

# Шаги для женщин
FEMALE_STEPS = [
    "my_photos",
    "basic_info",
    "location_career",
    "lifestyle",
    "about_goals",
    "details_pets",
    "social",
    "voice",
]


class OnboardingService:
    def __init__(self):
        self.redis_client = None

    async def _get_redis(self):
        if not self.redis_client:
            self.redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
        return self.redis_client

    def _get_redis_key(self, user_id: int, step_key: str = None) -> str:
        if step_key:
            return f"onboarding:{user_id}:step:{step_key}"
        return f"onboarding:{user_id}:meta"

    def _get_steps(self, gender: str) -> list:
        return MALE_STEPS if gender == "male" else FEMALE_STEPS

    def get_step_number(self, step_key: str, gender: str) -> int:
        steps = self._get_steps(gender)
        try:
            return steps.index(step_key) + 1
        except ValueError:
            return 0

    def get_next_step(self, current_step: str, gender: str) -> Optional[str]:
        steps = self._get_steps(gender)
        try:
            idx = steps.index(current_step)
            if idx + 1 < len(steps):
                return steps[idx + 1]
        except ValueError:
            pass
        return None

    def get_prev_step(self, current_step: str, gender: str) -> Optional[str]:
        steps = self._get_steps(gender)
        try:
            idx = steps.index(current_step)
            if idx - 1 >= 0:
                return steps[idx - 1]
        except ValueError:
            pass
        return None

    async def save_step_data(
        self, user_id: int, step_key: str, data: Dict[str, Any], ttl: int = ONBOARDING_TTL
    ) -> bool:
        redis_client = await self._get_redis()
        key = self._get_redis_key(user_id, step_key)
        await redis_client.setex(key, ttl, json.dumps(data, default=str))
        logger.info(f"Saved step {step_key} for user {user_id}")
        return True

    async def get_step_data(self, user_id: int, step_key: str) -> Optional[Dict[str, Any]]:
        redis_client = await self._get_redis()
        key = self._get_redis_key(user_id, step_key)
        data = await redis_client.get(key)
        if data:
            return json.loads(data)
        return None

    async def get_all_steps_data(self, user_id: int, gender: str) -> Dict[str, Any]:
        steps = self._get_steps(gender)
        result = {}
        for step_key in steps:
            data = await self.get_step_data(user_id, step_key)
            if data:
                result[step_key] = data
        return result

    async def get_completed_steps(self, user_id: int, gender: str) -> list:
        steps = self._get_steps(gender)
        completed = []
        for step_key in steps:
            data = await self.get_step_data(user_id, step_key)
            if data:
                completed.append(step_key)
        return completed

    async def get_current_step(self, user_id: int, gender: str) -> Tuple[Optional[str], int]:
        steps = self._get_steps(gender)
        completed = await self.get_completed_steps(user_id, gender)

        if len(completed) == len(steps):
            return None, len(steps)

        for step_key in steps:
            if step_key not in completed:
                step_number = steps.index(step_key) + 1
                return step_key, step_number

        return None, len(steps)

    async def can_access_step(self, user_id: int, step_key: str, gender: str) -> bool:
        steps = self._get_steps(gender)
        try:
            target_idx = steps.index(step_key)
        except ValueError:
            return False
        for i in range(target_idx):
            prev_step_key = steps[i]
            data = await self.get_step_data(user_id, prev_step_key)
            if not data:
                return False
        return True

    async def is_onboarding_complete(self, user_id: int, gender: str) -> bool:
        steps = self._get_steps(gender)
        completed = await self.get_completed_steps(user_id, gender)
        return len(completed) == len(steps)

    async def clear_onboarding(self, user_id: int) -> None:
        redis_client = await self._get_redis()
        pattern = self._get_redis_key(user_id, "*")
        keys = await redis_client.keys(pattern)
        if keys:
            await redis_client.delete(*keys)
        logger.info(f"Cleared onboarding data for user {user_id}")

    async def build_profile_data(self, user_id: int, gender: str) -> dict:
        """Собрать все данные из Redis в единый словарь для сохранения в БД"""
        all_data = await self.get_all_steps_data(user_id, gender)
        logger.info(f"User {user_id}: all_data keys = {list(all_data.keys())}")
        if "my_photos" in all_data:
            logger.info(f"User {user_id}: my_photos data = {all_data['my_photos']}")
        if "voice" in all_data:
            logger.info(f"User {user_id}: voice data = {all_data['voice']}")
        if gender == "male":
            # Собираем MaleProfileUpdate
            profile_dict = {}
            # Шаг 3: basic_info
            if "basic_info" in all_data:
                basic = all_data["basic_info"]
                profile_dict.update(
                    {
                        "first_name": basic.get("first_name"),
                        "age": basic.get("age"),
                        "height": basic.get("height"),
                        "city": basic.get("city"),
                        "other_location": basic.get("other_location"),
                        "future_locations": basic.get("future_locations"),
                        "languages": basic.get("languages"),
                    }
                )
            # Шаг 4: about_self
            if "about_self" in all_data:
                about = all_data["about_self"]
                profile_dict.update(
                    {
                        "profession": about.get("profession"),
                        "focused_on": about.get("focused_on"),
                        "lifestyle_format": about.get("lifestyle_format"),
                        "men_weekends": about.get("men_weekends"),
                    }
                )

            # Шаг 5: culture_travel_goals
            if "culture_travel_goals" in all_data:
                culture = all_data["culture_travel_goals"]
                profile_dict.update(
                    {
                        "men_cultural_taste": culture.get("men_cultural_taste"),
                        "men_travel_style": culture.get("men_travel_style"),
                        "relationship_goal": culture.get("relationship_goal"),
                    }
                )

            # Шаг 6: looking_for_privacy
            if "looking_for_privacy" in all_data:
                looking = all_data["looking_for_privacy"]
                profile_dict.update(
                    {
                        "attracted_to": looking.get("attracted_to"),
                        "partner_profession_pref": looking.get("partner_profession_pref"),
                        "dealbreakers_text": looking.get("dealbreakers_text"),
                        "privacy_preference": looking.get("privacy_preference"),
                    }
                )

            # Шаг 7: family_spirituality
            if "family_spirituality" in all_data:
                family = all_data["family_spirituality"]
                profile_dict.update(
                    {
                        "about_children": family.get("about_children"),
                        "about_pets": family.get("about_pets"),
                        "spirituality": family.get("spirituality"),
                    }
                )

            # Шаг 8: additional_social
            if "additional_social" in all_data:
                additional = all_data["additional_social"]
                profile_dict.update(
                    {
                        "communication_limits": additional.get("communication_limits"),
                        "social_net_links": additional.get("social_net_links"),
                    }
                )

            # Шаг 2: my_photos (фото)
            if "my_photos" in all_data:
                profile_dict["photos"] = all_data["my_photos"].get("photos", [])

            # Шаг 9: voice (голосовое)
            if "voice" in all_data:
                profile_dict["voice_message_url"] = all_data["voice"].get("voice_message_url")

            # Шаг 1: photo_selection (метаданные)
            if "photo_selection" in all_data:
                profile_dict["photo_selection_data"] = all_data["photo_selection"]

            return profile_dict

        else:  # female
            profile_dict = {}

            # Шаг 2: basic_info
            if "basic_info" in all_data:
                basic = all_data["basic_info"]
                profile_dict.update(
                    {
                        "first_name": basic.get("first_name"),
                        "age": basic.get("age"),
                        "height": basic.get("height"),
                        "hair_color": basic.get("hair_color"),
                        "body_type": basic.get("body_type"),
                    }
                )

            # Шаг 3: location_career
            if "location_career" in all_data:
                loc = all_data["location_career"]
                profile_dict.update(
                    {
                        "city": loc.get("city"),
                        "other_location": loc.get("other_location"),
                        "future_locations": loc.get("future_locations"),
                        "languages": loc.get("languages"),
                        "profession": loc.get("profession"),
                        "focused_on": loc.get("focused_on"),
                    }
                )

            # Шаг 4: lifestyle
            if "lifestyle" in all_data:
                style = all_data["lifestyle"]
                profile_dict.update(
                    {
                        "lifestyle_format": style.get("lifestyle_format"),
                        "women_weekends": style.get("women_weekends"),
                        "women_travel_style": style.get("women_travel_style"),
                    }
                )

            # Шаг 5: about_goals
            if "about_goals" in all_data:
                goals = all_data["about_goals"]
                profile_dict.update(
                    {
                        "about_self": goals.get("about_self"),
                        "relationship_goal": goals.get("relationship_goal"),
                        "about_children": goals.get("about_children"),
                        "love_languages_receive": goals.get("love_languages_receive"),
                        "love_languages_express": goals.get("love_languages_express"),
                    }
                )

            # Шаг 6: details_pets
            if "details_pets" in all_data:
                details = all_data["details_pets"]
                profile_dict.update(
                    {
                        "attracted_to": details.get("attracted_to"),
                        "dealbreakers_text": details.get("dealbreakers_text"),
                        "about_pets": details.get("about_pets"),
                    }
                )

            # Шаг 7: social
            if "social" in all_data:
                profile_dict["social_net_links"] = all_data["social"].get("social_net_links")

            # Шаг 1: my_photos
            if "my_photos" in all_data:
                profile_dict["photos"] = all_data["my_photos"].get("photos", [])

            # Шаг 8: voice
            if "voice" in all_data:
                profile_dict["voice_message_url"] = all_data["voice"].get("voice_message_url")

            return profile_dict

    async def complete_onboarding(
        self, user_id: int, gender: str, db: AsyncSession
    ) -> Optional[User]:
        """Завершить онбординг — сохранить профиль в БД"""
        if not await self.is_onboarding_complete(user_id, gender):
            logger.warning(f"Onboarding not complete for user {user_id}")
            return None

        profile_data_dict = await self.build_profile_data(user_id, gender)

        if gender == "male":
            profile_update = MaleProfileUpdate(**profile_data_dict)
        else:
            profile_update = FemaleProfileUpdate(**profile_data_dict)

        await update_profile(db, user_id, gender, profile_update)
        profile = await get_profile_by_user_id(db, user_id)
        await self.clear_onboarding(user_id)

        return profile


onboarding_service = OnboardingService()
