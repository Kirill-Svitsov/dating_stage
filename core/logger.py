import logging
import sys

# ANSI color codes
RESET = "\033[0m"
BLACK = "\033[30m"
RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
BLUE = "\033[34m"
MAGENTA = "\033[35m"
CYAN = "\033[36m"
WHITE = "\033[37m"
BRIGHT_BLACK = "\033[90m"
BRIGHT_RED = "\033[91m"
BRIGHT_GREEN = "\033[92m"
BRIGHT_YELLOW = "\033[93m"
BRIGHT_BLUE = "\033[94m"
BRIGHT_MAGENTA = "\033[95m"
BRIGHT_CYAN = "\033[96m"
BRIGHT_WHITE = "\033[97m"

LEVEL_COLORS = {
    "DEBUG": CYAN,
    "INFO": GREEN,
    "WARNING": YELLOW,
    "ERROR": RED,
    "CRITICAL": BRIGHT_RED,
}


class ColoredFormatter(logging.Formatter):
    """Форматтер с цветным выводом для консоли"""

    def format(self, record):
        levelname = record.levelname
        color = LEVEL_COLORS.get(levelname, RESET)
        record.levelname = f"{color}{levelname}{RESET}"
        return super().format(record)


def setup_logger():
    """Настройка логгера с цветным выводом в консоль"""
    LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
    DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

    # Корневой логгер приложения
    logger = logging.getLogger("dating_app")
    logger.setLevel(logging.DEBUG)

    # Удаляем существующие обработчики, если есть
    if logger.handlers:
        logger.handlers.clear()

    # Консольный обработчик с цветами
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)
    console_formatter = ColoredFormatter(LOG_FORMAT, DATE_FORMAT)
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)

    # Отключаем многословные логи
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.pool").setLevel(logging.WARNING)
    logging.getLogger("alembic").setLevel(logging.WARNING)
    logging.getLogger("redis").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    return logger


# Инициализация
logger = setup_logger()


def get_logger(name: str) -> logging.Logger:
    """Получить дочерний логгер"""
    return logging.getLogger(f"dating_app.{name}")
