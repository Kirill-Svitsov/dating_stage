"""Константы для тестов"""

TEST_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@dating_postgres:5432/dating_db_test"
HTTP_OK = 200
HTTP_CREATED = 201
HTTP_BAD_REQUEST = 400
HTTP_UNAUTHORIZED = 401
HTTP_FORBIDDEN = 403
HTTP_NOT_FOUND = 404
HTTP_TOO_MANY_REQUESTS = 429
TEST_PASSWORD = "Test123!"
TEST_WEAK_PASSWORD = "123"
TEST_PHONE = "+79991234567"
TEST_PHONE_2 = "+79991112233"
FEMALE_PROFILE_DATA = {
    "first_name": "Анна",
    "age": 25,
    "height": 165,
    "hair_color": "блондинка",
    "body_type": "стройное",
    "city": "Москва",
    "other_location": "СПб",
    "future_locations": ["Сочи", "Калининград"],
    "languages": ["Русский", "English"],
    "profession": "Дизайнер",
    "focused_on": "Карьера",
    "lifestyle_format": "Активный",
    "women_weekends": ["природа", "театр", "друзья"],
    "women_travel_style": ["отель", "европа"],
    "about_self": "Люблю жизнь и новые впечатления",
    "relationship_goal": "серьезные отношения",
    "about_children": "хочу детей",
    "about_pets": "люблю кошек",
    "voice_message_url": None,
    "attracted_to": "Ум, чувство юмора, забота",
    "dealbreakers_text": "Курение, агрессия, ложь",
    "love_languages_receive": ["время", "слова", "подарки"],
    "love_languages_express": ["помощь", "прикосновения"],
    "social_net_links": {"telegram": "@anna", "instagram": "anna_style"},
}
MALE_PROFILE_DATA = {
    "first_name": "Александр",
    "age": 30,
    "height": 180,
    "city": "Москва",
    "other_location": "СПб",
    "future_locations": ["Сочи", "Калининград"],
    "languages": ["Русский", "English"],
    "profession": "Программист",
    "focused_on": "Бизнес",
    "lifestyle_format": "Активный",
    "about_self": "Люблю спорт и путешествия",
    "relationship_goal": "хочу семью",
    "voice_message_url": None,
    "attracted_to": "Доброта, честность, оптимизм",
    "dealbreakers_text": "Ложь, неуважение, жадность",
    "partner_profession_pref": "Творческая профессия",
    "men_weekends": "Люблю проводить время на природе",
    "men_travel_style": "Экспедиции и приключения",
    "men_cultural_taste": "Люблю театр и джаз",
    "spirituality": "Агностик",
    "communication_limits": "Уважение личных границ",
    "privacy_preference": "Открыт к фото",
    "love_languages_receive": ["время", "слова"],
    "love_languages_express": ["помощь", "подарки"],
    "about_children": "хочу детей",
    "about_pets": "люблю собак",
    "social_net_links": {"telegram": "@alex"},
}
AUTH_REGISTER = "/api/v1/auth/register"
AUTH_LOGIN = "/api/v1/auth/login"
AUTH_LOGOUT = "/api/v1/auth/logout"
AUTH_VERIFY_EMAIL = "/api/v1/auth/verify/email"
AUTH_RESEND_CODE = "/api/v1/auth/verify/email/resend"
USERS_ME = "/api/v1/users/me"
USERS_ME_PROFILE = "/api/v1/users/me/profile"
USERS_ME_PROFILE_FULL = "/api/v1/users/me/profile/full"
USERS_ME_MISSING_FIELDS = "/api/v1/users/me/profile/missing-fields"
USERS_PUBLIC_PROFILE = "/api/v1/users/{user_id}/profile"
FEED = "/api/v1/feed"
FEED_ARCHIVE = "/api/v1/feed/archive"
MATCHES_RESPOND = "/api/v1/matches/respond/{user_id}"
MATCHES_INCOMING = "/api/v1/matches/incoming"
MATCHES_ACCEPT = "/api/v1/matches/{match_id}/accept"
MATCHES_REJECT = "/api/v1/matches/{match_id}/reject"
CHATS = "/api/v1/chats"
CHATS_MESSAGES = "/api/v1/chats/{chat_id}/messages"
TEST_PHOTOS = [
    "https://picsum.photos/200/300?random=1",
    "https://picsum.photos/200/300?random=2",
]
CHATS_LIST = "/api/v1/chats/"
CHAT_MESSAGES = "/api/v1/chats/{chat_id}/messages"
