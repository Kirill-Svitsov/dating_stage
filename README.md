# Dating App API

Backend для dating приложения. Проект реализует систему знакомств с асимметричной логикой, где женщины получают
дозированную ленту мужчин, а мужчины получают входящие отклики. Система поддерживает регистрацию, подтверждение email,
профиль пользователя, чат, обмен медиа, AI-скоринг матчей, платежи через Robokassa и верификацию через Persona.

# Содержание

* [Описание проекта](#описание-проекта)
* [Архитектура](#архитектура)
* [Стек технологий](#стек-технологий)
* [Структура проекта](#структура-проекта)
* [User Flow](#user-flow)
* [Интеграции](#интеграции)
* [API](#api)
* [WebSocket](#websocket)
* [Конфигурация](#конфигурация)
* [Ответы ошибок](#коды-ошибок-api)
* [Запуск](#запуск)
* [Тестирование](#тестирование)

# Описание проекта

Сервис знакомств построен на FastAPI и ориентирован на следующие ключевые сценарии:

* Женская лента, которая возвращает ограниченное количество мужчин.
* Мужская панель входящих откликов и AI-отбор.
* Механика матчей, когда взаимный интерес открывает чат.
* Разделение доступа к фотографиям и приватности.
* Поддержка медиа-сообщений (изображения, аудио, видео, файлы).
* Поддержка платного приоритета мэтча и подписок.
* Верификация пользователей через внешние сервисы.

# Архитектура

Проект разделен на несколько слоев:

* `api/` — HTTP-эндпоинты FastAPI.
* `services/` — вспомогательные сервисы: JWT, Robokassa, Persona, WebSocket.
* `db/crud/` — операции с базой данных.
* `models/` — SQLAlchemy ORM-модели.
* `schemas/` — Pydantic-схемы запросов и ответов.
* `tasks/` — фоновые задачи Celery.
* `uploads/` — локальное хранение медиа-файлов.
* `core/` — логирование, безопасность и утилиты.

# Стек технологий

* Python 3.12+
* FastAPI
* Uvicorn
* SQLAlchemy async
* PostgreSQL
* Alembic
* Redis
* Celery
* WebSocket
* httpx
* python-jose
* Pillow
* aiofiles

# Структура проекта

```
api/            - HTTP API
core/           - базовые утилиты
config.py       - конфигурация приложения
db/             - база данных и CRUD
models/         - ORM-модели
schemas/        - Pydantic-схемы
services/       - бизнес-логика и внешние интеграции
tasks/          - фоновые Celery-задачи
uploads/        - локальное хранилище файлов
migrations/     - Alembic миграции
tests/          - тесты
main.py         - точка входа приложения
```

# User Flow

## Регистрация и подтверждение email

1. Пользователь регистрируется через `POST /api/v1/auth/register`.
2. Сервис создает пользователя и отправляет код подтверждения на email.
3. Пользователь подтверждает email через `POST /api/v1/auth/verify/email`.
4. После подтверждения пользователь может логиниться и работать с профилем.

## Онбординг (пошаговое заполнение анкеты)

Анкета заполняется пошагово. Данные каждого шага сохраняются в Redis на 7 дней, после завершения всех шагов профиль
сохраняется в базу данных.

### Последовательность шагов

**Для мужчин (9 шагов):**

1. `photo_selection` — выбор 1 из 4 фото (для AI датасета)
2. `my_photos` — загрузка своих фото (до 10 шт)
3. `basic_info` — имя, возраст, рост, геолокация
4. `about_self` — профессия, цели, образ жизни, выходные
5. `culture_travel_goals` — культурные предпочтения, путешествия, цель знакомства
6. `looking_for_privacy` — кого ищу, приватность
7. `family_spirituality` — дети, питомцы, духовность
8. `additional_social` — дополнительные ограничения, соцсети
9. `voice` — голосовое сообщение

**Для женщин (8 шагов):**

1. `my_photos` — загрузка фото (минимум 2)
2. `basic_info` — имя, возраст, рост, цвет волос, телосложение
3. `location_career` — геолокация, языки, профессия
4. `lifestyle` — формат жизни, выходные, путешествия
5. `about_goals` — о себе, цель знакомства, дети, язык любви
6. `details_pets` — что привлекает/не подходит, питомцы
7. `social` — социальные сети
8. `voice` — голосовое сообщение

### Эндпоинты онбординга

#### Получить статус онбординга

GET /api/v1/users/me/onboarding/status

```
{
  "total_steps": 9,
  "completed_steps": 3,
  "is_complete": false,
  "current_step": "about_self",
  "current_step_number": 4,
  "completed_step_keys": ["photo_selection", "my_photos", "basic_info"]
}
```

#### Получить данные шага

GET /api/v1/users/me/onboarding/step/{step_key}
Ответ:

```
{
  "step_key": "basic_info",
  "step_number": 3,
  "total_steps": 9,
  "data": {
    "first_name": "Александр",
    "age": 32,
    "height": 180,
    "city": "Москва"
  },
  "is_completed": true,
  "next_step": "about_self",
  "prev_step": "my_photos"
}
```

#### Сохранить шаг

#### Примеры в последовательности для мужчин:

1) photo_selection
   POST /api/v1/users/me/onboarding/step/photo_selection
   Content-Type: application/json

```
{
  "step_key": "photo_selection",
  "data": {
    "selected_photo_id": "550e8400-e29b-41d4-a716-446655440000"
  }
}
```

2) my_photos
   POST /api/v1/users/me/onboarding/step/my_photos
   Content-Type: application/json

```
{
  "step_key": "my_photos",
  "data": {
    "photos": [
      {"url": "/uploads/images/photo1.jpg", "photo_type": "close_up", "is_hidden": false, "sort_order": 0},
      {"url": "/uploads/images/photo2.jpg", "photo_type": "full_body", "is_hidden": true, "sort_order": 1}
    ]
  }
}
```

3) basic_info
   POST /api/v1/users/me/onboarding/step/basic_info
   Content-Type: application/json

```
{
  "step_key": "basic_info",
  "data": {
    "first_name": "Александр",
    "age": 32,
    "height": 180,
    "city": "Москва",
    "other_location": "Санкт-Петербург",
    "future_locations": ["Сочи", "Калининград"],
    "languages": ["English", "Spanish"]
  }
}
```

4) about_self
   POST /api/v1/users/me/onboarding/step/about_self
   Content-Type: application/json

```
{
  "step_key": "about_self",
  "data": {
    "profession": "Владелец IT-компании",
    "focused_on": "Развитие бизнеса и путешествия",
    "lifestyle_format": "Активный, много работаю, но нахожу время для хобби",
    "men_weekends": "Люблю проводить время на природе",
    "about_self": "Я увлечённый своей работой человек"
  }
}
```

5) culture_travel_goals
   POST /api/v1/users/me/onboarding/step/culture_travel_goals
   Content-Type: application/json

```
{
  "step_key": "culture_travel_goals",
  "data": {
    "men_cultural_taste": "Обожаю театр и джаз",
    "men_travel_style": "Люблю экспедиции и активный отдых",
    "relationship_goal": "Хочу семью"
  }
}
```

6) looking_for_privacy
   POST /api/v1/users/me/onboarding/step/looking_for_privacy
   Content-Type: application/json

```
{
  "step_key": "looking_for_privacy",
  "data": {
    "attracted_to": "Брюнетки, рост от 165",
    "partner_profession_pref": "Творческая профессия",
    "dealbreakers_text": "Курение, агрессия",
    "privacy_preference": "Другое"
  }
}
```

7) family_spirituality
   POST /api/v1/users/me/onboarding/step/family_spirituality
   Content-Type: application/json

```
{
  "step_key": "family_spirituality",
  "data": {
    "about_children": "Хочу детей",
    "about_pets": "Люблю собак",
    "spirituality": "Агностик"
  }
}
```

8) additional_social
   POST /api/v1/users/me/onboarding/step/additional_social
   Content-Type: application/json

```
{
  "step_key": "additional_social",
  "data": {
    "communication_limits": "Уважение личных границ",
    "social_net_links": {"telegram": "@alex", "instagram": "alex_official"}
  }
}
```

9) voice
   POST /api/v1/users/me/onboarding/step/voice
   Content-Type: application/json

```
{
  "step_key": "voice",
  "data": {
    "voice_message_url": "/uploads/voice/intro.ogg"
  }
}
```

Ответ при сохранении шага (не последнего):

```
{
  "message": "Шаг 'basic_info' сохранён",
  "step_key": "basic_info",
  "step_number": 3,
  "next_step": "about_self",
  "is_last_step": false,
  "onboarding_complete": false
}
```

Ответ при сохранении последнего шага (автоматическое завершение):

```
{
  "message": "Шаг 'voice' сохранён, онбординг завершён",
  "step_key": "voice",
  "step_number": 9,
  "next_step": null,
  "is_last_step": true,
  "onboarding_complete": true,
  "profile_id": 7
}
```

#### Примеры в последовательности для женщин:

1) my_photos
   POST /api/v1/users/me/onboarding/step/my_photos
   Content-Type: application/json

```
{
  "step_key": "my_photos",
  "data": {
    "photos": [
      {"url": "/uploads/images/photo1.jpg", "photo_type": "close_up", "is_hidden": false, "sort_order": 0},
      {"url": "/uploads/images/photo2.jpg", "photo_type": "full_body", "is_hidden": false, "sort_order": 1}
    ]
  }
}
```

2) basic_info
   POST /api/v1/users/me/onboarding/step/basic_info
   Content-Type: application/json

```
{
  "step_key": "basic_info",
  "data": {
    "first_name": "Анна",
    "age": 28,
    "height": 165,
    "hair_color": "брюнетка",
    "body_type": "стройное"
  }
}
```

3) location_career
   POST /api/v1/users/me/onboarding/step/location_career
   Content-Type: application/json

