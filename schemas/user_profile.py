from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def fix_url(url: str | None) -> str | None:
    """Заменяет http на https"""
    if not url:
        return url
    if url.startswith("http://"):
        return url.replace("http://", "https://", 1)
    return url


# =============================================================================
# === ФОТО ===
# =============================================================================


class ProfilePhotoCreate(BaseModel):
    """Создание фото"""

    url: str = Field(..., max_length=500)
    photo_type: Optional[str] = Field("other", max_length=20)
    sort_order: int = 0
    is_primary: bool = False


class ProfilePhotoUpdate(BaseModel):
    """Обновление фото"""

    photo_type: Optional[str] = None
    sort_order: Optional[int] = None
    is_primary: Optional[bool] = None


# =============================================================================
# === ЖЕНСКАЯ АНКЕТА ===
# =============================================================================


class FemaleProfileUpdate(BaseModel):
    """Полная схема для женщин"""

    # Base info (ОБЯЗАТЕЛЬНЫЕ)
    first_name: str = Field(..., min_length=2, max_length=100)
    age: int = Field(..., ge=18, le=99)

    # Body (НЕОБЯЗАТЕЛЬНЫЕ)
    height: Optional[int] = Field(None, ge=140, le=220)
    hair_color: Optional[str] = Field(None, max_length=50)
    body_type: Optional[str] = Field(None, max_length=50)

    # Location (ОБЯЗАТЕЛЬНЫЙ city, остальное опционально)
    city: str = Field(..., min_length=2, max_length=100)
    other_location: Optional[str] = Field(None, max_length=100)
    future_locations: Optional[List[str]] = None
    languages: Optional[List[str]] = None

    # Profession (НЕОБЯЗАТЕЛЬНЫЕ)
    profession: Optional[str] = Field(None, max_length=500)
    focused_on: Optional[str] = Field(None, max_length=500)

    # Lifestyle (НЕОБЯЗАТЕЛЬНЫЕ)
    lifestyle_format: Optional[str] = Field(None, max_length=500)
    women_weekends: Optional[List[str]] = None
    women_travel_style: Optional[List[str]] = None

    # Bio (ОБЯЗАТЕЛЬНЫЙ about_self)
    about_self: str = Field(..., min_length=5, max_length=1000)
    relationship_goal: Optional[str] = Field(None, max_length=100)
    about_children: Optional[str] = Field(None, max_length=300)
    about_pets: Optional[str] = Field(None, max_length=300)
    voice_message_url: Optional[str] = Field(None, max_length=500)

    # Языки любви (НЕОБЯЗАТЕЛЬНЫЕ)
    love_languages_receive: Optional[List[str]] = None
    love_languages_express: Optional[List[str]] = None

    # Major things (НЕОБЯЗАТЕЛЬНЫЕ)
    attracted_to: Optional[str] = Field(None, min_length=5, max_length=500)
    dealbreakers_text: Optional[str] = Field(None, min_length=5, max_length=500)

    # Social (НЕОБЯЗАТЕЛЬНЫЙ)
    social_net_links: Optional[dict] = None

    # Photos
    photos: Optional[List[ProfilePhotoCreate]] = Field(None, min_length=2)

    @field_validator("photos")
    @classmethod
    def validate_photos_count(
        cls, v: Optional[List[ProfilePhotoCreate]]
    ) -> Optional[List[ProfilePhotoCreate]]:
        if v is not None and len(v) < 2:
            raise ValueError("Для женщин обязательно минимум 2 фото")
        if v is not None and v:
            has_primary = any(p.is_primary for p in v)
            if not has_primary:
                v[0].is_primary = True
        return v


# =============================================================================
# === МУЖСКАЯ АНКЕТА ===
# =============================================================================


