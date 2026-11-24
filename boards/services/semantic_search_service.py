
import logging
import math

from django.conf import settings
from django.db.models import Q

from rest_framework.exceptions import APIException

from boards.models import Card, CardEmbedding
from boards.services.embedding_service import generate_embedding


logger = logging.getLogger(__name__)


class SemanticSearchUnavailable(APIException):
    status_code = 503
    default_detail = "Semantic search is temporarily unavailable."
    default_code = "semantic_search_unavailable"


class SemanticSearchService:
    """
    Semantic search for Kanban cards using JSONField embeddings.

    Search process:
    1. Generate an embedding for the user's query.
    2. Retrieve embeddings belonging to the selected board.
    3. Apply the requested card filters.
    4. Calculate cosine similarity in Python.
    5. Sort cards by similarity.
    6. Return the closest 50% of matching cards.

    This implementation does not require pgvector or database migrations.
    """

    RESULT_PERCENTAGE = 0.50
    DEFAULT_MIN_SIMILARITY = 0.0

    # -----------------------------------------------------
    # CONFIGURATION
    # -----------------------------------------------------

    @classmethod
    def _get_result_percentage(cls):
        """
        Optional Django setting:
            SEMANTIC_SEARCH_RESULT_PERCENTAGE = 0.5

        Must be greater than 0 and less than or equal to 1.
        """

        value = getattr(
            settings,
            "SEMANTIC_SEARCH_RESULT_PERCENTAGE",
            cls.RESULT_PERCENTAGE,
        )

        try:
            value = float(value)
        except (TypeError, ValueError):
            value = cls.RESULT_PERCENTAGE

        if not math.isfinite(value) or not 0 < value <= 1:
            logger.warning(
                "[SEMANTIC SEARCH] Invalid result percentage: %r. "
                "Using default=%s",
                value,
                cls.RESULT_PERCENTAGE,
            )
            return cls.RESULT_PERCENTAGE

        return value

    @classmethod
    def _get_min_similarity(cls):
        """
        Optional Django setting:
            SEMANTIC_SEARCH_MIN_SIMILARITY = 0.0

        The value must be between -1 and 1.
        """

        value = getattr(
            settings,
            "SEMANTIC_SEARCH_MIN_SIMILARITY",
            cls.DEFAULT_MIN_SIMILARITY,
        )

        try:
            value = float(value)
        except (TypeError, ValueError):
            value = cls.DEFAULT_MIN_SIMILARITY

        if not math.isfinite(value) or not -1.0 <= value <= 1.0:
            logger.warning(
                "[SEMANTIC SEARCH] Invalid minimum similarity: %r. "
                "Using default=%s",
                value,
                cls.DEFAULT_MIN_SIMILARITY,
            )
            return cls.DEFAULT_MIN_SIMILARITY

        return value

    @staticmethod
    def _get_embedding_model():
        """
        Uses the same model that generates card embeddings.
        """

        model_name = getattr(
            settings,
            "AI_EMBEDDING_MODEL",
            None,
        )

        if not model_name:
            raise SemanticSearchUnavailable(
                "AI embedding model is not configured."
            )

        return model_name

    # -----------------------------------------------------
    # VECTOR VALIDATION
    # -----------------------------------------------------

    @staticmethod
    def _normalize_vector(vector):
        """
        Converts a JSON embedding into a valid Python float list.

        Invalid, empty, non-numeric and non-finite vectors
        are rejected.
        """

        if not isinstance(vector, (list, tuple)) or not vector:
            return None

        try:
            normalized = [
                float(value)
                for value in vector
            ]
        except (TypeError, ValueError, OverflowError):
            return None

        if not all(math.isfinite(value) for value in normalized):
            return None

        return normalized

    # -----------------------------------------------------
    # COSINE SIMILARITY
    # -----------------------------------------------------

    @staticmethod
    def _cosine_similarity(vector_a, vector_b):
        """
        Calculates cosine similarity between two vectors.

        Returns a value between -1 and 1.

        Returns None if vectors are invalid or incompatible.
        """

        if len(vector_a) != len(vector_b):
            return None

        dot_product = sum(
            a * b
            for a, b in zip(vector_a, vector_b)
        )

        magnitude_a = math.sqrt(
            sum(value * value for value in vector_a)
        )

        magnitude_b = math.sqrt(
            sum(value * value for value in vector_b)
        )

        if magnitude_a == 0 or magnitude_b == 0:
            return None

        similarity = dot_product / (
            magnitude_a * magnitude_b
        )

        return max(-1.0, min(1.0, similarity))

    # -----------------------------------------------------
    # QUERY EMBEDDING
    # -----------------------------------------------------

    @classmethod
    def _generate_query_embedding(cls, query):
        """
        Generates an embedding for the search query.

        Reuses the existing embedding_service.py implementation.
        """

        if not query or not query.strip():
            raise ValueError(
                "Search query cannot be empty."
            )

        logger.info(
            "[SEMANTIC SEARCH] Generating query embedding. "
            "query_length=%s",
            len(query),
        )

        try:
            vector = generate_embedding(query)

        except Exception as exc:
            logger.exception(
                "[SEMANTIC SEARCH] Query embedding generation failed."
            )

            raise SemanticSearchUnavailable() from exc

        vector = cls._normalize_vector(vector)

        if vector is None:
            logger.error(
                "[SEMANTIC SEARCH] Generated query embedding is invalid."
            )

            raise SemanticSearchUnavailable(
                "The embedding provider returned an invalid vector."
            )

        expected_dimensions = getattr(
            settings,
            "AI_EMBEDDING_DIMENSIONS",
            None,
        )

        if (
            expected_dimensions is not None
            and len(vector) != expected_dimensions
        ):
            logger.error(
                "[SEMANTIC SEARCH] Query embedding dimension mismatch. "
                "expected=%s actual=%s",
                expected_dimensions,
                len(vector),
            )

            raise SemanticSearchUnavailable(
                "The generated embedding has an unexpected dimension."
            )

        logger.info(
            "[SEMANTIC SEARCH] Query embedding generated. "
            "dimensions=%s",
            len(vector),
        )

        return vector

    # -----------------------------------------------------
    # CARD FILTERS
    # -----------------------------------------------------

    @staticmethod
    def _apply_card_filters(queryset, filters):
        """
        Applies the existing board card filters.

        Supported:
            priority
            label
            story_point
        """

        filters = filters or {}

        priority = filters.get("priority")

        if priority:
            queryset = queryset.filter(
                priority=priority,
            )

        story_point = filters.get("story_point")

        if story_point is not None:
            queryset = queryset.filter(
                story_point=story_point,
            )

        label = filters.get("label")

        if label:
            label_query = Q(
                labels__name__iexact=str(label),
            )

            # Also support a numeric label ID.
            if str(label).isdigit():
                label_query |= Q(
                    labels__id=int(label),
                )

            queryset = queryset.filter(
                label_query,
            )

        return queryset.distinct()

    # -----------------------------------------------------
    # RETRIEVE BOARD EMBEDDINGS
    # -----------------------------------------------------

    @classmethod
    def _get_board_embeddings(
        cls,
        board_id,
        model_name,
        filters=None,
    ):
        """
        Retrieves embeddings only for cards belonging to
        the requested board.

        Excludes:
            - Archived cards.
            - Cards in archived lists.
            - Embeddings generated using another model.
        """

        cards_queryset = Card.objects.filter(
            board_id=board_id,
            board_list__board_id=board_id,
            is_archived=False,
            board_list__is_archived=False,
        )

        cards_queryset = cls._apply_card_filters(
            cards_queryset,
            filters,
        )

        embeddings_queryset = CardEmbedding.objects.filter(
            card_id__in=cards_queryset.values("id"),
            model_name=model_name,
        ).values_list(
            "card_id",
            "embedding",
        )

        logger.info(
            "[SEMANTIC SEARCH] Retrieving board embeddings. "
            "board_id=%s model=%s",
            board_id,
            model_name,
        )

        return embeddings_queryset

    # -----------------------------------------------------
    # SEARCH
    # -----------------------------------------------------

    @classmethod
    def search_cards(
        cls,
        board_id,
        query,
        filters=None,
        min_similarity=None,
    ):
        """
        Searches cards semantically within one board.

        Returns:
            List[Card]: The closest percentage of matching cards,
            ordered by descending cosine similarity.

        The percentage is calculated after filtering and
        minimum similarity checks.

        Raises:
            ValueError: Invalid search input.
            SemanticSearchUnavailable: Embedding provider failure.
        """

        if not board_id:
            raise ValueError(
                "board_id is required."
            )

        if not isinstance(query, str) or not query.strip():
            raise ValueError(
                "A non-empty search query is required."
            )

        min_similarity = (
            cls._get_min_similarity()
            if min_similarity is None
            else float(min_similarity)
        )

        if (
            not math.isfinite(min_similarity)
            or not -1.0 <= min_similarity <= 1.0
        ):
            raise ValueError(
                "min_similarity must be between -1 and 1."
            )

        result_percentage = cls._get_result_percentage()
        model_name = cls._get_embedding_model()

        logger.info(
            "[SEMANTIC SEARCH] Starting search. "
            "board_id=%s percentage=%s min_similarity=%s",
            board_id,
            result_percentage,
            min_similarity,
        )

        # -------------------------------------------------
        # 1. Generate search embedding
        # -------------------------------------------------

        query_vector = cls._generate_query_embedding(
            query.strip(),
        )

        # -------------------------------------------------
        # 2. Retrieve embeddings belonging to this board
        # -------------------------------------------------

        embeddings = cls._get_board_embeddings(
            board_id=board_id,
            model_name=model_name,
            filters=filters,
        )

        # -------------------------------------------------
        # 3. Calculate cosine similarity
        # -------------------------------------------------

        ranked_cards = []

        valid_embeddings = 0
        invalid_embeddings = 0
        incompatible_embeddings = 0

        for card_id, stored_embedding in embeddings.iterator(
            chunk_size=500,
        ):
            card_vector = cls._normalize_vector(
                stored_embedding,
            )

            if card_vector is None:
                invalid_embeddings += 1
                continue

            if len(card_vector) != len(query_vector):
                incompatible_embeddings += 1
                continue

            similarity = cls._cosine_similarity(
                query_vector,
                card_vector,
            )

            if similarity is None:
                invalid_embeddings += 1
                continue

            valid_embeddings += 1

            if similarity < min_similarity:
                continue

            ranked_cards.append(
                (card_id, similarity)
            )

        # -------------------------------------------------
        # 4. Sort by highest similarity
        # -------------------------------------------------

        ranked_cards.sort(
            key=lambda item: (-item[1], item[0]),
        )

        matching_count = len(ranked_cards)

        # -------------------------------------------------
        # 5. Select the closest percentage
        # -------------------------------------------------

        result_count = int(
            matching_count * result_percentage
        )

        selected_cards = ranked_cards[:result_count]

        ranked_card_ids = [
            card_id
            for card_id, similarity in selected_cards
        ]

        logger.info(
            "[SEMANTIC SEARCH] Similarity calculation completed. "
            "board_id=%s valid=%s invalid=%s incompatible=%s "
            "matching=%s percentage=%s selected=%s",
            board_id,
            valid_embeddings,
            invalid_embeddings,
            incompatible_embeddings,
            matching_count,
            result_percentage,
            len(ranked_card_ids),
        )

        if not ranked_card_ids:
            logger.info(
                "[SEMANTIC SEARCH] No cards selected. "
                "board_id=%s matching=%s",
                board_id,
                matching_count,
            )

            return []

        # -------------------------------------------------
        # 6. Retrieve actual Card objects
        # -------------------------------------------------

        cards_queryset = Card.objects.filter(
            id__in=ranked_card_ids,
            board_id=board_id,
            board_list__board_id=board_id,
            is_archived=False,
            board_list__is_archived=False,
        ).select_related(
            "board_list",
            "created_by_user",
            "label_of_done",
        ).prefetch_related(
            "assignees",
            "labels",
        )

        cards_by_id = {
            card.pk: card
            for card in cards_queryset
        }

        # -------------------------------------------------
        # 7. Preserve similarity ordering
        # -------------------------------------------------

        results = [
            cards_by_id[card_id]
            for card_id in ranked_card_ids
            if card_id in cards_by_id
        ]

        logger.info(
            "[SEMANTIC SEARCH] Search completed successfully. "
            "board_id=%s matching=%s returned=%s",
            board_id,
            matching_count,
            len(results),
        )

        return results
