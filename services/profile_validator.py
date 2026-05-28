import re
from typing import Any, Dict, List, Tuple


class ProfileValidator:
    """Валидатор профиля по шаблону схемы"""

    def __init__(self, schema: Dict[str, Any]):
        self.schema = schema

    def validate(self, data: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Валидирует данные профиля против схемы.
        Returns:
            (is_valid: bool, errors: List[str])
        """
        errors = []
        # === ВАЛИДАЦИЯ ФОТО ===
        if "photos" in self.schema:
            photo_errors = self._validate_photos(data.get("photos", []), self.schema["photos"])
            errors.extend(photo_errors)
        # === ВАЛИДАЦИЯ СЕКЦИЙ ===
        sections_def = self.schema.get("sections", {})
        for section_name, section_rules in sections_def.items():
            section_data = data.get(section_name, {})
            field_errors = self._validate_section(
                section_data, section_rules.get("fields", {}), prefix=section_name
            )
            errors.extend(field_errors)
        return len(errors) == 0, errors

    def _validate_photos(self, photos: List[Dict], rules: Dict[str, Any]) -> List[str]:
        """Валидация списка фото"""
        errors = []
        # Проверка количества
        if len(photos) > rules.get("max_items", 6):
            errors.append(f"Too many photos: max {rules['max_items']}")
        # Проверка обязательных типов
        required_types = rules.get("required_types", [])
        found_types = [p.get("type") for p in photos if p.get("type")]
        for req_type in required_types:
            if req_type not in found_types:
                errors.append(f"Missing required photo type: {req_type}")
        # Валидация каждого фото
        item_schema = rules.get("item_schema", {})
        for i, photo in enumerate(photos):
            for field, field_rules in item_schema.items():
                value = photo.get(field)
                if field_rules.get("required") and value in (None, ""):
                    errors.append(f"Photo #{i + 1}: missing required field '{field}'")
                if field == "type" and value and "enum" in field_rules:
                    if value not in field_rules["enum"]:
                        errors.append(f"Photo #{i + 1}: invalid type '{value}'")
        return errors

    def _validate_section(
        self, section_data: Dict[str, Any], fields_def: Dict[str, Any], prefix: str
    ) -> List[str]:
        """Валидация полей внутри секции"""
        errors = []

        for field_name, field_rules in fields_def.items():
            value = section_data.get(field_name)

            # Проверка обязательности
            if field_rules.get("required") and value in (None, "", []):
                errors.append(f"{prefix}.{field_name}: required field is empty")
                continue

            if value is None:
                continue

            # Проверка типа
            expected_type = field_rules.get("type")
            if expected_type == "string" and not isinstance(value, str):
                errors.append(f"{prefix}.{field_name}: expected string")
            elif expected_type == "integer" and not isinstance(value, int):
                errors.append(f"{prefix}.{field_name}: expected integer")
            elif expected_type == "boolean" and not isinstance(value, bool):
                errors.append(f"{prefix}.{field_name}: expected boolean")
            elif expected_type == "list" and not isinstance(value, list):
                errors.append(f"{prefix}.{field_name}: expected list")

            # Проверка строки
            if isinstance(value, str):
                if "min_length" in field_rules and len(value) < field_rules["min_length"]:
                    errors.append(
                        f"{prefix}.{field_name}: too short (min {field_rules['min_length']})"
                    )
                if "max_length" in field_rules and len(value) > field_rules["max_length"]:
                    errors.append(
                        f"{prefix}.{field_name}: too long (max {field_rules['max_length']})"
                    )
                if "pattern" in field_rules and not re.match(field_rules["pattern"], value):
                    errors.append(f"{prefix}.{field_name}: invalid format")

            # Проверка целого числа
            if isinstance(value, int) and expected_type == "integer":
                if "min" in field_rules and value < field_rules["min"]:
                    errors.append(f"{prefix}.{field_name}: too small (min {field_rules['min']})")
                if "max" in field_rules and value > field_rules["max"]:
                    errors.append(f"{prefix}.{field_name}: too large (max {field_rules['max']})")

            # Проверка списка
            if isinstance(value, list):
                if "min_items" in field_rules and len(value) < field_rules["min_items"]:
                    errors.append(f"{prefix}.{field_name}: too few items")
                if "max_items" in field_rules and len(value) > field_rules["max_items"]:
                    errors.append(f"{prefix}.{field_name}: too many items")
                if "enum" in field_rules:
                    for item in value:
                        if item not in field_rules["enum"]:
                            errors.append(f"{prefix}.{field_name}: invalid item '{item}'")

            # Проверка enum (для одиночных значений)
            if (
                "enum" in field_rules
                and isinstance(value, str)
                and value not in field_rules["enum"]
            ):
                errors.append(f"{prefix}.{field_name}: invalid value '{value}'")

        return errors

    def calculate_completion(
        self, data: Dict[str, Any], rules: Dict[str, Any]
    ) -> Tuple[int, bool, List[str]]:
        """
        Считает процент заполнения и список незаполненных обязательных секций.

        Returns:
            (percentage: int, is_complete: bool, missing: List[str])
        """
        required_sections = rules.get("required_sections", [])
        sections_def = self.schema.get("sections", {})

        missing = []
        filled_count = 0

        for section_name in required_sections:
            section_rules = sections_def.get(section_name, {})
            section_data = data.get(section_name, {})

            fields_def = section_rules.get("fields", {})
            required_fields = [name for name, rules in fields_def.items() if rules.get("required")]

            if not required_fields:
                if section_data:
                    filled_count += 1
                else:
                    missing.append(section_name)
            else:
                all_filled = all(
                    section_data.get(field) not in (None, "", []) for field in required_fields
                )
                if all_filled:
                    filled_count += 1
                else:
                    missing.append(section_name)

        total = len(required_sections)
        percentage = int((filled_count / total) * 100) if total else 0
        min_required = rules.get("min_completion_percentage", 80)
        is_complete = percentage >= min_required and len(missing) == 0

        return percentage, is_complete, missing
