# ADR 004: Local media and JSON-backed semantic embeddings

- **Status:** Observed in current source
- **Evidence:** `compose.yaml`, `config/settings.py`, `boards/models.py`, `boards/services/embedding_service.py`, `boards/services/semantic_search_service.py`

## Observed decision

Uploaded profile files, card attachments, and board backgrounds use Django media storage mounted on a Docker volume in the provided Compose setup. Card embeddings are stored as JSON arrays. The backend calls an OpenAI-compatible external embedding API and calculates cosine similarity in Python over embeddings for one board.

## Consequences

The media volume must be persisted and backed up independently of the database. Embeddings and search require the configured external API. Search can process all matching board embeddings in application memory/CPU batches. The dependency list includes `pgvector`, but the implementation does not use PostgreSQL vector operations.
