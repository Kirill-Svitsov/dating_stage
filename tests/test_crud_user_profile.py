"""Тесты CRUD операций с профилями пользователей.
Запуск: make test-file FILE=tests/test_crud_user_profile.py
"""

import pytest

from db.crud import user_profile as profile_crud

from .conftest import create_full_profile, create_test_user, login_user, verify_user_by_email

pytestmark = pytest.mark.asyncio


class TestUserProfileCRUD:
    """Тесты CRUD операций с профилями"""

    async def test_get_profile_by_user_id_success(self, client, db_session):
        """Успешное получение профиля по ID пользователя."""
        user = await create_test_user(client, "get_profile@example.com", gender="female")
        token = await login_user(client, "get_profile@example.com", user["password"])
        await create_full_profile(client, token, gender="female")

        profile = await profile_crud.get_profile_by_user_id(db_session, user["user_id"])

        assert profile is not None
        assert profile.user_id == user["user_id"]

    async def test_get_profile_by_user_id_not_found(self, db_session):
        """Получение профиля несуществующего пользователя."""
        profile = await profile_crud.get_profile_by_user_id(db_session, 99999)
        assert profile is None

    async def test_get_or_create_profile_new(self, client, db_session):
        """Создание нового профиля если не существует."""
        user = await create_test_user(client, "new_profile@example.com", gender="female")
        await verify_user_by_email("new_profile@example.com")

        profile = await profile_crud.get_or_create_profile(db_session, user["user_id"])

        assert profile is not None
        assert profile.user_id == user["user_id"]
        assert profile.id is not None

    async def test_get_or_create_profile_existing(self, client, db_session):
        """Получение существующего профиля."""
        user = await create_test_user(client, "existing_profile@example.com", gender="female")
        await verify_user_by_email("existing_profile@example.com")
        token = await login_user(client, "existing_profile@example.com", user["password"])
        await create_full_profile(client, token, gender="female")

        profile1 = await profile_crud.get_or_create_profile(db_session, user["user_id"])
        profile2 = await profile_crud.get_or_create_profile(db_session, user["user_id"])

        assert profile1.id == profile2.id

    async def test_update_profile_female(self, client, db_session):
        """Обновление женского профиля."""
        from schemas.user_profile import FemaleProfileUpdate

        user = await create_test_user(client, "update_female@example.com", gender="female")
        await verify_user_by_email("update_female@example.com")

        profile_data = FemaleProfileUpdate(
            first_name="Анна",
            age=25,
            height=170,
            city="Москва",
            about_self="Люблю жизнь",
            relationship_goal="серьезные отношения",
            about_children="хочу детей",
            about_pets="люблю кошек",
            attracted_to="ум и юмор",
            dealbreakers_text="курения",
            hair_color="блондинка",
            body_type="стройное",
            women_weekends=["природа", "друзья"],
            women_travel_style=["активный", "пляж"],
            love_languages_receive=["качество времени"],
            love_languages_express=["подарки"],
            social_net_links={"instagram": "@anna"},
            profession="дизайнер",
            focused_on="карьера",
            lifestyle_format="гибридный",
            other_location="СПБ",
            future_locations=["Москва"],
            languages=["русский", "английский"],
            voice_message_url="https://example.com/voice.mp3",
        )

        profile = await profile_crud.update_profile(
            db_session, user["user_id"], "female", profile_data
        )

        assert profile is not None
        assert profile.first_name == "Анна"
        assert profile.age == 25
        assert profile.city == "Москва"
        assert profile.hair_color == "блондинка"
        assert profile.body_type == "стройное"

    async def test_update_profile_male(self, client, db_session):
        """Обновление мужского профиля."""
        from schemas.user_profile import MaleProfileUpdate

        user = await create_test_user(client, "update_male@example.com", gender="male")
        await verify_user_by_email("update_male@example.com")

        profile_data = MaleProfileUpdate(
            first_name="Александр",
            age=30,
            height=185,
            city="СПБ",
            about_self="Люблю спорт",
            relationship_goal="брак",
            about_children="в будущем",
            about_pets="люблю собак",
            attracted_to="доброта и честность",
            dealbreakers_text="ложь и лицемерие",
            men_weekends="спорт, путешествия",
            men_travel_style="активный, горы",
            men_cultural_taste="музеи, театры",
            spirituality="агностик",
            communication_limits="звонки",
            privacy_preference="только друзьям",
            social_net_links={"telegram": "@alex"},
            profession="программист",
            focused_on="саморазвитие",
            lifestyle_format="регулярный",
            other_location="МСК",
            future_locations=["СПБ"],
            languages=["русский"],
        )

        profile = await profile_crud.update_profile(
            db_session, user["user_id"], "male", profile_data
        )

        assert profile is not None
        assert profile.first_name == "Александр"
        assert profile.age == 30
        assert profile.city == "СПБ"
        assert profile.men_weekends == "спорт, путешествия"

    async def test_update_profile_with_photos(self, client, db_session):
        """Обновление профиля с фото."""
        from schemas.user_profile import FemaleProfileUpdate

        user = await create_test_user(client, "profile_photos@example.com", gender="female")
        await verify_user_by_email("profile_photos@example.com")

        profile_data = FemaleProfileUpdate(
            first_name="Елена",
            age=25,
            height=170,
            city="Москва",
            about_self="О себе",
            relationship_goal="отношения",
            about_children="пока нет",
            about_pets="люблю",
            attracted_to="ум и юмор",
            dealbreakers_text="курения",
            hair_color="блондинка",
            body_type="стройное",
            women_weekends=["природа"],
            women_travel_style=["активный"],
            love_languages_receive=["качество времени"],
            love_languages_express=["подарки"],
            social_net_links={"instagram": "@elena"},
            profession="дизайнер",
            focused_on="карьера",
            lifestyle_format="гибридный",
            other_location="СПБ",
            future_locations=["Москва"],
            languages=["русский"],
        )

        profile = await profile_crud.update_profile(
            db_session, user["user_id"], "female", profile_data
        )

        assert profile is not None
        assert profile.first_name == "Елена"

    async def test_get_profile_photos_empty(self, client, db_session):
        """Получение пустого списка фото."""
        user = await create_test_user(client, "empty_photos@example.com", gender="female")
        await verify_user_by_email("empty_photos@example.com")

        profile = await profile_crud.get_or_create_profile(db_session, user["user_id"])
        photos = await profile_crud.get_profile_photos(db_session, profile.id)

        assert photos == []

    async def test_add_profile_photo(self, client, db_session):
        """Добавление фото в профиль."""
        user = await create_test_user(client, "add_photo@example.com", gender="female")
        await verify_user_by_email("add_photo@example.com")

        profile = await profile_crud.get_or_create_profile(db_session, user["user_id"])

        photo = await profile_crud.add_profile_photo(
            db_session,
            user_profile_id=profile.id,
            url="https://example.com/new_photo.jpg",
            photo_type="casual",
            sort_order=0,
            is_primary=True,
        )

        assert photo is not None
        assert photo.url == "https://example.com/new_photo.jpg"
        assert photo.photo_type == "casual"
        assert photo.is_primary is True

    async def test_add_profile_photo_primary_removes_others(self, client, db_session):
        """Установка фото основным снимает флаг с других фото."""
        user = await create_test_user(client, "primary_photo@example.com", gender="female")
        await verify_user_by_email("primary_photo@example.com")

        profile = await profile_crud.get_or_create_profile(db_session, user["user_id"])

        photo1 = await profile_crud.add_profile_photo(
            db_session, profile.id, "https://example.com/photo1.jpg", "close_up", 0, True
        )
        photo2 = await profile_crud.add_profile_photo(
            db_session, profile.id, "https://example.com/photo2.jpg", "full_body", 1, True
        )

        await db_session.refresh(photo1)
        await db_session.refresh(photo2)

        assert photo1.is_primary is False
        assert photo2.is_primary is True

    async def test_delete_profile_photo(self, client, db_session):
        """Удаление фото из профиля."""
        user = await create_test_user(client, "delete_photo@example.com", gender="female")
        await verify_user_by_email("delete_photo@example.com")

        profile = await profile_crud.get_or_create_profile(db_session, user["user_id"])

        photo = await profile_crud.add_profile_photo(
            db_session, profile.id, "https://example.com/to_delete.jpg", "casual", 0, True
        )

        result = await profile_crud.delete_profile_photo(db_session, user["user_id"], photo.id)

        assert result is True

        photos = await profile_crud.get_profile_photos(db_session, profile.id)
        assert len(photos) == 0

    async def test_update_photo_visibility(self, client, db_session):
        """Переключение видимости фото."""
        user = await create_test_user(client, "visibility@example.com", gender="male")
        await verify_user_by_email("visibility@example.com")

        profile = await profile_crud.update_photo_visibility(db_session, user["user_id"], True)

        assert profile.is_photos_public is True

        profile = await profile_crud.update_photo_visibility(db_session, user["user_id"], False)

        assert profile.is_photos_public is False

    async def test_update_male_approval_status(self, client, db_session):
        """Обновление статуса апрува мужчины."""
        user = await create_test_user(client, "approval_status@example.com", gender="male")
        await verify_user_by_email("approval_status@example.com")
        token = await login_user(client, "approval_status@example.com", user["password"])
        await create_full_profile(client, token, gender="male")

        profile = await profile_crud.update_male_approval_status(
            db_session, user["user_id"], "approved", "Профиль одобрен", admin_id=1
        )

        assert profile is not None
        assert profile.male_approval_status == "approved"
        assert profile.male_approval_comment == "Профиль одобрен"
        assert profile.male_approved_by == 1
        assert profile.male_approved_at is not None

    async def test_update_male_approval_status_not_found(self, db_session):
        """Обновление статуса для несуществующего пользователя."""
        profile = await profile_crud.update_male_approval_status(
            db_session, 99999, "approved", "комментарий"
        )

        assert profile is None

    async def test_calculate_completion_female_incomplete(self, client, db_session):
        """Расчет заполненности женского профиля (неполный)."""
        user = await create_test_user(client, "incomplete_female@example.com", gender="female")
        await verify_user_by_email("incomplete_female@example.com")

        profile = await profile_crud.get_or_create_profile(db_session, user["user_id"])

        is_complete = profile_crud._calculate_completion(profile, "female", has_photos=False)

        assert is_complete is False

    async def test_calculate_completion_male_incomplete(self, client, db_session):
        """Расчет заполненности мужского профиля (неполный)."""
        user = await create_test_user(client, "incomplete_male@example.com", gender="male")
        await verify_user_by_email("incomplete_male@example.com")

        profile = await profile_crud.get_or_create_profile(db_session, user["user_id"])

        is_complete = profile_crud._calculate_completion(profile, "male", has_photos=False)

        assert is_complete is False

    async def test_calculate_percentage_female(self, client, db_session):
        """Расчет процента заполнения женского профиля."""
        from schemas.user_profile import FemaleProfileUpdate

        user = await create_test_user(client, "percent_female@example.com", gender="female")
        await verify_user_by_email("percent_female@example.com")

        profile_data = FemaleProfileUpdate(
            first_name="Мария",
            age=25,
            height=170,
            city="Москва",
            about_self="О себе",
            relationship_goal="отношения",
            about_children="пока нет",
            about_pets="люблю",
            attracted_to="ум и юмор",
            dealbreakers_text="курения",
            hair_color="блондинка",
            body_type="стройное",
            women_weekends=["природа"],
            women_travel_style=["активный"],
            love_languages_receive=["качество времени"],
            love_languages_express=["подарки"],
            social_net_links={"instagram": "@maria"},
            profession="дизайнер",
            focused_on="карьера",
            lifestyle_format="гибридный",
            other_location="СПБ",
            future_locations=["Москва"],
            languages=["русский"],
        )

        profile = await profile_crud.update_profile(
            db_session, user["user_id"], "female", profile_data
        )

        assert profile.completion_percentage < 100
