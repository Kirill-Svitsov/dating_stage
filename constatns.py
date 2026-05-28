from enum import Enum

VERIFICATION_CODE_TTL = 60 * 60  # 1 час
RESEND_TIMEOUT = 60  # 1 минутa между повторными отправками
MAX_EMAILS_PER_DAY = 40  # Лимит отправок в день
VERIFICATION_CODE_LENGTH = 6  # 6-значный код
PASSWORD_RESET_CODE_TTL = 900


# Типизация Ошибок
class ErrorCode(str, Enum):
    """Коды ошибок API"""

    # Auth errors
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    ACCOUNT_NOT_ACTIVATED = "ACCOUNT_NOT_ACTIVATED"
    ACCOUNT_BANNED = "ACCOUNT_BANNED"
    EMAIL_NOT_VERIFIED = "EMAIL_NOT_VERIFIED"
    # Password errors
    WEAK_PASSWORD = "WEAK_PASSWORD"
    PASSWORD_MISMATCH = "PASSWORD_MISMATCH"
    INVALID_OLD_PASSWORD = "INVALID_OLD_PASSWORD"
    # Rate limiting
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    # Validation
    EMAIL_ALREADY_EXISTS = "EMAIL_ALREADY_EXISTS"
    PHONE_ALREADY_EXISTS = "PHONE_ALREADY_EXISTS"
    USERNAME_ALREADY_EXISTS = "USERNAME_ALREADY_EXISTS"
    # Verification
    INVALID_VERIFICATION_CODE = "INVALID_VERIFICATION_CODE"
    CODE_EXPIRED = "CODE_EXPIRED"
    ALREADY_VERIFIED = "ALREADY_VERIFIED"
    # Profile
    PROFILE_INCOMPLETE = "PROFILE_INCOMPLETE"
    VERIFICATION_REQUIRED = "VERIFICATION_REQUIRED"
    # Other
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNKNOWN_ERROR = "UNKNOWN_ERROR"
    NOT_FOUND = "NOT_FOUND"
    FORBIDDEN = "FORBIDDEN"
    UNAUTHORIZED = "UNAUTHORIZED"
    ALREADY_UNLOCKED = "ALREADY_UNLOCKED"
    PHOTOS_REQUIRED = "PHOTOS_REQUIRED"
    USER_NOT_VERIFIED = "USER_NOT_VERIFIED"
    EXTERNAL_SERVICE_ERROR = "EXTERNAL_SERVICE_ERROR"
    FILE_UPLOAD_ERROR = "FILE_UPLOAD_ERROR"
    MATCH_EXPIRED = "MATCH_EXPIRED"
    INVALID_MATCH_STATUS = "INVALID_MATCH_STATUS"


ALLOWED_LOVE_LANGUAGES = [
    "words",
    "time",
    "gifts",
    "help",
    "touch",
    "слова",
    "время",
    "подарки",
    "помощь",
    "прикосновения",
]
HALF_HOUR = 30
MALE_REQUIRED_FIELDS = [
    {"field": "first_name", "label": "Имя", "type": "string"},
    {"field": "age", "label": "Возраст", "type": "integer"},
    {"field": "height", "label": "Рост", "type": "integer"},
    {"field": "city", "label": "Город", "type": "string"},
    {"field": "other_location", "label": "Другое местоположение", "type": "string"},
    {"field": "future_locations", "label": "Города для переезда", "type": "list"},
    {"field": "languages", "label": "Языки", "type": "list"},
    {"field": "profession", "label": "Профессия", "type": "string"},
    {"field": "focused_on", "label": "На чём фокус", "type": "string"},
    {"field": "lifestyle_format", "label": "Формат жизни", "type": "string"},
    {"field": "relationship_goal", "label": "Цель знакомства", "type": "string"},
    {"field": "about_children", "label": "Отношение к детям", "type": "string"},
    {"field": "about_pets", "label": "Отношение к питомцам", "type": "string"},
    {"field": "voice_message_url", "label": "Голосовое сообщение", "type": "url"},
    {"field": "attracted_to", "label": "Что привлекает", "type": "string"},
    {"field": "dealbreakers_text", "label": "Что не подходит", "type": "string"},
    {"field": "partner_profession_pref", "label": "Профессия партнёра", "type": "string"},
    {"field": "men_weekends", "label": "Как провожу выходные", "type": "string"},
    {"field": "men_travel_style", "label": "Стиль путешествий", "type": "string"},
    {"field": "men_cultural_taste", "label": "Культурные предпочтения", "type": "string"},
    {"field": "spirituality", "label": "Духовность", "type": "string"},
    {"field": "communication_limits", "label": "Границы общения", "type": "string"},
    {"field": "privacy_preference", "label": "Предпочтения приватности", "type": "string"},
    {"field": "love_languages_receive", "label": "Языки любви (получать)", "type": "list"},
    {"field": "love_languages_express", "label": "Языки любви (выражать)", "type": "list"},
    {"field": "social_net_links", "label": "Социальные сети", "type": "dict"},
    {"field": "photos", "label": "Фото профиля", "type": "list", "min_count": 1},
]
FEMALE_REQUIRED_FIELDS = [
    {"field": "first_name", "label": "Имя", "type": "string"},
    {"field": "age", "label": "Возраст", "type": "integer"},
    {"field": "height", "label": "Рост", "type": "integer"},
    {"field": "hair_color", "label": "Цвет волос", "type": "string"},
    {"field": "body_type", "label": "Телосложение", "type": "string"},
    {"field": "city", "label": "Город", "type": "string"},
    {"field": "other_location", "label": "Другое местоположение", "type": "string"},
    {"field": "future_locations", "label": "Города для переезда", "type": "list"},
    {"field": "languages", "label": "Языки", "type": "list"},
    {"field": "profession", "label": "Профессия", "type": "string"},
    {"field": "focused_on", "label": "На чём фокус", "type": "string"},
    {"field": "lifestyle_format", "label": "Формат жизни", "type": "string"},
    {"field": "women_weekends", "label": "Чем занимаюсь в выходные", "type": "list"},
    {"field": "women_travel_style", "label": "Стиль путешествий", "type": "list"},
    {"field": "about_self", "label": "О себе", "type": "string"},
    {"field": "relationship_goal", "label": "Цель знакомства", "type": "string"},
    {"field": "about_children", "label": "Отношение к детям", "type": "string"},
    {"field": "about_pets", "label": "Отношение к питомцам", "type": "string"},
    {"field": "voice_message_url", "label": "Голосовое сообщение", "type": "url"},
    {"field": "attracted_to", "label": "Что привлекает", "type": "string"},
    {"field": "dealbreakers_text", "label": "Что не подходит", "type": "string"},
    {"field": "love_languages_receive", "label": "Языки любви (получать)", "type": "list"},
    {"field": "love_languages_express", "label": "Языки любви (выражать)", "type": "list"},
    {"field": "social_net_links", "label": "Социальные сети", "type": "dict"},
    {"field": "photos", "label": "Фото профиля", "type": "list", "min_count": 2},
]