```
{
  "step_key": "location_career",
  "data": {
    "city": "Москва",
    "other_location": "Санкт-Петербург",
    "future_locations": ["Сочи", "Калининград"],
    "languages": ["English", "French"],
    "profession": "Маркетолог",
    "focused_on": "Развитие в digital-направлении"
  }
}
```

4) lifestyle
   POST /api/v1/users/me/onboarding/step/lifestyle
   Content-Type: application/json

```
{
  "step_key": "lifestyle",
  "data": {
    "lifestyle_format": "Большой город",
    "women_weekends": ["природа", "театр", "друзья"],
    "women_travel_style": ["отель", "европа"]
  }
}
```

5) about_goals
   POST /api/v1/users/me/onboarding/step/about_goals
   Content-Type: application/json

```
{
  "step_key": "about_goals",
  "data": {
    "about_self": "Люблю путешествия, искусство и уютные вечера с книгой",
    "relationship_goal": "Долгие отношения",
    "about_children": "Хочу детей",
    "love_languages_receive": ["время", "слова"],
    "love_languages_express": ["подарки", "помощь"]
  }
}
```

6) details_pets
   POST /api/v1/users/me/onboarding/step/details_pets
   Content-Type: application/json

```
{
  "step_key": "details_pets",
  "data": {
    "attracted_to": "Чувство юмора, уверенность, забота",
    "dealbreakers_text": "Грубость, ложь, неуважение",
    "about_pets": "Люблю кошек, есть шотландская вислоухая"
  }
}
```

7) social
   POST /api/v1/users/me/onboarding/step/social
   Content-Type: application/json

```
{
  "step_key": "social",
  "data": {
    "social_net_links": {
      "telegram": "@anna",
      "instagram": "anna_style"
    }
  }
}
```

8) voice
   POST /api/v1/users/me/onboarding/step/voice
   Content-Type: application/json

```
{
  "step_key": "voice",
  "data": {
    "voice_message_url": "/uploads/voice/anna_intro.ogg"
  }
}
```

**Важно:** Все поля анкеты являются обязательными для заполнения. Пропустить шаг невозможно.

**Загрузка фото в онбординге:**

1. Сначала загрузите фото через `POST /api/v1/uploads/profile/image`
2. Получите полный URL из ответа (`file_url`)
3. Отправьте этот URL в шаге `my_photos`
   **Пример ответа при загрузке фото:**

