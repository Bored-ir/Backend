"""Cache stable, authenticated board API responses."""

from core.cache_helper import CacheHelper


class BoardCache:
    NAMESPACE = "boards:api"
    OWNED_BOARDS_NAMESPACE = "boards:owned-list"

    @classmethod
    def remember_board_response(
        cls, *, board_id, user_id, endpoint, parameters=None, loader
    ):
        return CacheHelper.remember_json(
            namespace=cls.NAMESPACE,
            group={"board_id": board_id},
            parameters={
                "endpoint": endpoint,
                "user_id": user_id,
                **(parameters or {}),
            },
            loader=loader,
        )

    @classmethod
    def remember_owned_boards(cls, *, user_id, loader):
        return CacheHelper.remember_json(
            namespace=cls.OWNED_BOARDS_NAMESPACE,
            group={"user_id": user_id},
            parameters={"endpoint": "owned-boards", "user_id": user_id},
            loader=loader,
        )

    @classmethod
    def invalidate_board(cls, board_id):
        CacheHelper.invalidate_group(
            namespace=cls.NAMESPACE,
            group={"board_id": board_id},
        )

    @classmethod
    def invalidate_owned_boards(cls, user_id):
        CacheHelper.invalidate_group(
            namespace=cls.OWNED_BOARDS_NAMESPACE,
            group={"user_id": user_id},
        )
