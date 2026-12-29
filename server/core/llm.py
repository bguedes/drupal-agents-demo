"""Fabrique des modèles : un serveur à l'API compatible OpenAI (LM Studio par défaut, voir config.LLM_BASE_URL)."""
from __future__ import annotations

from functools import lru_cache

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from . import config


@lru_cache
def chat_model() -> ChatOpenAI:
    return ChatOpenAI(model=config.LLM_MODEL, base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY,
                      temperature=0, timeout=300)


@lru_cache
def embedding_model() -> OpenAIEmbeddings:
    # check_embedding_ctx_length=False : envoie le texte brut (les serveurs locaux n'acceptent pas les tokens tiktoken)
    return OpenAIEmbeddings(model=config.EMBED_MODEL, base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY,
                            check_embedding_ctx_length=False)