class MaleProfileUpdate(BaseModel):
    """Схема для мужчин"""

    # Base info (ОБЯЗАТЕЛЬНЫЕ)
    first_name: str = Field(..., min_length=2, max_length=100)
    age: int = Field(..., ge=18, le=99)
    height: Optional[int] = Field(None, ge=140, le=220)

    # Location (ОБЯЗАТЕЛЬНЫЙ city)
    city: str = Field(..., min_length=2, max_length=100)
    other_location: Optional[str] = Field(None, max_length=100)
    future_locations: Optional[List[str]] = None
    languages: Optional[List[str]] = None

    # Profession & Goals (НЕОБЯЗАТЕЛЬНЫЕ)
    profession: Optional[str] = Field(None, max_length=500)
    focused_on: Optional[str] = Field(None, max_length=500)
    lifestyle_format: Optional[str] = Field(None, max_length=500)

    # Bio (НЕОБЯЗАТЕЛЬНЫЙ about_self)
    about_self: Optional[str] = Field(None, max_length=1000)
    relationship_goal: Optional[str] = Field(None, max_length=100)
    voice_message_url: Optional[str] = Field(None, max_length=500)

    # Что привлекает / не подходит (НЕОБЯЗАТЕЛЬНЫЕ)
    attracted_to: Optional[str] = Field(None, min_length=5, max_length=500)
    dealbreakers_text: Optional[str] = Field(None, min_length=5, max_length=500)
    partner_profession_pref: Optional[str] = Field(None, max_length=500)

    # Lifestyle мужские (НЕОБЯЗАТЕЛЬНЫЕ)
    men_weekends: Optional[str] = Field(None, max_length=1000)
    men_travel_style: Optional[str] = Field(None, max_length=1000)
    men_cultural_taste: Optional[str] = Field(None, max_length=1000)

    # Дополнительные поля (НЕОБЯЗАТЕЛЬНЫЕ)
    spirituality: Optional[str] = Field(None, max_length=100)
    communication_limits: Optional[str] = None
    privacy_preference: Optional[str] = Field(None, max_length=100)

    # Языки любви (НЕОБЯЗАТЕЛЬНЫЕ)
    love_languages_receive: Optional[List[str]] = None
    love_languages_express: Optional[List[str]] = None

    # Дети и питомцы (НЕОБЯЗАТЕЛЬНЫЕ)
    about_children: Optional[str] = Field(None, max_length=300)
    about_pets: Optional[str] = Field(None, max_length=300)

    # Photos (ОПЦИОНАЛЬНО)
    photos: Optional[List[ProfilePhotoCreate]] = Field(None)

    # Social (НЕОБЯЗАТЕЛЬНЫЙ)
    social_net_links: Optional[dict] = None

    @field_validator("photos")
    @classmethod
    def validate_photos_max(
        cls, v: Optional[List[ProfilePhotoCreate]]
    ) -> Optional[List[ProfilePhotoCreate]]:
        if v is None:
            return v
        if len(v) > 10:
            raise ValueError("Максимум 10 фото")
        return v


# =============================================================================
# === ОТВЕТЫ ===
# =============================================================================


class UserProfileDataResponse(BaseModel):
    """Данные профиля для владельца (приватно)"""

    model_config = ConfigDict(from_attributes=True)

    first_name: Optional[str] = None
    age: Optional[int] = None
    height: Optional[int] = None
    city: Optional[str] = None
    other_location: Optional[str] = None
    future_locations: Optional[List[str]] = None
    languages: Optional[List[str]] = None
    profession: Optional[str] = None
    focused_on: Optional[str] = None
    lifestyle_format: Optional[str] = None
    about_self: Optional[str] = None
    relationship_goal: Optional[str] = None
    about_children: Optional[str] = None
    about_pets: Optional[str] = None
    voice_message_url: Optional[str] = None
    attracted_to: Optional[str] = None
    dealbreakers_text: Optional[str] = None
    partner_profession_pref: Optional[str] = None
    hair_color: Optional[str] = None
    body_type: Optional[str] = None
    women_weekends: Optional[List[str]] = None
    women_travel_style: Optional[List[str]] = None
    men_weekends: Optional[str] = None
    men_travel_style: Optional[str] = None
    men_cultural_taste: Optional[str] = None
    spirituality: Optional[str] = None
    communication_limits: Optional[str] = None
    privacy_preference: Optional[str] = None
    love_languages_receive: Optional[List[str]] = None
    love_languages_express: Optional[List[str]] = None
    social_net_links: Optional[dict] = None
    is_complete: bool = False
    completion_percentage: int = 0
    is_photos_public: bool = True
    is_hidden: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    photos: List[dict] = []

    @classmethod
    def from_models(cls, profile) -> "UserProfileDataResponse":
        """Сборка ответа из модели профиля"""
        if not profile:
            return cls()

        photos = []
        if profile.photos:
            photos = [
                {
                    "id": p.id,
                    "url": fix_url(p.url),
                    "type": p.photo_type,
                    "is_primary": p.is_primary,
                    "sort_order": p.sort_order,
                }
                for p in profile.photos
            ]

        return cls(
            first_name=profile.first_name,
            age=profile.age,
            height=profile.height,
            city=profile.city,
            other_location=profile.other_location,
            future_locations=profile.future_locations,
            languages=profile.languages,
            profession=profile.profession,
            focused_on=profile.focused_on,
            lifestyle_format=profile.lifestyle_format,
            about_self=profile.about_self,
            relationship_goal=profile.relationship_goal,
            about_children=profile.about_children,
            about_pets=profile.about_pets,
            voice_message_url=fix_url(profile.voice_message_url),
            attracted_to=profile.attracted_to,
            dealbreakers_text=profile.dealbreakers_text,
            partner_profession_pref=getattr(profile, "partner_profession_pref", None),
            hair_color=profile.hair_color,
            body_type=profile.body_type,
            women_weekends=profile.women_weekends,
            women_travel_style=profile.women_travel_style,
            men_weekends=profile.men_weekends,
            men_travel_style=profile.men_travel_style,
            men_cultural_taste=profile.men_cultural_taste,
            spirituality=profile.spirituality,
            communication_limits=profile.communication_limits,
            privacy_preference=profile.privacy_preference,
            love_languages_receive=profile.love_languages_receive,
            love_languages_express=profile.love_languages_express,
            social_net_links=profile.social_net_links,
            is_complete=profile.is_complete or False,
            completion_percentage=profile.completion_percentage or 0,
            is_photos_public=(
                profile.is_photos_public if hasattr(profile, "is_photos_public") else True
            ),
            is_hidden=profile.is_hidden or False,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
            photos=photos,
        )


