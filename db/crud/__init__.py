# db/crud/__init__.py
"""
Единая точка входа для всех CRUD операций.
Импортируем все функции из auth.py и users.py
"""

# Из auth.py
from db.crud.auth import (
    authenticate_user_by_login,
    check_unique_fields,
    create_user,
    get_user_by_email,
    get_user_by_login,
    get_user_by_phone,
    get_user_by_telegram_id,
    get_user_by_username,
)
from db.crud.auth import update_last_seen as auth_update_last_seen

# Из call_slot.py
from db.crud.call_slot import (
    book_slot,
    check_slot_exists,
    complete_slot,
    create_slot,
    delete_slot,
    get_available_slots,
    get_user_booking,
)

# Из users.py
from db.crud.users import (
    activate_user,
    can_see_male_photos,
    change_password_db,
    complete_persona_verification,
    deactivate_user,
    get_user_by_id,
    get_users_for_moderation,
    get_verified_females,
    get_verified_males,
    soft_delete_user,
    start_persona_verification_db,
)
from db.crud.users import update_last_seen as users_update_last_seen
from db.crud.users import update_user, verify_user_manually

# Реэкспортируем всё
__all__ = [
    # auth
    "get_user_by_email",
    "get_user_by_username",
    "get_user_by_phone",
    "get_user_by_telegram_id",
    "get_user_by_login",
    "authenticate_user_by_login",
    "check_unique_fields",
    "create_user",
    "auth_update_last_seen",
    # users
    "get_user_by_id",
    "update_user",
    "users_update_last_seen",
    "change_password_db",
    "activate_user",
    "deactivate_user",
    "soft_delete_user",
    "get_users_for_moderation",
    "verify_user_manually",
    "start_persona_verification_db",
    "complete_persona_verification",
    "get_verified_females",
    "get_verified_males",
    "can_see_male_photos",
    # call_slot
    "get_available_slots",
    "get_user_booking",
    "book_slot",
    "create_slot",
    "delete_slot",
    "complete_slot",
    "check_slot_exists",
]

# Для обратной совместимости: если кто-то импортирует update_last_seen, используем users версию
update_last_seen = users_update_last_seen
