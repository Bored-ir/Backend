"""Cache user-specific retrospective API responses by board."""

from core.cache_helper import CacheHelper


class RetrospectiveCache:
    NAMESPACE = "retrospectives:api"

    @classmethod
    def get_board_retrospectives(cls, *, board_id, user_id, is_admin, loader):
        return CacheHelper.remember_json(
            namespace=cls.NAMESPACE,
            group={"board_id": board_id},
            parameters={
                "endpoint": "board",
                "user_id": user_id,
                "is_admin": is_admin,
            },
            loader=loader,
        )

    @classmethod
    def get_retrospective(
        cls, *, board_id, retrospective_id, user_id, is_admin, loader
    ):
        return CacheHelper.remember_json(
            namespace=cls.NAMESPACE,
            group={"board_id": board_id},
            parameters={
                "endpoint": "detail",
                "retrospective_id": retrospective_id,
                "user_id": user_id,
                "is_admin": is_admin,
            },
            loader=loader,
        )

    @classmethod
    def invalidate_board(cls, board_id):
        CacheHelper.invalidate_group(
            namespace=cls.NAMESPACE,
            group={"board_id": board_id},
        )
