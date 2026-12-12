from openai.lib._parsing._completions import type_to_response_format_param

from app.schemas.diagnosis import MaintenanceDiagnosis

GROQ_MODEL = "openai/gpt-oss-20b"
GROQ_BASE_URL = "https://api.groq.com/openai/v1/"
GROQ_CHAT_URL = GROQ_BASE_URL + "chat/completions"
GROQ_TIER = "on_demand"
GROQ_REASONING = frozenset({"low", "medium", "high"})


def diagnosis_response_format() -> dict:
    # Use the same serializer as the pinned OpenAI SDK's Pydantic parse path.
    return type_to_response_format_param(MaintenanceDiagnosis)