```
{
  "file_id": "550e8400-e29b-41d4-a716-446655440000",
  "file_url": "https://api.lovehack.club/uploads/profiles/123/images/photo.jpg",
  "thumbnail_url": "https://api.lovehack.club/uploads/profiles/123/thumbnails/photo_thumb.jpg"
}
```

## Скрытие анкеты

Пользователь может самостоятельно скрыть свою анкету из ленты:

| Метод | Эндпоинт                        | Описание        |
|-------|---------------------------------|-----------------|
| POST  | `/api/v1/users/me/profile/hide` | Скрыть анкету   |
| POST  | `/api/v1/users/me/profile/show` | Показать анкету |

**Пример ответа:**

```
{
  "message": "Анкета скрыта",
  "is_hidden": true
}
```

## Женский поток

1. Женщина запрашивает ленту мужчин через `GET /api/v1/feed`.
2. Сервис возвращает дневную дозу мужчин с ограниченным количеством профилей.
3. Женщина отправляет отклик через `POST /api/v1/matches/respond/{user_id}`.
4. Если мужчина уже проявил интерес, создается чат.
5. AI-скоринг запускается в фоне и оценивает соответствие.

## Мужской поток

1. Мужчина просматривает входящие отклики через `GET /api/v1/matches/incoming`.
2. Он может принять `POST /api/v1/matches/{match_id}/accept` или отклонить `POST /api/v1/matches/{match_id}/reject`.
3. Принятие создает чат.
4. Отклоненные AI-матчи доступны в `GET /api/v1/matches/rejected`.

## Сценарий матча и чата

* Матч создается, когда девушка откликается на мужчину.
* После принятия или взаимного интереса статуса становится `accepted`.
* Чат создается и отображается в `/api/v1/chats`.
* В чате поддерживаются текст, медиа и отметки прочтения.
* Мужчина может открыть свои фото для конкретной девушки через `POST /api/v1/chats/{chat_id}/unlock-photos`.

## Платежи и монетизация

* Создание платежа осуществляется через `POST /api/v1/payments/robokassa/create`.
* Robokassa отправляет callback на `/api/v1/payments/robokassa/callback`.
* После подтверждения оплаты активируется подписка или повышение приоритета мэтча.

## Верификация через Persona для женщин

* Верификация запускается через `GET /api/v1/users/persona/start`.
* Сервис создает inquiry в Persona API и генерирует one-time link.
* Persona отправляет webhook на `POST /api/v1/users/persona/webhook`.
* Статус верификации можно получить через `GET /api/v1/users/persona/status`.

## Жалобы на пользователей (Reports)

Система позволяет пользователям жаловаться на других пользователей при нарушении правил.
Администраторы могут просматривать жалобы и принимать решения: отклонить жалобу или заблокировать пользователя.

### Эндпоинты для пользователей

#### Пожаловаться на пользователя

```
POST /api/v1/users/{user_id}/report
```

```
{
  "reason": "Грубит в чате и спамит"
}
```

Поле reason опционально, но рекомендуется указывать причину жалобы.
Пример ответа (201 Created):

```
{
  "id": 1,
  "reporter_id": 2,
  "reporter_name": "Анна",
  "reporter_email": "anna@example.com",
  "reported_user_id": 6,
  "reported_user_name": "Александр",
  "reason": "Грубит в чате и спамит",
  "status": "pending",
  "created_at": "2026-05-26T09:08:55.010573Z",
  "resolved_at": null,
  "resolved_by": null,
  "resolver_name": null,
  "resolution_comment": null
}
```

Нельзя пожаловаться на самого себя.
Нельзя отправить повторную жалобу на того же пользователя, пока предыдущая не обработана

Статус жалобы: pending — ожидает рассмотрения

### Эндпоинты для администратора

#### Получить список всех жалоб

```
GET /api/v1/admin/reports
```

**Параметры фильтрации:**

| Параметр           | Значения                                     | Описание                                          |
|--------------------|----------------------------------------------|---------------------------------------------------|
| `status`           | `pending`, `resolved_reject`, `resolved_ban` | Фильтр по статусу жалобы                          |
| `reported_user_id` | число                                        | Фильтр по ID пользователя, на которого жаловались |
| `skip`             | число (default: 0)                           | Сколько пропустить (пагинация)                    |
| `limit`            | число, max 100 (default: 50)                 | Сколько вернуть                                   |

Пример запроса:

```
GET /api/v1/admin/reports?status=pending&limit=20
```

Пример ответа:

```
{
  "items": [
    {
      "id": 1,
      "reporter_id": 2,
      "reporter_name": "Анна",
      "reporter_email": "anna@example.com",
      "reported_user_id": 6,
      "reported_user_name": "Александр",
      "reason": "Грубит в чате и спамит",
      "status": "pending",
      "created_at": "2026-05-26T09:08:55.010573Z",
      "resolved_at": null,
      "resolved_by": null,
      "resolver_name": null,
      "resolution_comment": null
    }
  ],
  "total": 1,
  "skip": 0,
  "limit": 20,
  "has_more": false
}
```

#### Получить жалобы на конкретного пользователя

```
GET /api/v1/admin/users/{user_id}/reports
```

Пример ответа:

```
{
  "user_id": 6,
  "user_name": "Александр",
  "summary": {
    "pending": 1,
    "resolved_reject": 0,
    "resolved_ban": 0,
    "total": 1
  },
  "reports": [
    {
      "id": 1,
      "reporter_id": 2,
      "reporter_name": "Анна",
      "reporter_email": "anna@example.com",
      "reported_user_id": 6,
      "reported_user_name": "Александр",
      "reason": "Грубит в чате и спамит",
      "status": "pending",
      "created_at": "2026-05-26T09:08:55.010573Z",
      "resolved_at": null,
      "resolved_by": null,
      "resolver_name": null,
      "resolution_comment": null
    }
  ],
  "total": 1,
  "has_more": false
}
```

Поле summary показывает сводку по всем жалобам пользователя:

    pending — ожидающие рассмотрения

    resolved_reject — отклонённые (жалоба не подтвердилась)

    resolved_ban — подтверждённые (пользователь забанен)

    total — общее количество

