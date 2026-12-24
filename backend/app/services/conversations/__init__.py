"""Публичный интерфейс модуля долговременного хранения диалогов по проектам."""
from app.services.conversations.errors import (
    ConversationConflictError,
    ConversationNotFoundError,
    ConversationStoreError,
    ConversationValidationError,
)
from app.services.conversations.models import (
    ConversationMessageRecord,
    ConversationRecord,
)
from app.services.conversations.store import (
    append_message,
    create_conversation,
    ensure_schema,
    get_context,
    get_conversation,
    get_messages,
    list_conversations,
)

__all__ = [
    "ConversationConflictError",
    "ConversationMessageRecord",
    "ConversationNotFoundError",
    "ConversationRecord",
    "ConversationStoreError",
    "ConversationValidationError",
    "append_message",
    "create_conversation",
    "ensure_schema",
    "get_context",
    "get_conversation",
    "get_messages",
    "list_conversations",
]
