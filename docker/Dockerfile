FROM python:3.12-slim

WORKDIR /app

# === Системные зависимости ===
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    libjpeg-dev \
    zlib1g-dev \
    libopenjp2-7-dev \
    libffi-dev \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# === Копируем зависимости ===
COPY requirements.txt requirements-dev.txt ./

RUN pip install --no-cache-dir --upgrade pip

RUN pip install --no-cache-dir "Pillow==10.4.0"

# Потом основные зависимости
RUN pip install --no-cache-dir -r requirements.txt

ARG BUILD_ENV=production
RUN if [ "$BUILD_ENV" = "development" ]; then \
     pip install --no-cache-dir -r requirements-dev.txt; \
 fi

# === Копируем код ===
COPY . .

# === Создаём непривилегированного пользователя ===
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app

# === Права на директорию для uvicorn --reload ===
# При использовании --reload uvicorn создаёт временные файлы
RUN mkdir -p /app/.watchfiles && chown -R appuser:appuser /app/.watchfiles

USER appuser

# === Запуск ===
# Для разработки: --reload
# Для прода: убери --reload и добавь --workers
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