#### Разрешить жалобу

```
POST /api/v1/admin/reports/{report_id}/resolve
```

**Параметры запроса:**

| Параметр  | Значения             | Описание                                                                 |
|-----------|----------------------|--------------------------------------------------------------------------|
| `action`  | `reject` или `ban`   | `reject` — отклонить жалобу, `ban` — подтвердить и забанить пользователя |
| `comment` | строка (опционально) | Комментарий администратора                                               |

```
{
  "action": "reject",
  "comment": "Нарушений не обнаружено"
}
```

Пример ответа (при action: reject):

```
{
  "id": 1,
  "reporter_id": 2,
  "reporter_name": "Анна",
  "reported_user_id": 6,
  "reported_user_name": "Александр",
  "reason": "Грубит в чате и спамит",
  "status": "resolved_reject",
  "created_at": "2026-05-26T09:08:55.010573Z",
  "resolved_at": "2026-05-26T09:15:29.942760Z",
  "resolved_by": 1,
  "resolver_name": "Admin",
  "resolution_comment": "Нарушений не обнаружено"
}
```

Пример ответа (при action: ban):

```
{
  "id": 2,
  "reporter_id": 2,
  "reporter_name": "Анна",
  "reported_user_id": 6,
  "reported_user_name": "Александр",
  "reason": "Оскорбления и угрозы",
  "status": "resolved_ban",
  "created_at": "2026-05-26T09:15:29.908415Z",
  "resolved_at": "2026-05-26T09:15:29.942760Z",
  "resolved_by": 1,
  "resolver_name": "Admin",
  "resolution_comment": "Подтверждено, аккаунт заблокирован"
}
```

При action: ban пользователь автоматически блокируется (is_banned = true, is_active = false)

Заблокированный пользователь не может войти в систему

В админском списке пользователей добавляется поле reports_count — количество активных (pending) жалоб

## Верификация через запись на звонок с админом

#### Получить доступные слоты с фильтром по дате

```
GET /api/v1/users/me/call-slots?from_date=2026-06-12
```

Ответ:

```
[
  {
    "id": 1,
    "datetime": "2026-05-10T15:00:00Z",
    "duration_minutes": 30,
    "is_available": true,
    "status": "available"
  }
]
```

```
GET /api/v1/users/me/call-slots?from_date=2026-06-12&to_date=2026-07-01
```

Без параметров возвращается выборка доступных слотов в будущем от текущей даты.
Ответ:

```
[
  {
    "id": 1,
    "datetime": "2026-05-10T15:00:00Z",
    "duration_minutes": 30,
    "is_available": true,
    "status": "available"
  }
]
```

#### Записаться на звонок

POST /api/v1/users/me/call-slots/{slot_id}/book
Ответ:

```
{
  "message": "Вы успешно записались на созвон",
  "slot_id": 1,
  "datetime": "2026-05-10T15:00:00Z",
  "duration_minutes": 30
}
```

#### Проверить свою запись

GET /api/v1/users/me/call-slot
Ответ:

```
{
  "has_booking": true,
  "booking": {
    "id": 1,
    "datetime": "2026-05-10T15:00:00Z",
    "duration_minutes": 30,
    "status": "booked",
    "booked_by_user_id": 9,
    "booked_by_email": "user@example.com",
    "booked_at": "2026-05-07T12:00:00Z",
    "manager_notes": null
  }
}
```

### Эндпоинты для админа

#### Создать слот

POST /api/v1/admin/call-slots
Запрос:

```
{
  "datetime": "2026-05-10T15:00:00Z",
  "duration_minutes": 30
}
```

#### Массовое создание слотов

POST /api/v1/admin/call-slots/bulk
Запрос:

```json
{
  "slots": [
    {
      "datetime": "2026-05-10T15:00:00Z",
      "duration_minutes": 30
    },
    {
      "datetime": "2026-05-10T16:00:00Z",
      "duration_minutes": 30
    },
    {
      "datetime": "2026-05-11T15:00:00Z",
      "duration_minutes": 30
    }
  ]
}
```

Ответ при частичном успехе (HTTP 207):

```
{
  "created": [
    {
      "id": 23,
      "datetime": "2026-08-22T13:20:00+00:00",
      "duration_minutes": 30,
      "is_available": true,
      "status": "available"
    }
  ],
  "created_count": 1,
  "errors": [
    {
      "index": 0,
      "slot": {
        "datetime": "2026-06-10T10:00:00+00:00",
        "duration_minutes": 30
      },
      "error": "Слот на время 2026-06-10T10:00:00+00:00 уже существует"
    }
  ],
  "errors_count": 1
}
```

#### Создание слотов с интервалом (рекуррентно)

```
POST /api/v1/admin/call-slots/recurring
```

Запрос:

```
{
  "start_datetime": "2026-05-10T15:00:00Z",
  "end_datetime": "2026-05-20T15:00:00Z",
  "interval_minutes": 1440,
  "duration_minutes": 30,
  "skip_weekends": true
}
```

interval_minutes — интервал между слотами в минутах (например, 1440 = каждый день)
skip_weekends — пропускать субботу и воскресенье

#### Получить все слоты

```
GET /api/v1/admin/call-slots?from_date=2026-05-10T00:00:00Z&to_date=2026-08-02T23:59:59Z&status=available&limit=20&offset=0
```

Параметры:

- from_date — начальная дата (опционально)
- to_date — конечная дата (опционально)
- status — фильтр по статусу (available/booked/completed)
- limit — количество записей на странице (по умолчанию 100)
- offset — смещение для пагинации
  Ответ:

```
{
  "items": [
    {
      "id": 1,
      "datetime": "2026-05-10T15:00:00Z",
      "duration_minutes": 30,
      "is_available": false,
      "status": "booked",
      "booked_by_user_id": 9,
      "booked_by_email": "user@example.com",
      "booked_at": "2026-05-07T12:00:00Z",
      "manager_notes": null
    }
  ],
  "total": 45,
  "limit": 20,
  "offset": 0,
  "has_more": true
}
```

