import asyncio
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, ImageFilter

from core.logger import logger
from services.file_storage import file_storage

# Глобальный пул процессов для CPU-bound операций
PROCESS_POOL = ProcessPoolExecutor(max_workers=4)


class ImageProcessorService:
    """Сервис для обработки изображений: сжатие, превью, блюр (в процессах)"""

    @staticmethod
    def get_blur_url(original_url: Optional[str]) -> Optional[str]:
        """
        Преобразует URL оригинала в URL блюра.

        Пример:
        /uploads/profiles/123/images/abc123.jpg
        → /uploads/profiles/123/blur/abc123_blur.jpg
        """
        if not original_url:
            return None

        blur_url = original_url.replace("/images/", "/blur/")

        # Добавляем _blur перед расширением, если ещё нет
        if not blur_url.endswith("_blur.jpg"):
            base = blur_url.rsplit(".", 1)[0]
            blur_url = f"{base}_blur.jpg"

        return blur_url

    @staticmethod
    async def process_profile_image(
        input_path: Path, user_id: int, file_id: str, base_url: str = "", create_blur: bool = True
    ) -> dict:
        """
        Полная обработка изображения профиля:
        - Сжатие оригинала
        - Создание превью (300x300)
        - Создание блюра (только если create_blur=True)
        Returns:
            dict: {
                "original_url": str,
                "thumbnail_url": str,
                "blur_url": str (None если create_blur=False),
                "file_size": int,
                "output_path": Path
            }
        """
        try:
            img = Image.open(input_path)
            img = ImageProcessorService._convert_to_rgb(img)
            # Путь для сжатого оригинала
            output_path = file_storage.get_profile_upload_path(user_id, "images", f"{file_id}.jpg")
            # Сжатие оригинала
            img, original_size = await ImageProcessorService._compress_original(img, output_path)
            # Создание превью
            thumbnail_url = await ImageProcessorService._create_profile_thumbnail(
                img, user_id, file_id, base_url
            )
            # Создание блюра только если нужно
            blur_url = None
            if create_blur:
                blur_url = await ImageProcessorService._create_profile_blur(
                    output_path, user_id, file_id, base_url
                )
            original_url = f"{base_url}/uploads/profiles/{user_id}/images/{file_id}.jpg"
            return {
                "original_url": original_url,
                "thumbnail_url": thumbnail_url,
                "blur_url": blur_url,
                "file_size": original_size,
                "output_path": output_path,
            }
        except Exception as e:
            logger.error(f"Failed to process profile image: {e}")
            raise

    @staticmethod
    async def process_chat_image(
        input_path: Path, chat_id: int, file_id: str, base_url: str = ""
    ) -> dict:
        """Обработка изображения для чата"""
        try:
            img = Image.open(input_path)
            img = ImageProcessorService._convert_to_rgb(img)
            output_path = file_storage.get_chat_upload_path(chat_id, "images", f"{file_id}.jpg")
            img, original_size = await ImageProcessorService._compress_original(img, output_path)
            thumbnail_url = await ImageProcessorService._create_chat_thumbnail(
                img, chat_id, file_id, base_url
            )
            original_url = f"{base_url}/uploads/chats/{chat_id}/images/{file_id}.jpg"

            return {
                "original_url": original_url,
                "thumbnail_url": thumbnail_url,
                "file_size": original_size,
                "output_path": output_path,
            }
        except Exception as e:
            logger.error(f"Failed to process chat image: {e}")
            raise

    @staticmethod
    def _convert_to_rgb(img: Image.Image) -> Image.Image:
        """Конвертирует изображение в RGB формат"""
        if img.mode in ("RGBA", "LA", "P"):
            background = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode == "P":
                img = img.convert("RGBA")
            background.paste(img, mask=img.split()[-1] if img.mode == "RGBA" else None)
            return background
        elif img.mode != "RGB":
            return img.convert("RGB")
        return img

    @staticmethod
    async def _compress_original(
        img: Image.Image, output_path: Path, quality: int = 85
    ) -> Tuple[Image.Image, int]:
        """Сжимает оригинальное изображение в отдельном процессе"""
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            PROCESS_POOL, ImageProcessorService._compress_sync, img, output_path, quality
        )
        return result

    @staticmethod
    def _compress_sync(
        img: Image.Image, output_path: Path, quality: int
    ) -> Tuple[Image.Image, int]:
        """Синхронное сжатие (выполняется в процессе)"""
        original_size = max(img.size)
        if original_size > 1920:
            ratio = 1920 / original_size
            new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
            img.thumbnail(new_size, Image.LANCZOS)
        img.save(output_path, "JPEG", quality=quality, optimize=True)
        file_size = output_path.stat().st_size
        return img, file_size

    @staticmethod
    async def _create_profile_thumbnail(
        img: Image.Image, user_id: int, file_id: str, base_url: str
    ) -> str:
        """Создаёт превью для профиля в отдельном процессе"""
        thumbnail_path = file_storage.get_profile_thumbnail_path(user_id, f"{file_id}_thumb.jpg")
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            PROCESS_POOL, ImageProcessorService._create_thumbnail_sync, img, thumbnail_path
        )
        return f"{base_url}/uploads/profiles/{user_id}/thumbnails/{file_id}_thumb.jpg"

    @staticmethod
    async def _create_chat_thumbnail(
        img: Image.Image, chat_id: int, file_id: str, base_url: str
    ) -> str:
        """Создаёт превью для чата в отдельном процессе"""
        thumbnail_path = file_storage.get_chat_thumbnail_path(chat_id, f"{file_id}_thumb.jpg")
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            PROCESS_POOL, ImageProcessorService._create_thumbnail_sync, img, thumbnail_path
        )
        return f"{base_url}/uploads/chats/{chat_id}/thumbnails/{file_id}_thumb.jpg"

    @staticmethod
    def _create_thumbnail_sync(img: Image.Image, output_path: Path, size: int = 300):
        """Синхронное создание превью (выполняется в процессе)"""
        thumbnail = img.copy()
        thumbnail.thumbnail((size, size), Image.LANCZOS)
        thumbnail.save(output_path, "JPEG", quality=85, optimize=True)

    @staticmethod
    async def _create_profile_blur(
        input_path: Path, user_id: int, file_id: str, base_url: str, blur_radius: int = 20
    ) -> Optional[str]:
        """Создаёт заблюренную версию изображения для профиля в отдельном процессе"""
        blur_path = file_storage.get_profile_blur_path(user_id, f"{file_id}_blur.jpg")
        loop = asyncio.get_event_loop()
        success = await loop.run_in_executor(
            PROCESS_POOL,
            ImageProcessorService._create_blur_sync,
            input_path,
            blur_path,
            blur_radius,
        )
        if success:
            return f"{base_url}/uploads/profiles/{user_id}/blur/{file_id}_blur.jpg"
        return None

    @staticmethod
    def _create_blur_sync(input_path: Path, output_path: Path, blur_radius: int) -> bool:
        """Синхронное создание блюра (выполняется в процессе)"""
        try:
            img = Image.open(input_path)
            img = ImageProcessorService._convert_to_rgb(img)

            # Уменьшаем для ускорения
            if max(img.size) > 800:
                ratio = 800 / max(img.size)
                new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
                img.thumbnail(new_size, Image.LANCZOS)

            blurred = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))
            blurred.save(output_path, "JPEG", quality=60, optimize=True)
            return True
        except Exception as e:
            logger.error(f"Blur creation failed: {e}")
            return False


# Создаём экземпляр
image_processor = ImageProcessorService()


async def shutdown_process_pool():
    """Вызови при завершении приложения"""
    PROCESS_POOL.shutdown(wait=True)
