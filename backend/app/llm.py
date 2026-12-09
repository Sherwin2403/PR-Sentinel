from langchain_ollama import ChatOllama
from app.config import settings


def get_llm():
    return ChatOllama(
        model=settings.MODEL_NAME,
        base_url=settings.OLLAMA_BASE_URL,
        temperature=settings.MODEL_TEMPERATURE,
        num_ctx=settings.MODEL_CONTEXT_SIZE,
    )


llm = get_llm()