#### Удалить слот

```
DELETE /api/v1/admin/call-slots/{slot_id}
```

#### Массовое удаление слотов

```
DELETE /api/v1/admin/call-slots/bulk
```

Запрос (по диапазону дат):

```
{
  "from_date": "2026-05-10T00:00:00Z",
  "to_date": "2026-05-20T23:59:59Z",
  "include_booked": false
}
```

Запрос (по списку ID):

```
{
  "slot_ids": [1, 2, 3, 4, 5],
  "include_booked": false
}
```

Параметр include_booked (default: false):

- false — удаляются только свободные слоты (безопасно)
- true — удаляются и свободные, и забронированные (осторожно!)

#### Отметить слот как завершённый

```
POST /api/v1/admin/call-slots/{slot_id}/complete
```

При этом статус мужчины автоматически меняется на waiting_approval

#### Получить список мужчин на апрув

```
GET /api/v1/admin/users/pending-approval
```

#### Получить список мужчин на апрув

GET /api/v1/admin/users/males-with-status

**Параметры:**

| Параметр           | Значения                                                      | Описание                                   |
|--------------------|---------------------------------------------------------------|--------------------------------------------|
| `approval_status`  | `pending_payment`, `waiting_approval`, `approved`, `rejected` | Статус апрува мужчины                      |
| `has_subscription` | `true` / `false`                                              | Есть ли активная подписка                  |
| `profile_complete` | `true` / `false`                                              | Полностью ли заполнена анкета              |
| `skip`             | число                                                         | Пагинация: сколько пропустить (default: 0) |
| `limit`            | число (max 100)                                               | Пагинация: сколько вернуть (default: 50)   |

**Пример запроса (оплатившие и ждущие апрува):**

Пример запроса:

```
GET /api/v1/admin/users/males-with-status?approval_status=waiting_approval&has_subscription=true&profile_complete=true
```

```
{
  "items": [
    {
      "id": 10,
      "email": "user@example.com",
      "username": "user123",
      "first_name": "Александр",
      "age": 32,
      "city": "Москва",
      "approval_status": "waiting_approval",
      "approval_comment": null,
      "approved_by": null,
      "approved_at": null,
      "profile_complete": true,
      "completion_percentage": 100,
      "has_active_subscription": true,
      "subscription_plan": "monthly",
      "subscription_expires_at": "2026-06-17T07:47:23Z",
      "created_at": "2026-05-17T07:47:23Z"
    }
  ],
  "total": 1,
  "has_more": false
}
```

#### Подтвердить или отклонить мужчину

PATCH /api/v1/admin/users/{user_id}/approval

```
{
  "status": "approved",
  "comment": "Профиль проверен"
}
```

Возможные статусы: waiting_approval, approved, rejected.
При подтверждении (approved) пользователь автоматически становится верифицированным (is_verified = true).

## Администрирование

* Администратор получает список заявок на верификацию через `GET /api/v1/users/admin/pending`.
* Администратор подтверждает пользователя через `POST /api/v1/users/admin/verify`.
* Администратор может обновить анкету пользователя через `PATCH /api/v1/admin/users/{user_id}/profile`.

## Модерация изменений профиля

Для верифицированных пользователей изменения профиля не применяются сразу, а отправляются на модерацию.

### Флаг `profile_update_pending`

В ответе эндпоинта `GET /api/v1/users/me` присутствует поле `profile_update_pending`:

| Значение | Описание                                                |
|----------|---------------------------------------------------------|
| `false`  | Нет ожидающих изменений, профиль актуален               |
| `true`   | Есть изменения, ожидающие подтверждения администратором |

**Пример ответа `/users/me` с ожидающими изменениями:**

```
{
  "user": { ... },
  "profile": {
    "about_self": "Старый текст",
    ...
  },
  "profile_update_pending": true
}
```

### Процесс модерации

1) Пользователь запрашивает статус по запросу на свои изменения в анкете, если ниче нет, все пусто:

```
curl -s -X GET "http://localhost:18001/api/v1/users/me/profile/update-status" \
  -H "Authorization: Bearer $TOKEN" | jq '.'
```

```
{
  "status": "default",
  "message": null,
  "can_reset": false,
  "requested_at": null
}
```

Если статус "default" - можно отправлять новые изменения. Если "pending" - нужно дождаться решения админа

2) Отправка изменений на модерацию:

```
curl -X PATCH "http://localhost:18001/api/v1/users/me/profile" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "about_self": "Люблю путешествовать и открывать новое!",
    "city": "Санкт-Петербург",
    "height": 185
  }'
 ```

```
{
  "message": "Изменения отправлены на модерацию",
  "status": "pending",
  "requested_at": "2026-05-21T10:18:16.909787+00:00",
  "changes_count": 3
}
```

3) Проверка статуса после отправки

```
curl -X GET "http://localhost:18001/api/v1/users/me/profile/update-status" \
  -H "Authorization: Bearer $TOKEN"
```

```
{
  "status": "pending",
  "message": "Изменения на проверке",
  "can_reset": false,
  "requested_at": "2026-05-21T10:18:16.909787+00:00",
  "changes": {
    "height": {"old": 180, "new": 185},
    "city": {"old": "Москва", "new": "Санкт-Петербург"},
    "about_self": {"old": "Финальный тестовый текст", "new": "Люблю путешествовать и открывать новое!"}
  }
}
```

4) Админ получает список ожидающих

```
curl -X GET "http://localhost:18001/api/v1/admin/users/pending-profile-updates" \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

```
{
  "items": [
    {
      "id": 9,
      "email": "user@example.com",
      "username": "traveler",
      "first_name": "Александр",
      "age": 32,
      "city": "Москва",
      "current_profile": {...},
      "pending_changes": [
        {"field": "height", "old_value": 180, "new_value": 185},
        {"field": "city", "old_value": "Москва", "new_value": "Санкт-Петербург"},
        {"field": "about_self", "old_value": "Финальный тестовый текст", "new_value": "Люблю путешествовать..."}
      ],
      "requested_at": "2026-05-21T10:18:16.909787+00:00"
    }
  ],
  "total": 1
}
```

Админ видит всех пользователей с profile_update_status = "pending" и может принять решение.

5) Админ подтверждает изменения:

```
curl -X POST "http://localhost:18001/api/v1/admin/users/9/approve-profile-update" \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

