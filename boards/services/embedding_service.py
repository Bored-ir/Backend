
from openai import OpenAI
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

import logging

logger = logging.getLogger(__name__)
def _get_client():
    """
    Creates the AI client using Django settings.
    """

    if not settings.AI_API_KEY:
        raise ImproperlyConfigured(
            "AI_API_KEY is not configured."
        )

    return OpenAI(
        base_url=settings.AI_API_BASE_URL,
        api_key=settings.AI_API_KEY,
    )


def build_card_embedding_text(card):
    """
    Creates the text that will be converted into an embedding.

    Only card title and description are included.
    """

    title = (card.title or "").strip()
    description = (card.description or "").strip()

    return f"""Title: {title}

Description: {description}""".strip()

def generate_embedding(text):
    if not text or not text.strip():
        raise ValueError("Cannot generate an embedding from empty text.")

    logger.info(
        "Preparing embedding request",
        extra={"event": "embedding.provider.started", "model": settings.AI_EMBEDDING_MODEL, "text_length": len(text)},
    )

    try:
        client = _get_client()

        response = client.embeddings.create(
            model=settings.AI_EMBEDDING_MODEL,
            input=text,
        )

        embedding = response.data[0].embedding

        logger.info(
            "Embedding response received",
            extra={"event": "embedding.provider.completed", "dimensions": len(embedding)},
        )

        if len(embedding) != settings.AI_EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"Expected {settings.AI_EMBEDDING_DIMENSIONS} dimensions, "
                f"received {len(embedding)}."
            )

        return embedding

    except Exception:
        logger.exception("[CARD EMBEDDING] AI API request failed.")
        raise
    
def create_card_embedding(card):
    from boards.models import CardEmbedding

    logger.info(
        "Starting card embedding",
        extra={"event": "embedding.started", "card_id": card.pk},
    )

    text = build_card_embedding_text(card)

    logger.info(
        "Embedding text prepared",
        extra={"event": "embedding.text.prepared", "card_id": card.pk, "text_length": len(text)},
    )

    vector = generate_embedding(text)

    embedding, created = CardEmbedding.objects.update_or_create(
        card=card,
        defaults={
            "embedding": vector,
            "model_name": settings.AI_EMBEDDING_MODEL,
            "source_title": card.title,
            "source_description": card.description or "",
        },
    )

    logger.info(
        "Embedding database operation completed",
        extra={"event": "embedding.saved", "card_id": card.pk, "embedding_created": created, "dimensions": len(embedding.embedding)},
    )

    return embedding
