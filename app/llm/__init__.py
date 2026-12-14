"""Hosted LLM provider integrations."""

from app.llm.exceptions import LLMConfigurationError

__all__ = ["LLMConfigurationError", "create_chat_model"]


def __getattr__(name: str):
    if name != "create_chat_model":
        raise AttributeError(name)
    from app.llm.provider import create_chat_model

    return create_chat_model