```
{
  "message": "Обновление профиля подтверждено",
  "user_id": 9,
  "status": "approved"
}
```

6) Пользователь проверяет свой профиль

```
curl -X GET "http://localhost:18001/api/v1/users/me" \
  -H "Authorization: Bearer $TOKEN" | jq '.profile | {about_self, city, height}'
```

```
{
  "about_self": "Люблю путешествовать и открывать новое!",
  "city": "Санкт-Петербург",
  "height": 185
}
```

7) Пользователь проверяет статус:

```
curl -X GET "http://localhost:18001/api/v1/users/me/profile/update-status" \
  -H "Authorization: Bearer $TOKEN"
```

```
{
  "status": "approved",
  "message": "Ваши изменения подтверждены",
  "can_reset": true,
  "approved_at": "2026-05-21T10:18:16.935287+00:00"
}
```

8) Фронтенд сбрасывает статус после показа уведомления

```
curl -X POST "http://localhost:18001/api/v1/users/me/profile/update-status/reset" \
  -H "Authorization: Bearer $TOKEN"
```

```
{
  "message": "Статус сброшен",
  "status": "notified"
}
```

Альтернатива - Отмена изменений пользователь, если пользователь передумал, пока изменения на модерации:

```
curl -X POST "http://localhost:18001/api/v1/users/me/profile/update-status/cancel" \
  -H "Authorization: Bearer $TOKEN"
```

```
{
  "message": "Pending changes cancelled",
  "status": "default"
}
```

# Интеграции

## PostgreSQL и SQLAlchemy

* Асинхронное подключение к БД осуществляется через `db/session.py`.
* Миграции Alembic хранятся в `migrations/`.
* CRUD-операции находятся в `db/crud/`.

## Redis и Celery

* Redis используется как брокер и backend для Celery.
* `tasks/celery_app.py` конфигурирует worker и периодические задачи.
* Задача `expire-old-matches` очищает устаревшие мэтчи.

## Robokassa

* Сервис находится в `services/robokassa.py`.
* Генерация ссылки на оплату выполняется через `generate_payment_link`.
* Проверка callback и success сигнатур осуществляется методами `verify_callback` и `verify_success`.
* Эндпоинты обработки платежей размещены в `api/v1/payments.py`.

## Persona

* Persona API используется для KYC/ID-верификации.
* Сервис реализован в `services/persona.py`.
* Создается inquiry, затем генерируется верификационная ссылка.
* Результаты обрабатываются через webhook и сохраняются в профиль.

## Email и подтверждение

* Email-настройки заданы в `config.py`.
* В проекте есть механизмы отправки подтверждения email и восстановления пароля.
* Письма можно отправлять через Unisender.

## Хранение медиа

* Медиа-файлы сохраняются локально в `uploads/`.
* Директории создаются автоматически при старте.
* Это включает `images`, `videos`, `voice`, `thumbnails` и `files`.
* В проекте предусмотрен переход на S3 при `USE_S3=True`.

## WebSocket

* Точка подключения: `/api/v1/ws`.
* Токен JWT передается как query-параметр `token`.
* Поддерживаются подписка на чат, отправка сообщений, индикатор печати и отметки прочтения.
* Менеджер WebSocket реализован в `services/ws_manager.py`.

# API

Базовый префикс: `/api/v1`.
Swagger UI: `/docs`.

## Authentication

* `POST /api/v1/auth/register` — регистрация.
* `POST /api/v1/auth/verify/email` — подтверждение email.
* `POST /api/v1/auth/verify/email/resend` — повторная отправка кода.
* `POST /api/v1/auth/login` — вход по email/username.
* `POST /api/v1/auth/logout` — выход.
* `POST /api/v1/auth/password-reset/request` — запрос кода восстановления.
* `POST /api/v1/auth/password-reset/confirm` — смена пароля.
* `POST /api/v1/auth/password-reset/verify-code` — проверка кода.
* `GET /api/v1/auth/check/username/{username}` — доступность username.
* `GET /api/v1/auth/check/email/{email}` — доступность email.
* `GET /api/v1/auth/check/phone/{phone}` — доступность телефона.

## Users

* `GET /api/v1/users/me` — текущий пользователь.
* `PUT /api/v1/users/me` — обновление данных.
* `POST /api/v1/users/me/password` — смена пароля.
* `DELETE /api/v1/users/me` — удаление аккаунта.
* `GET /api/v1/users/{user_id}/profile` — публичный профиль.
* `PUT /api/v1/users/me/profile` — обновление анкеты.
* `POST /api/v1/users/me/profile/photos` — добавление фото.
* `PUT /api/v1/users/me/profile/photos` — замена фото.
* `DELETE /api/v1/users/me/profile/photos/{photo_id}` — удаление фото.
* `PATCH /api/v1/users/me/profile/avatar` — установка аватара.
* `PATCH /api/v1/users/me/profile/privacy` — изменение приватности фото.
* `GET /api/v1/users/persona/start` — начать верификацию Persona.
* `POST /api/v1/users/persona/webhook` — webhook Persona.
* `GET /api/v1/users/persona/status` — статус верификации.
* `GET /api/v1/users/admin/pending` — список заявок на модерацию.
* `POST /api/v1/users/admin/verify` — подтвердить пользователя.

## Feed

* `GET /api/v1/feed` — дневная доза мужчин для женщин.
* `GET /api/v1/feed/archive` — архив ленты.

## Matches

* `POST /api/v1/matches/respond/{user_id}` — отклик девушки.
* `GET /api/v1/matches/incoming` — входящие отклики мужчины.
* `GET /api/v1/matches/rejected` — отклоненные AI-матчи.
* `POST /api/v1/matches/{match_id}/hide` — скрыть отклонённый мэтч.
* `POST /api/v1/matches/{match_id}/boost` — повышение приоритета мэтча.
* `GET /api/v1/matches/{match_id}/status` — статус мэтча.
* `GET /api/v1/matches` — все свои мэтчи.
* `GET /api/v1/matches/pending` — ожидающие ответа мэтчи.
* `POST /api/v1/matches/{match_id}/accept` — принять мэтч.
* `POST /api/v1/matches/{match_id}/reject` — отклонить мэтч.
* `GET /api/v1/matches/{match_id}` — детали мэтча.

