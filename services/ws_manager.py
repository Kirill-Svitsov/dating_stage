import asyncio
import json
from typing import Dict, Optional, Set

import redis.asyncio as redis
from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder

from core.logger import logger


class RedisWebSocketManager:
    """
    Менеджер WebSocket подключений с поддержкой Redis Pub/Sub
    для работы в распределённой среде (несколько инстансов приложения).
    """

    def __init__(self, redis_url: str = "redis://redis:6379/0"):
        self.redis_url = redis_url
        self.redis: Optional[redis.Redis] = None
        self.pubsub: Optional[redis.client.PubSub] = None

        # Локальное хранилище подключений: user_id -> WebSocket
        self.connections: Dict[int, WebSocket] = {}

        # Подписки на чаты: chat_id -> set of user_id
        self.chat_subscriptions: Dict[int, Set[int]] = {}

        # Флаг и задача для фонового прослушивания Redis
        self._listen_task: Optional[asyncio.Task] = None
        self._listening: bool = False

    async def init_redis(self):
        """Инициализация Redis подключения"""
        if not self.redis:
            self.redis = redis.from_url(self.redis_url, encoding="utf-8", decode_responses=True)
            logger.info(f"Подключено к Redis: {self.redis_url}")

    async def connect(self, websocket: WebSocket, user_id: int):
        """Подключение нового пользователя"""
        self.connections[user_id] = websocket
        logger.info(f"Пользователь {user_id} подключился к WebSocket")
        if not self._listening:
            await self._start_redis_listener()

    def disconnect(self, user_id: int):
        """Отключение пользователя"""
        if user_id in self.connections:
            del self.connections[user_id]
            logger.info(f"Пользователь {user_id} отключился от WebSocket")
        for chat_id in list(self.chat_subscriptions.keys()):
            if user_id in self.chat_subscriptions[chat_id]:
                self.chat_subscriptions[chat_id].discard(user_id)
                if not self.chat_subscriptions[chat_id]:
                    del self.chat_subscriptions[chat_id]

    async def subscribe_to_chat(self, user_id: int, chat_id: int):
        """Подписка пользователя на чат"""
        if chat_id not in self.chat_subscriptions:
            self.chat_subscriptions[chat_id] = set()
        self.chat_subscriptions[chat_id].add(user_id)
        logger.info(f"Пользователь {user_id} подписан на чат {chat_id}")

    async def unsubscribe_from_chat(self, user_id: int, chat_id: int):
        """Отписка пользователя от чата"""
        if chat_id in self.chat_subscriptions:
            self.chat_subscriptions[chat_id].discard(user_id)
            if not self.chat_subscriptions[chat_id]:
                del self.chat_subscriptions[chat_id]
            logger.info(f"Пользователь {user_id} отписан от чата {chat_id}")

    async def send_to_user(self, user_id: int, message: dict):
        """Отправить уведомление конкретному пользователю, если он подключён."""
        websocket = self.connections.get(user_id)
        if websocket:
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Ошибка отправки уведомления пользователю {user_id}: {e}")
                self.disconnect(user_id)

    async def notify_user(self, user_id: int, message: dict):
        """Отправить уведомление пользователю через Redis Pub/Sub."""
        await self.init_redis()
        payload = {**message}
        channel = f"user:{user_id}"
        await self.redis.publish(channel, json.dumps(jsonable_encoder(payload)))

    async def broadcast_to_chat(
        self, chat_id: int, message: dict, exclude_user_id: Optional[int] = None
    ):
        """
        Рассылка сообщения всем подписчикам чата.
        Публикует в Redis, чтобы сообщение увидели все инстансы приложения.
        """
        await self.init_redis()
        # Подготавливаем полезную нагрузку
        payload = {**message, "exclude_user_id": exclude_user_id}
        # Публикуем в Redis канал чата
        channel = f"chat:{chat_id}"
        await self.redis.publish(channel, json.dumps(jsonable_encoder(payload)))
        logger.debug(f"Опубликовано в {channel}: {payload}")
        # Оптимизация: сразу отправляем локальным пользователям на этом инстансе
        # (чтобы не ждать обратного сообщения из Redis для самого себя)
        for user_id in self.chat_subscriptions.get(chat_id, set()):
            if user_id == exclude_user_id:
                continue
            websocket = self.connections.get(user_id)
            if websocket:
                try:
                    await websocket.send_json(message)
                except Exception as e:
                    logger.error(f"Ошибка отправки сообщения пользователю {user_id}: {e}")
                    self.disconnect(user_id)

    async def _start_redis_listener(self):
        """Запуск фоновой задачи для прослушивания Redis Pub/Sub"""
        if self._listening:
            return
        await self.init_redis()
        self.pubsub = self.redis.pubsub()
        # Подписываемся на все каналы чатов и уведомлений пользователей
        await self.pubsub.psubscribe("chat:*")
        await self.pubsub.psubscribe("user:*")
        self._listening = True
        # Запускаем фоновую задачу
        self._listen_task = asyncio.create_task(self._listen_to_redis())
        logger.info("Запущен слушатель Redis Pub/Sub")

    async def _listen_to_redis(self):
        """
        Фоновая задача: слушает сообщения из Redis и рассылает их
        локальным подключённым пользователям.
        """
        try:
            while self._listening:
                try:
                    # Ждём сообщение с таймаутом, чтобы можно было корректно завершиться
                    message = await self.pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=1.0
                    )

                    if message and message["type"] == "pmessage":
                        await self._handle_redis_message(message)

                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"Ошибка при чтении из Redis: {e}")
                    await asyncio.sleep(1)  # Небольшая пауза перед повтором

        finally:
            # Корректное завершение
            if self.pubsub:
                await self.pubsub.punsubscribe()
                await self.pubsub.close()
            self._listening = False
            logger.info("Слушатель Redis Pub/Sub остановлен")

    async def _handle_redis_message(self, message: dict):
        """Обработка входящего сообщения из Redis"""
        try:
            channel = message["channel"]
            data = json.loads(message["data"])

            if channel.startswith("chat:"):
                chat_id = int(channel.split(":")[1])
                exclude_user_id = data.pop("exclude_user_id", None)

                for user_id in self.chat_subscriptions.get(chat_id, set()):
                    if user_id == exclude_user_id:
                        continue

                    websocket = self.connections.get(user_id)
                    if websocket:
                        try:
                            client_message = {
                                k: v for k, v in data.items() if k != "exclude_user_id"
                            }
                            await websocket.send_json(client_message)
                        except Exception as e:
                            logger.error(f"Ошибка отправки пользователю {user_id} из Redis: {e}")
                            self.disconnect(user_id)

            elif channel.startswith("user:"):
                user_id = int(channel.split(":")[1])
                websocket = self.connections.get(user_id)
                if websocket:
                    try:
                        await websocket.send_json(data)
                    except Exception as e:
                        logger.error(
                            f"Ошибка отправки уведомления пользователю {user_id} из Redis: {e}"
                        )
                        self.disconnect(user_id)

        except Exception as e:
            logger.error(f"Ошибка обработки сообщения Redis: {e}")

    def get_online_users_in_chat(self, chat_id: int) -> list:
        """Возвращает список онлайн-пользователей в чате (только на этом инстансе)"""
        return list(self.chat_subscriptions.get(chat_id, set()))

    async def shutdown(self):
        """Корректное завершение работы менеджера"""
        self._listening = False

        if self._listen_task:
            self._listen_task.cancel()
            try:
                await self._listen_task
            except asyncio.CancelledError:
                pass

        if self.pubsub:
            await self.pubsub.close()

        if self.redis:
            await self.redis.close()

        logger.info("RedisWebSocketManager завершил работу")


from config import settings  # noqa

manager = RedisWebSocketManager(redis_url=settings.REDIS_URL)