class UserPublicProfileResponse(BaseModel):
    """Публичный профиль (для просмотра другими)"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    gender: str
    is_verified: bool
    is_premium: bool

    # Основная информация
    first_name: str
    age: int
    height: Optional[int] = None
    city: str
    about_self: Optional[str] = None
    relationship_goal: Optional[str] = None
    is_hidden: bool = False

    # Внешность (для женщин)
    hair_color: Optional[str] = None
    body_type: Optional[str] = None

    # Языки и профессия
    languages: Optional[List[str]] = None
    profession: Optional[str] = None

    # Для мужчин
    men_cultural_taste: Optional[str] = None
    men_weekends: Optional[str] = None
    men_travel_style: Optional[str] = None

    # Общие поля
    focused_on: Optional[str] = None
    lifestyle_format: Optional[str] = None
    attracted_to: Optional[str] = None
    dealbreakers_text: Optional[str] = None
    partner_profession_pref: Optional[str] = None
    spirituality: Optional[str] = None
    communication_limits: Optional[str] = None
    privacy_preference: Optional[str] = None

    # Языки любви
    love_languages_receive: Optional[List[str]] = None
    love_languages_express: Optional[List[str]] = None

    # Дети и питомцы
    about_children: Optional[str] = None
    about_pets: Optional[str] = None

    # Соцсети и голос
    social_net_links: Optional[dict] = None
    voice_message_url: Optional[str] = None

    # Фото
    photos: List[dict] = []
    photos_available: bool = False

    # Вычисляемое поле интересы
    interests: Optional[List[str]] = None

    # Для женщин
    women_weekends: Optional[List[str]] = None
    women_travel_style: Optional[List[str]] = None

    @classmethod
    def from_models(
        cls, user, profile, include_photos: bool = True, photos_available: bool = True
    ) -> "UserPublicProfileResponse":
        photos = []
        if profile and include_photos and profile.photos:
            for p in profile.photos:
                photo_data = {
                    "id": p.id,
                    "url": p.url,
                    "type": p.photo_type,
                    "is_primary": p.is_primary,
                }
                if not photos_available:
                    blur_url = p.url.replace("/images/", "/blur/")
                    if not blur_url.endswith("_blur.jpg"):
                        base = blur_url.rsplit(".", 1)[0]
                        blur_url = f"{base}_blur.jpg"
                    photo_data["url"] = blur_url
                photos.append(photo_data)

        # Формируем интересы для мужчин
        interests = []
        if profile and user.gender == "male":
            if profile.men_weekends:
                interests.append(
                    profile.men_weekends[:50]
                    if len(profile.men_weekends) > 50
                    else profile.men_weekends
                )
            if profile.men_travel_style:
                interests.append(
                    profile.men_travel_style[:50]
                    if len(profile.men_travel_style) > 50
                    else profile.men_travel_style
                )
            if profile.men_cultural_taste:
                interests.append(
                    profile.men_cultural_taste[:50]
                    if len(profile.men_cultural_taste) > 50
                    else profile.men_cultural_taste
                )

        return cls(
            id=user.id,
            username=user.username,
            gender=user.gender,
            is_verified=user.is_verified,
            is_premium=user.is_premium,
            first_name=profile.first_name if profile else "",
            age=profile.age if profile else 0,
            height=profile.height if profile else None,
            city=profile.city if profile else "",
            about_self=profile.about_self if profile else None,
            relationship_goal=profile.relationship_goal if profile else None,
            is_hidden=profile.is_hidden if profile else False,
            hair_color=profile.hair_color if profile else None,
            body_type=profile.body_type if profile else None,
            languages=profile.languages if profile else None,
            profession=profile.profession if profile else None,
            men_cultural_taste=profile.men_cultural_taste if profile else None,
            men_weekends=profile.men_weekends if profile else None,
            men_travel_style=profile.men_travel_style if profile else None,
            focused_on=profile.focused_on if profile else None,
            lifestyle_format=profile.lifestyle_format if profile else None,
            attracted_to=profile.attracted_to if profile else None,
            dealbreakers_text=profile.dealbreakers_text if profile else None,
            partner_profession_pref=profile.partner_profession_pref if profile else None,
            spirituality=profile.spirituality if profile else None,
            communication_limits=profile.communication_limits if profile else None,
            privacy_preference=profile.privacy_preference if profile else None,
            love_languages_receive=profile.love_languages_receive if profile else None,
            love_languages_express=profile.love_languages_express if profile else None,
            about_children=profile.about_children if profile else None,
            about_pets=profile.about_pets if profile else None,
            social_net_links=profile.social_net_links if profile else None,
            voice_message_url=profile.voice_message_url if profile else None,
            photos=photos,
            photos_available=photos_available,
            interests=interests if interests else None,
            women_weekends=profile.women_weekends if profile and user.gender == "female" else None,
            women_travel_style=(
                profile.women_travel_style if profile and user.gender == "female" else None
            ),
        )


class FemaleProfilePatch(BaseModel):
    first_name: Optional[str] = Field(None, min_length=2, max_length=100)
    age: Optional[int] = Field(None, ge=18, le=99)
    height: Optional[int] = Field(None, ge=140, le=220)
    hair_color: Optional[str] = None
    body_type: Optional[str] = None
    city: Optional[str] = Field(None, min_length=2, max_length=100)
    other_location: Optional[str] = None
    future_locations: Optional[List[str]] = None
    languages: Optional[List[str]] = None
    profession: Optional[str] = None
    focused_on: Optional[str] = None
    lifestyle_format: Optional[str] = None
    women_weekends: Optional[List[str]] = None
    women_travel_style: Optional[List[str]] = None
    about_self: Optional[str] = Field(None, min_length=5, max_length=1000)
    relationship_goal: Optional[str] = None
    about_children: Optional[str] = None
    about_pets: Optional[str] = None
    voice_message_url: Optional[str] = None
    love_languages_receive: Optional[List[str]] = None
    love_languages_express: Optional[List[str]] = None
    attracted_to: Optional[str] = None
    dealbreakers_text: Optional[str] = None
    social_net_links: Optional[dict] = None
    photos: Optional[List[ProfilePhotoCreate]] = None


class MaleProfilePatch(BaseModel):
    first_name: Optional[str] = Field(None, min_length=2, max_length=100)
    age: Optional[int] = Field(None, ge=18, le=99)
    height: Optional[int] = Field(None, ge=140, le=220)
    city: Optional[str] = Field(None, min_length=2, max_length=100)
    other_location: Optional[str] = None
    future_locations: Optional[List[str]] = None
    languages: Optional[List[str]] = None
    profession: Optional[str] = None
    focused_on: Optional[str] = None
    lifestyle_format: Optional[str] = None
    about_self: Optional[str] = None
    relationship_goal: Optional[str] = None
    voice_message_url: Optional[str] = None
    attracted_to: Optional[str] = None
    dealbreakers_text: Optional[str] = None
    partner_profession_pref: Optional[str] = None
    men_weekends: Optional[str] = None
    men_travel_style: Optional[str] = None
    men_cultural_taste: Optional[str] = None
    spirituality: Optional[str] = None
    communication_limits: Optional[str] = None
    privacy_preference: Optional[str] = None
    love_languages_receive: Optional[List[str]] = None
    love_languages_express: Optional[List[str]] = None
    about_children: Optional[str] = None
    about_pets: Optional[str] = None
    social_net_links: Optional[dict] = None
    photos: Optional[List[ProfilePhotoCreate]] = None


class PendingResponse(BaseModel):
    message: str
    pending: bool = True
