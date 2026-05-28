import asyncio
import os
from pathlib import Path
from typing import Optional

from core.logger import logger


class AudioConverter:
    """Конвертация аудио в m4a (AAC) для кроссплатформенной совместимости"""

    @staticmethod
    async def convert_to_m4a(
        input_path: Path, output_path: Optional[Path] = None
    ) -> Optional[Path]:
        """
        Конвертирует аудио в m4a (AAC LC)

        Args:
            input_path: путь к исходному файлу
            output_path: путь для сохранения (если None, меняем расширение на .m4a)

        Returns:
            Path к сконвертированному файлу или None при ошибке
        """
        if output_path is None:
            output_path = input_path.with_suffix(".m4a")

        # Формат m4a с AAC кодеком
        cmd = [
            "ffmpeg",
            "-i",
            str(input_path),  # входной файл
            "-c:a",
            "aac",  # кодек AAC
            "-b:a",
            "128k",  # битрейт 128k
            "-movflags",
            "+faststart",  # для веб-оптимизации
            "-y",  # перезаписывать выходной файл
            str(output_path),
        ]

        try:
            # Запускаем FFmpeg в отдельном потоке
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                logger.error(f"FFmpeg error: {stderr.decode()}")
                return None

            logger.info(f"Audio converted: {input_path} -> {output_path}")

            # Удаляем оригинал
            os.unlink(input_path)
            return output_path

        except Exception as e:
            logger.error(f"Audio conversion failed: {e}")
            return None

    @staticmethod
    async def get_audio_duration(file_path: Path) -> Optional[int]:
        """Получить длительность аудио в секундах"""
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(file_path),
        ]

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

            if process.returncode == 0 and stdout:
                duration = float(stdout.decode().strip())
                return int(duration)
            return None
        except Exception as e:
            logger.error(f"Failed to get audio duration: {e}")
            return None


audio_converter = AudioConverter()