## Chats

* `GET /api/v1/chats` — список чатов.
* `GET /api/v1/chats/{chat_id}` — детали чата.
* `GET /api/v1/chats/{chat_id}/messages` — история сообщений.
* `POST /api/v1/chats/{chat_id}/messages` — отправка сообщения.
* `POST /api/v1/chats/{chat_id}/read` — отметка сообщений прочитанными.
* `GET /api/v1/chats/unread/total` — общее количество непрочитанных.
* `POST /api/v1/chats/{chat_id}/unlock-photos` — открыть фото для девушки.

## Uploads

* `POST /api/v1/uploads/image` — загрузка изображения.
* `POST /api/v1/uploads/voice` — загрузка голосового сообщения.
* `POST /api/v1/uploads/video` — загрузка видео.
* `POST /api/v1/uploads/file` — загрузка файла.
* `GET /api/v1/uploads/files/{file_path:path}` — получить файл.

## Payments

* `POST /api/v1/payments/robokassa/create` — создать платёж.
* `GET/POST /api/v1/payments/robokassa/callback` — callback Robokassa.
* `GET /api/v1/payments/robokassa/success` — успешный платеж.
* `GET /api/v1/payments/robokassa/fail` — неуспешный платеж.

# WebSocket

Точка подключения: `/api/v1/ws?token=<JWT>`.
Сообщения должны передаваться в формате JSON.

## Поддерживаемые действия

* `subscribe` — подписка на чат и получение истории.
* `unsubscribe` — отписка.
* `message` — отправка текстового или медиа-сообщения.
* `typing` — индикатор набора текста.
* `read` — отметка сообщения прочитанным.
* `notification` — уведомление о новом сообщении в другом чате.

> Важно: если WebSocket открыт, пользователь получает уведомления о новых сообщениях в других чатах, даже если в данный
> момент он не подписан на эти чаты. Подписка нужна для получения истории и прямой доставки сообщений внутри текущего
> чата.

## Пример подписки

```json
{
  "action": "subscribe",
  "chat_id": 123
}
```

## Пример текстового сообщения

```json
{
  "action": "message",
  "chat_id": 123,
  "message_type": "text",
  "text": "Привет"
}
```

## Пример медиа-сообщения

```json
{
  "action": "message",
  "chat_id": 123,
  "message_type": "image",
  "media_url": "/uploads/images/uuid.jpg",
  "thumbnail_url": "/uploads/thumbnails/uuid_thumb.jpg"
}
```

# Конфигурация

Пример `.env`:

```env
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/dating
REDIS_URL=redis://localhost:6379/0
JWT_SECRET=your_jwt_secret
ROBOKASSA_MERCHANT_LOGIN=your_merchant_login
ROBOKASSA_PASSWORD1=your_password1
ROBOKASSA_PASSWORD2=your_password2
ROBOKASSA_TEST_MODE=True
ROBOKASSA_PAYMENT_URL=https://auth.robokassa.ru/Merchant/Index.aspx
USE_S3=False
LOCAL_STORAGE_PATH=./uploads
PERSONA_API_KEY=your_persona_api_key
PERSONA_TEMPLATE_ID=your_persona_template_id
FRONTEND_URL=http://127.0.0.1:8000
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/1
UNISENDER_API_KEY=your_unisender_api_key
UNISENDER_URL=https://api.unisender.com/ru/api/sendEmail
```

# Запуск

Запуск API-сервера с помощью Docker контейнеров:

- Находясь в корневой директории проекта выполнить команду:

```bash
docker compose -f docker/docker-compose.yml up -d
```

Локальный запуск без контейнеров:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Запуск Celery worker:

```bash
celery -A tasks.celery_app.celery_app worker --loglevel=info
```

Запуск Celery beat:

```bash
celery -A tasks.celery_app.celery_app beat --loglevel=info
```

# Тестирование

Тесты находятся в папке `tests/`.
Запуск всех тестов:

```bash
pytest
```

# Примечания

* Статические файлы доступны через `/static`.
* Загруженные файлы доступны через `/uploads`.
* В продакшене требуется HTTPS и secure cookies.
* AI-скоринг реализован как placeholder в `tasks/ai.py`; можно подключить реальный сервис.
* Локальное хранение файлов можно заменить на S3 через `USE_S3=True`.

Результат:

* pending
* accepted (если взаимный)

---

### GET /api/matches

Список мэтчей

---

### GET /api/matches/pending

Входящие заявки

---

### POST /api/matches/{id}/accept

Принять мэтч

---

### POST /api/matches/{id}/reject

Отклонить мэтч

---

### POST /api/matches/{id}/boost

Поднять приоритет (платно)

---

## Chat

### GET /api/chats

Список чатов

---

### GET /api/chats/{id}

Получить чат

---

### GET /api/chats/{id}/messages

Получить сообщения

Параметры:

* limit
* before_message_id

---

### POST /api/messages

Отправить сообщение

```json
{
  "chat_id": 1,
  "text": "hello"
}
```

---

### POST /api/messages/media

Отправка медиа

---

### POST /api/messages/read

Отметить прочитанными

---

## Payments

### POST /api/payments

Создать платеж

---

### POST /api/payments/webhook

Webhook от провайдера

---

## Dataset (AI)

### GET /api/dataset

Получить датасет

---

### PATCH /api/dataset

Обновить:

* questionnaire
* preferences
* dealbreakers

---

# WebSocket

Используется для:

* realtime сообщений
* уведомлений

Подключение:

```
ws://host/ws
```

Функции:

* отправка сообщений
* получение новых сообщений
* уведомление о новых сообщениях в других чатах
* обновление статусов

> Примечание: уведомления о новых сообщениях в других чатах приходят при открытом WebSocket-соединении, даже если клиент
> ещё не подписался на конкретный чат. Прямая подписка нужна для истории и общения в выбранном чате.

