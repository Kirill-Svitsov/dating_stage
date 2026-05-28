from typing import Any, Dict

# === ШАБЛОН ВЕРСИИ 1 ДЛЯ ЖЕНСКИХ ПРОФИЛЕЙ ===
FEMALE_PROFILE_SCHEMA_V1: Dict[str, Any] = {
    "version": "v1",
    "gender": "female",
    # === ФОТО ===
    "photos": {
        "type": "list",
        "max_items": 6,
        "required_types": ["close_up", "full_body"],  # Минимум эти 2 типа
        "optional_types": ["casual", "hobby", "travel", "other"],  # + любые 4 из этих
        "item_schema": {
            "url": {"type": "string", "required": True},
            "type": {
                "type": "string",
                "required": True,
                "enum": ["close_up", "full_body", "casual", "hobby", "travel", "other"],
            },
            "is_primary": {"type": "boolean", "required": False},
        },
    },
    # === СЕКЦИИ АНКЕТЫ ===
    "sections": {
        "main": {
            "label": "Основное",
            "fields": {
                "first_name": {
                    "type": "string",
                    "required": True,
                    "min_length": 2,
                    "max_length": 50,
                },
                "age": {"type": "integer", "required": True, "min": 18, "max": 99},
                "height": {"type": "integer", "required": True, "min": 140, "max": 220},
            },
        },
        "appearance": {
            "label": "Внешность",
            "fields": {
                "hair_color": {
                    "type": "string",
                    "required": True,
                    "enum": ["blonde", "brunette", "redhead", "black", "gray", "other"],
                    "single_choice": True,  # Только один вариант
                },
                "body_type": {
                    "type": "string",
                    "required": True,
                    "enum": ["slim", "athletic", "average", "curvy", "plus"],
                    "single_choice": True,
                },
            },
        },
        "location": {
            "label": "Расположение",
            "fields": {
                "city": {"type": "string", "required": True, "min_length": 2},
                "future_locations": {"type": "list", "required": False, "item_type": "string"},
                "languages": {
                    "type": "list",
                    "required": False,
                    "item_type": "string",
                    "exclude": ["ru", "russian"],  # Кроме русского
                },
            },
        },
        "career": {
            "label": "Дело жизни",
            "fields": {
                "profession": {"type": "string", "required": True, "min_length": 2},
                "current_focus": {"type": "string", "required": False, "max_length": 200},
            },
        },
        "lifestyle": {
            "label": "Формат жизни",
            "fields": {
                "environment": {
                    "type": "string",
                    "required": True,
                    "enum": ["big_city", "suburb", "countryside", "any"],
                },
                "weekends": {
                    "type": "list",
                    "required": True,
                    "min_items": 1,
                    "max_items": 3,
                    "enum": ["home", "nature", "party", "culture", "sports", "travel"],
                },
                "travel_style": {
                    "type": "list",
                    "required": False,
                    "enum": ["luxury", "backpack", "beach", "city", "adventure"],
                },
            },
        },
        "about": {
            "label": "О себе",
            "fields": {
                "text": {"type": "string", "required": True, "min_length": 50, "max_length": 500}
            },
        },
        "goals": {
            "label": "Цель знакомства",
            "fields": {
                "relationship_goal": {
                    "type": "string",
                    "required": True,
                    "enum": ["serious", "casual", "friendship", "undecided"],
                }
            },
        },
        "children": {
            "label": "Дети",
            "fields": {
                "has_children": {"type": "boolean", "required": True},
                "wants_children": {"type": "boolean", "required": False},
            },
        },
        "important_details": {
            "label": "Важные детали",
            "fields": {
                "attracted_to": {
                    "type": "string",
                    "required": True,
                    "min_length": 10,
                    "max_length": 300,
                    "label": "Что привлекает в мужчине",
                },
                "dealbreakers": {
                    "type": "string",
                    "required": True,
                    "min_length": 10,
                    "max_length": 300,
                    "label": "Что точно не подходит",
                },
            },
        },
        "pets": {
            "label": "Отношение к питомцам",
            "fields": {
                "attitude": {
                    "type": "string",
                    "required": True,
                    "enum": ["love", "like", "neutral", "allergic", "dislike"],
                }
            },
        },
        "social": {
            "label": "Социальные сети",
            "fields": {
                "telegram": {
                    "type": "string",
                    "required": False,
                    "pattern": "^@?[a-zA-Z0-9_]{3,}$",
                },
                "instagram": {"type": "string", "required": False, "pattern": "^@?[a-zA-Z0-9_.]+$"},
                "other": {"type": "string", "required": False},
            },
        },
    },
    # === ПРАВИЛА ЗАПОЛНЕННОСТИ ===
    "completion_rules": {
        "required_sections": [
            "main",
            "appearance",
            "location",
            "about",
            "goals",
            "important_details",
        ],
        "min_completion_percentage": 80,
    },
}
