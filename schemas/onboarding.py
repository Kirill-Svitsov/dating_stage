from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

# =============================================================================
# === БАЗОВЫЕ СХЕМЫ ===
# =============================================================================


class OnboardingStepResponse(BaseModel):
    """Ответ с данными шага"""

    step_key: str
    step_number: int
    total_steps: int
    data: Optional[Dict[str, Any]] = None
    is_completed: bool = False
    next_step: Optional[str] = None
    prev_step: Optional[str] = None


class OnboardingStepUpdate(BaseModel):
    step_key: str = Field(..., description="Ключ шага")
    data: dict = Field(..., description="Данные шага")


class OnboardingCompleteResponse(BaseModel):
    success: bool
    message: str
    profile_id: int


class OnboardingStatusResponse(BaseModel):
    total_steps: int
    completed_steps: int
    is_complete: bool
    current_step: Optional[str] = None
    current_step_number: int = 0
    completed_step_keys: List[str] = []


# =============================================================================
# === СХЕМЫ ДАННЫХ ДЛЯ КАЖДОГО ШАГА — ВСЕ ПОЛЯ ОБЯЗАТЕЛЬНЫЕ ===
# =============================================================================


# --- Мужчина, шаг 1: выбор фото для AI ---
class MalePhotoSelectionData(BaseModel):
    selected_photo_id: str = Field(..., description="ID выбранного фото")


# --- Мужчина, шаг 2: загрузка своих фото ---
class MaleMyPhotosData(BaseModel):
    photos: List[Dict[str, Any]] = Field(..., description="Массив загруженных фото")


# --- Мужчина, шаг 3: основное ---
class MaleBasicInfoData(BaseModel):
    first_name: str = Field(..., min_length=2, max_length=100)
    age: int = Field(..., ge=18, le=99)
    height: int = Field(..., ge=140, le=220)
    city: str = Field(..., min_length=2, max_length=100)
    other_location: str = Field(..., max_length=100)
    future_locations: List[str] = Field(..., description="Города для переезда")
    languages: List[str] = Field(..., description="Языки")


# --- Мужчина, шаг 4: о себе ---
class MaleAboutSelfData(BaseModel):
    profession: str = Field(..., max_length=500)
    focused_on: str = Field(..., max_length=500)
    lifestyle_format: str = Field(..., max_length=500)
    men_weekends: str = Field(..., max_length=1000)


# --- Мужчина, шаг 5: культура, путешествия, цель ---
class MaleCultureTravelGoalsData(BaseModel):
    men_cultural_taste: str = Field(..., max_length=1000)
    men_travel_style: str = Field(..., max_length=1000)
    relationship_goal: str = Field(..., max_length=100)


# --- Мужчина, шаг 6: кого ищу + приватность ---
class MaleLookingForPrivacyData(BaseModel):
    attracted_to: str = Field(..., min_length=5, max_length=500)
    partner_profession_pref: str = Field(..., max_length=500)
    dealbreakers_text: str = Field(..., min_length=5, max_length=500)
    privacy_preference: str = Field(..., max_length=100)


# --- Мужчина, шаг 7: дети, питомцы, духовность ---
class MaleFamilySpiritualityData(BaseModel):
    about_children: str = Field(..., max_length=300)
    about_pets: str = Field(..., max_length=300)
    spirituality: str = Field(..., max_length=100)


# --- Мужчина, шаг 8: дополнительно, соцсети ---
class MaleAdditionalSocialData(BaseModel):
    communication_limits: str = Field(..., description="Дополнительные ограничения")
    social_net_links: dict = Field(..., description="Социальные сети")


# --- Мужчина, шаг 9: голосовое сообщение ---
class MaleVoiceData(BaseModel):
    voice_message_url: str = Field(..., max_length=500)


# --- Женщина, шаг 1: загрузка фото ---
class FemaleMyPhotosData(BaseModel):
    photos: List[Dict[str, Any]] = Field(..., min_length=2, description="Минимум 2 фото")


# --- Женщина, шаг 2: основное ---
class FemaleBasicInfoData(BaseModel):
    first_name: str = Field(..., min_length=2, max_length=100)
    age: int = Field(..., ge=18, le=99)
    height: int = Field(..., ge=140, le=220)
    hair_color: str = Field(..., max_length=50)
    body_type: str = Field(..., max_length=50)


# --- Женщина, шаг 3: гео, языки, профессия ---
class FemaleLocationCareerData(BaseModel):
    city: str = Field(..., min_length=2, max_length=100)
    other_location: str = Field(..., max_length=100)
    future_locations: List[str] = Field(..., description="Города для переезда")
    languages: List[str] = Field(..., description="Языки")
    profession: str = Field(..., max_length=500)
    focused_on: str = Field(..., max_length=500)


# --- Женщина, шаг 4: формат жизни, выходные, путешествия ---
class FemaleLifestyleData(BaseModel):
    lifestyle_format: str = Field(..., max_length=500)
    women_weekends: List[str] = Field(..., description="Чем занимается в выходные")
    women_travel_style: List[str] = Field(..., description="Стиль путешествий")


# --- Женщина, шаг 5: о себе, цель, дети, язык любви ---
class FemaleAboutGoalsData(BaseModel):
    about_self: str = Field(..., min_length=5, max_length=1000)
    relationship_goal: str = Field(..., max_length=100)
    about_children: str = Field(..., max_length=300)
    love_languages_receive: List[str] = Field(..., description="Как получать любовь")
    love_languages_express: List[str] = Field(..., description="Как выражать любовь")


# --- Женщина, шаг 6: важные детали, питомцы ---
class FemaleDetailsPetsData(BaseModel):
    attracted_to: str = Field(..., min_length=5, max_length=500)
    dealbreakers_text: str = Field(..., min_length=5, max_length=500)
    about_pets: str = Field(..., max_length=300)


# --- Женщина, шаг 7: соцсети ---
class FemaleSocialData(BaseModel):
    social_net_links: dict = Field(..., description="Социальные сети")


# --- Женщина, шаг 8: голосовое ---
class FemaleVoiceData(BaseModel):
    voice_message_url: str = Field(..., max_length=500)
