import os
import uuid
from pathlib import Path
from typing import Optional

import aiofiles
from fastapi import Request, UploadFile

from config import settings
from constatns import ErrorCode
from core.exceptions import raise_error
from core.logger import logger
from services.audio_converter import audio_converter


class FileStorageService:
    """Сервис для работы с файлами: пути, сохранение, удаление"""

    def __init__(self):
        self.UPLOAD_DIR = Path(settings.LOCAL_STORAGE_PATH)
        self.UPLOAD_DIR.mkdir(exist_ok=True)

    # ==================== ПУТИ ====================

    def get_profile_upload_path(self, user_id: int, subdir: str, filename: str) -> Path:
        """Путь для файлов профиля"""
        path = self.UPLOAD_DIR / "profiles" / str(user_id) / subdir
        path.mkdir(parents=True, exist_ok=True)
        return path / filename

    def get_profile_thumbnail_path(self, user_id: int, filename: str) -> Path:
        """Путь для миниатюр фото профиля"""
        return self.get_profile_upload_path(user_id, "thumbnails", filename)

    def get_profile_blur_path(self, user_id: int, filename: str) -> Path:
        """Путь для заблюренных фото профиля"""
        return self.get_profile_upload_path(user_id, "blur", filename)

    def get_chat_upload_path(self, chat_id: int, subdir: str, filename: str) -> Path:
        """Путь для файлов из чатов"""
        path = self.UPLOAD_DIR / "chats" / str(chat_id) / subdir
        path.mkdir(parents=True, exist_ok=True)
        return path / filename

    def get_chat_thumbnail_path(self, chat_id: int, filename: str) -> Path:
        """Путь для миниатюр из чатов"""
        return self.get_chat_upload_path(chat_id, "thumbnails", filename)

    # ==================== СОХРАНЕНИЕ ====================

    async def save_profile_file(
        self,
        file: UploadFile,
        file_type: str,
        user_id: int,
        gender: str,
        request: Optional[Request] = None,
    ) -> dict:
        """Сохраняет файл профиля"""
        from services.image_processor import image_processor

        # Генерируем ОДИН UUID для файла
        file_id = str(uuid.uuid4())
        file_ext = os.path.splitext(file.filename)[1]
        filename = f"{file_id}{file_ext}"
        temp_path = self.get_profile_upload_path(user_id, "temp", filename)
        try:
            # Сохраняем временный файл
            async with aiofiles.open(temp_path, "wb") as f:
                content = await file.read()
                await f.write(content)
            file_size = len(content)
            duration = None
            thumbnail_url = None
            blur_url = None
            final_filename = filename
            final_path = temp_path
            if file_type == "voice":
                converted_path = await audio_converter.convert_to_m4a(temp_path)
                if converted_path:
                    final_filename = converted_path.name
                    final_path = self.get_profile_upload_path(user_id, "voice", final_filename)
                    import shutil

                    shutil.move(str(converted_path), str(final_path))
                    file_size = final_path.stat().st_size
                    duration = await audio_converter.get_audio_duration(final_path)
                    file_id = final_filename.rsplit(".", 1)[0]
                else:
                    raise_error(
                        ErrorCode.FILE_UPLOAD_ERROR,
                        "Не удалось обработать аудиофайл",
                        field="file",
                        http_status=500,
                    )
                file_url = f"/uploads/profiles/{user_id}/voice/{final_filename}"
            elif file_type == "image":
                base_url = str(request.base_url).rstrip("/") if request else ""
                if base_url.startswith("http://"):
                    base_url = base_url.replace("http://", "https://")
                # Блюр нужен ТОЛЬКО для мужчин
                create_blur = gender == "male"
                logger.info(
                    f"FILE STORAGE: user_id={user_id}, gender={gender}, create_blur={create_blur}"
                )
                result = await image_processor.process_profile_image(
                    input_path=final_path,
                    user_id=user_id,
                    file_id=file_id,
                    base_url=base_url,
                    create_blur=create_blur,
                )
                file_url = result["original_url"]
                thumbnail_url = result["thumbnail_url"]
                blur_url = result["blur_url"] if create_blur else None
                file_size = result["file_size"]
                final_path = result["output_path"]
                logger.info(f"FILE STORAGE: result blur_url = {result.get('blur_url')}")
            else:
                file_url = f"/uploads/profiles/{user_id}/{file_type}s/{final_filename}"
            # Удаляем временный файл
            if temp_path.exists() and temp_path != final_path:
                temp_path.unlink()
            return {
                "file_id": file_id,
                "file_url": file_url,
                "file_type": file_type,
                "file_size": file_size,
                "thumbnail_url": thumbnail_url,
                "blur_url": blur_url,
                "duration": duration,
            }

        except Exception as e:
            logger.error(f"Error saving profile file: {e}")
            if temp_path.exists():
                temp_path.unlink()
            raise_error(
                ErrorCode.FILE_UPLOAD_ERROR,
                "Не удалось загрузить файл",
                field="file",
                http_status=500,
            )

    async def save_chat_file(
        self,
        file: UploadFile,
        file_type: str,
        chat_id: int,
        user_id: int,
        request: Optional[Request] = None,
    ) -> dict:
        """Сохраняет файл чата"""
        import shutil

        from services.image_processor import image_processor

        file_ext = os.path.splitext(file.filename)[1]
        file_id = str(uuid.uuid4())
        filename = f"{file_id}{file_ext}"
        temp_path = self.get_chat_upload_path(chat_id, "temp", filename)
        try:
            async with aiofiles.open(temp_path, "wb") as f:
                content = await file.read()
                await f.write(content)
            file_size = len(content)
            duration = None
            thumbnail_url = None
            if file_type == "voice":
                converted_path = await audio_converter.convert_to_m4a(temp_path)
                if converted_path:
                    # Целевая директория для голосовых
                    target_dir = self.UPLOAD_DIR / "chats" / str(chat_id) / "voice"
                    target_dir.mkdir(parents=True, exist_ok=True)
                    target_path = target_dir / converted_path.name
                    shutil.move(str(converted_path), str(target_path))
                    file_size = target_path.stat().st_size
                    duration = await audio_converter.get_audio_duration(target_path)
                    filename = converted_path.name
                    # Удаляем временный файл
                    if temp_path.exists():
                        temp_path.unlink()
                    file_url = f"/uploads/chats/{chat_id}/voice/{filename}"
                else:
                    raise_error(
                        ErrorCode.FILE_UPLOAD_ERROR,
                        "Не удалось обработать аудиофайл",
                        field="file",
                        http_status=500,
                    )
            elif file_type == "image":
                base_url = str(request.base_url).rstrip("/") if request else ""
                if base_url.startswith("http://"):
                    base_url = base_url.replace("http://", "https://")
                result = await image_processor.process_chat_image(
                    input_path=temp_path, chat_id=chat_id, file_id=file_id, base_url=base_url
                )
                file_url = result["original_url"]
                thumbnail_url = result["thumbnail_url"]
                file_size = result["file_size"]
                # Удаляем временный файл
                if temp_path.exists():
                    temp_path.unlink()
            else:
                file_url = f"/uploads/chats/{chat_id}/{file_type}s/{filename}"
                # Удаляем временный файл
                if temp_path.exists():
                    temp_path.unlink()
            logger.info(f"Chat file saved: {file_url}, size: {file_size} bytes")
            return {
                "file_id": file_id,
                "file_url": file_url,
                "file_type": file_type,
                "file_size": file_size,
                "thumbnail_url": thumbnail_url,
                "duration": duration,
            }
        except Exception as e:
            logger.error(f"Error saving chat file: {e}")
            if temp_path.exists():
                temp_path.unlink()
            raise_error(
                ErrorCode.FILE_UPLOAD_ERROR,
                "Не удалось загрузить файл",
                field="file",
                http_status=500,
            )

    # ==================== УДАЛЕНИЕ ====================

    async def delete_file(self, file_path: Path) -> bool:
        """Удалить файл"""
        try:
            if file_path.exists():
                file_path.unlink()
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete file {file_path}: {e}")
            return False

    def file_exists(self, file_path: Path) -> bool:
        """Проверить существование файла"""
        return file_path.exists()


# Создаём единственный экземпляр
file_storage = FileStorageService()
