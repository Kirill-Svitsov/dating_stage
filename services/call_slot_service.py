from datetime import datetime, timedelta
from typing import Any, Dict, List, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from db.crud import call_slot as call_slot_crud


class CallSlotService:
    """Сервис для работы со слотами"""

    @staticmethod
    async def validate_slot(
        db: AsyncSession, slot_dt: datetime, duration_minutes: int, exclude_slot_id: int = None
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Проверить один слот на валидность.
        Returns: (is_valid, error_info)
        """
        # Проверка на точное совпадение
        exists = await call_slot_crud.check_slot_exists(db, slot_dt)
        if exists:
            return False, {
                "error": f"Слот на время {slot_dt.isoformat()} уже существует",
                "error_type": "already_exists",
            }
        # Проверка на пересечения
        has_overlap, overlapping = await call_slot_crud.check_slot_overlap(
            db, slot_dt, duration_minutes, exclude_slot_id
        )
        if has_overlap and overlapping:
            return False, {
                "error": f"Слот пересекается с существующим слотом {overlapping.id} "
                f"({overlapping.datetime.isoformat()} - {overlapping.duration_minutes} мин)",
                "error_type": "overlap",
                "conflict_with_id": overlapping.id,
            }
        return True, {}

    @staticmethod
    def check_slots_overlap_between_new(slots_data: List[Dict]) -> List[Dict]:
        """Проверить пересечения между новыми слотами"""
        errors = []
        sorted_slots = sorted(enumerate(slots_data), key=lambda x: x[1]["datetime"])
        for i, (idx, slot) in enumerate(sorted_slots):
            start = slot["datetime"]
            end = start + timedelta(minutes=slot["duration_minutes"])
            for j, (other_idx, other) in enumerate(sorted_slots):
                if i == j:
                    continue
                other_start = other["datetime"]
                other_end = other_start + timedelta(minutes=other["duration_minutes"])
                if max(start, other_start) < min(end, other_end):
                    errors.append(
                        {
                            "index": idx,
                            "slot": {
                                "datetime": start.isoformat(),
                                "duration_minutes": slot["duration_minutes"],
                            },
                            "error": f"Слот пересекается с другим новым слотом "
                            f"({other['datetime'].isoformat()} - {other['duration_minutes']} мин)",
                            "conflict_with_index": other_idx,
                        }
                    )
                    break
        return errors

    @staticmethod
    async def process_bulk_slots(
        db: AsyncSession, slots_data: List[Dict]
    ) -> Tuple[List[Dict], List[Dict]]:
        """
        Обработать массовое создание слотов.
        Returns: (created_slots_data, errors)
        """
        errors = []
        created = []
        for idx, slot in enumerate(slots_data):
            # Проверка валидности слота
            is_valid, error = await CallSlotService.validate_slot(
                db, slot["datetime"], slot["duration_minutes"]
            )
            if not is_valid:
                errors.append(
                    {
                        "index": idx,
                        "slot": {
                            "datetime": slot["datetime"].isoformat(),
                            "duration_minutes": slot["duration_minutes"],
                        },
                        **error,
                    }
                )
                continue
            # Проверка пересечений с уже одобренными новыми
            conflict = CallSlotService.check_slots_overlap_between_new(
                [s for s in created] + [slot]
            )
            if conflict:
                errors.extend(conflict)
                continue
            created.append(
                {
                    "datetime": slot["datetime"],
                    "duration_minutes": slot["duration_minutes"],
                }
            )
        return created, errors

    @staticmethod
    def serialize_slot(slot) -> Dict:
        """Сериализовать слот в JSON-friendly формат"""
        return {
            "id": slot.id,
            "datetime": slot.datetime.isoformat(),
            "duration_minutes": slot.duration_minutes,
            "is_available": slot.is_available,
            "status": slot.status,
            "booked_by_user_id": slot.booked_by_user_id,
            "booked_at": slot.booked_at.isoformat() if slot.booked_at else None,
            "manager_notes": slot.manager_notes,
        }

    @staticmethod
    def serialize_error_response(created: List, errors: List, total_requested: int = None) -> Dict:
        """Сформировать ответ для массовых операций"""
        created_serialized = [CallSlotService.serialize_slot(s) for s in created]

        response = {
            "created": created_serialized,
            "created_count": len(created_serialized),
            "errors": errors,
            "errors_count": len(errors),
        }

        if total_requested is not None:
            response["total_requested"] = total_requested

        return response


call_slot_service = CallSlotService()
