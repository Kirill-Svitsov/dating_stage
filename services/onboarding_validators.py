from typing import Any, Dict, Optional

from pydantic import ValidationError

from constatns import ErrorCode
from core.exceptions import raise_error
from schemas.onboarding import (
    FemaleAboutGoalsData,
    FemaleBasicInfoData,
    FemaleDetailsPetsData,
    FemaleLifestyleData,
    FemaleLocationCareerData,
    FemaleSocialData,
    FemaleVoiceData,
    MaleAboutSelfData,
    MaleAdditionalSocialData,
    MaleBasicInfoData,
    MaleCultureTravelGoalsData,
    MaleFamilySpiritualityData,
    MaleLookingForPrivacyData,
    MaleVoiceData,
)


async def validate_onboarding_step(
    gender: str,
    step_key: str,
    data: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """
    Валидирует данные шага онбординга.
    Возвращает валидированные данные или выбрасывает ошибку.
    """
    if not data or data == {}:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=f"Шаг '{step_key}' не может быть пустым. Заполните все поля.",
            field="data",
        )

    if gender == "male":
        return _validate_male_step(step_key, data)
    else:
        return _validate_female_step(step_key, data)


def _validate_male_step(step_key: str, data: Dict[str, Any]) -> Dict[str, Any]:
    try:
        if step_key == "basic_info":
            validated = MaleBasicInfoData(**data)
        elif step_key == "about_self":
            validated = MaleAboutSelfData(**data)
        elif step_key == "culture_travel_goals":
            validated = MaleCultureTravelGoalsData(**data)
        elif step_key == "looking_for_privacy":
            validated = MaleLookingForPrivacyData(**data)
        elif step_key == "family_spirituality":
            validated = MaleFamilySpiritualityData(**data)
        elif step_key == "additional_social":
            validated = MaleAdditionalSocialData(**data)
        elif step_key == "voice":
            validated = MaleVoiceData(**data)
        elif step_key in ["photo_selection", "my_photos"]:
            return data
        else:
            raise_error(
                code=ErrorCode.NOT_FOUND,
                message=f"Неизвестный шаг: {step_key}",
                field="step_key",
                http_status=404,
            )
        return validated.model_dump(exclude_unset=True)
    except ValidationError as e:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Ошибка валидации данных шага",
            details={"errors": e.errors()},
            http_status=400,
        )


def _validate_female_step(step_key: str, data: Dict[str, Any]) -> Dict[str, Any]:
    try:
        if step_key == "basic_info":
            validated = FemaleBasicInfoData(**data)
        elif step_key == "location_career":
            validated = FemaleLocationCareerData(**data)
        elif step_key == "lifestyle":
            validated = FemaleLifestyleData(**data)
        elif step_key == "about_goals":
            validated = FemaleAboutGoalsData(**data)
        elif step_key == "details_pets":
            validated = FemaleDetailsPetsData(**data)
        elif step_key == "social":
            validated = FemaleSocialData(**data)
        elif step_key == "voice":
            validated = FemaleVoiceData(**data)
        elif step_key == "my_photos":
            photos = data.get("photos", [])
            if len(photos) < 2:
                raise_error(
                    code=ErrorCode.PHOTOS_REQUIRED,
                    message="Для женщин обязательно минимум 2 фото",
                    field="photos",
                )
            return data
        else:
            raise_error(
                code=ErrorCode.NOT_FOUND,
                message=f"Неизвестный шаг: {step_key}",
                field="step_key",
                http_status=404,
            )
        return validated.model_dump(exclude_unset=True)
    except ValidationError as e:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Ошибка валидации данных шага",
            details={"errors": e.errors()},
            http_status=400,
        )