---

# Celery задачи

* обработка AI скоринга
* очистка истекших мэтчей
* фоновые задачи

Пример:

* expire_old_matches
* AI scoring

---

# Платежи и подписки

## Подписка

* monthly (30 дней)
* yearly (365 дней)

Логика:

* если активна → продлевается
* если нет → начинается заново

## Boost

* повышает приоритет заявки
* влияет на сортировку

---

# AI интеграция

Match имеет:

* ai_status: pending / approved / rejected
* ai_score: float

Логика:

1. создается мэтч
2. отправляется в AI
3. обновляется статус

---

# Лента пользователей

## Женская лента

* случайная выборка мужчин
* исключаются уже просмотренные
* 2 пользователя за раз
* максимум 2 дозы в день

## Архив

* просмотренные пользователи
* пагинация

---

## Коды ошибок API

Все ошибки возвращаются в едином формате:

```
{
"error": {
"code": "ERROR_CODE",
"message": "Человекочитаемое сообщение",
"field": "поле_к_которому_относится_ошибка",
"details": { дополнительные данные }
}
}
```

### Коды ошибок авторизации

```INVALID_CREDENTIALS - Неверный логин или пароль (HTTP 401)```

```ACCOUNT_NOT_ACTIVATED - Аккаунт не активирован, подтвердите email (HTTP 403)```

```ACCOUNT_BANNED - Аккаунт заблокирован, обратитесь в поддержку (HTTP 403)```

```EMAIL_NOT_VERIFIED - Email не подтверждён, требуется верификация (HTTP 403)```

### Коды ошибок пароля

```WEAK_PASSWORD - Пароль слишком слабый. Возвращает details.requirements с требованиями (HTTP 400)```

```PASSWORD_MISMATCH - Пароли не совпадают (HTTP 400)```

```INVALID_OLD_PASSWORD - Неверный текущий пароль (HTTP 400)```

### Коды ошибок валидации

```EMAIL_ALREADY_EXISTS - Email уже зарегистрирован (HTTP 400)```

```PHONE_ALREADY_EXISTS - Телефон уже зарегистрирован (HTTP 400)```

```USERNAME_ALREADY_EXISTS - Имя пользователя уже занято (HTTP 400)```

```VALIDATION_ERROR - Общая ошибка валидации данных (HTTP 400)```

### Коды ошибок верификации email

```INVALID_VERIFICATION_CODE - Неверный код подтверждения (HTTP 400)```

```CODE_EXPIRED - Код подтверждения истёк, запросите новый (HTTP 400)```

```ALREADY_VERIFIED - Email уже подтверждён (HTTP 400)```

```RATE_LIMIT_EXCEEDED - Слишком много попыток. Возвращает details.wait_seconds и details.can_resend_at (HTTP 429)```

### Коды ошибок профиля

```PROFILE_INCOMPLETE - Профиль не заполнен, требуется завершить заполнение (HTTP 403)```

```VERIFICATION_REQUIRED - Требуется верификация личности (для девушек) (HTTP 403)```

```PHOTOS_REQUIRED - Для отклика нужно загрузить минимум 2 фото (HTTP 400)```

```USER_NOT_VERIFIED - Пользователь не прошёл верификацию (HTTP 400)```

### Коды ошибок доступа

```NOT_FOUND - Ресурс не найден (пользователь, чат, фото и т.д.) (HTTP 404)```

```FORBIDDEN - Доступ запрещён (недостаточно прав, не тот пол и т.д.) (HTTP 403)```

```UNAUTHORIZED - Не авторизован, токен отсутствует или невалиден (HTTP 401)```

```ALREADY_UNLOCKED - Фото уже открыты для этого пользователя (HTTP 400)```

### Коды ошибок мэтчей и чатов

```MATCH_EXPIRED - Мэтч истёк, создайте новый (HTTP 400)```

```INVALID_MATCH_STATUS - Нельзя выполнить действие с текущим статусом мэтча (HTTP 400)```

#### Коды ошибок сервисов

```EXTERNAL_SERVICE_ERROR - Ошибка внешнего сервиса (Persona, Robokassa и т.д.) (HTTP 500)```

```FILE_UPLOAD_ERROR - Ошибка при загрузке файла (HTTP 500)```

```UNKNOWN_ERROR - Неизвестная ошибка (обёртка для неструктурированных ошибок) (HTTP 500)```

#### Примеры ответов с ошибками

#### Пример ошибки валидации пароля:

```
{
"error": {
"code": "WEAK_PASSWORD",
"message": "Пароль должен содержать: заглавную букву, цифру",
"field": "password",
"details": {
"requirements": {
"min_length": 8,
"require_uppercase": true,
"require_lowercase": true,
"require_digit": true,
"missing": ["заглавную букву", "цифру"]
}
}
}
}
```

### Пример rate limit при повторной отправке кода:

```
{
"error": {
"code": "RATE_LIMIT_EXCEEDED",
"message": "Слишком много попыток",
"field": "email",
"details": {
"wait_seconds": 45,
"can_resend_at": 1746198475
}
}
}
```

### Пример попытки входа с неподтверждённым email:

```
{
"error": {
"code": "EMAIL_NOT_VERIFIED",
"message": "Подтвердите email для входа",
"field": "email",
"details": {
"email": "user@example.com",
"code_expires_in": 3540,
"can_resend_after": 30,
"resend_endpoint": "/api/v1/auth/verify/email/resend"
}
}
}
```

# Запуск проекта

## Docker

```
docker-compose up --build
```

---

## Локально

```
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

---

# Миграции

```
alembic upgrade head
```

---

# Тесты

```
pytest
```

---

# Нагрузочное тестирование

```
locust -f locustfile.py
```

---

# Важные особенности

* Полностью асинхронная архитектура
* Четкое разделение слоев (API / Service / CRUD)
* AI-фильтрация мэтчей
* Гендерно-разделенная логика
* Поддержка realtime
* Автоматическая конвертация аудио в m4a (AAC) через FFmpeg для совместимости со всеми браузерами

---
