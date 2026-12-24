"""Типизированные ошибки хранилища диалогов (без раскрытия чужих сущностей и внутренних путей)."""
from __future__ import annotations


class ConversationStoreError(Exception):
    """Базовая ошибка модуля хранения диалогов."""


class ConversationValidationError(ConversationStoreError):
    """Некорректные входные данные (пустой/слишком длинный текст, неверный role/kind, id <= 0 и т.д.)."""


class ConversationNotFoundError(ConversationStoreError):
    """Объект не найден или не принадлежит указанному проекту."""


class ConversationConflictError(ConversationStoreError):
    """Конфликт повторного запроса (тот же client_id с другим содержимым/параметрами)."""
