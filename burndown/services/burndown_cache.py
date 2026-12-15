"""Cache the shared daily-entry rows used by burndown chart and CSV reads."""

from core.cache_helper import CacheHelper


class BurndownCache:
    NAMESPACE = "burndown:entries"

    @classmethod
    def get_entries(cls, *, board_id, sprint_number, params, loader):
        group = {"board_id": board_id, "sprint_number": sprint_number}
        filters = {
            key: params[key]
            for key in ("member_id", "date_from", "date_to")
            if params.get(key) is not None
        }
        return CacheHelper.remember_json(
            namespace=cls.NAMESPACE,
            group=group,
            parameters=filters,
            loader=loader,
        )

    @classmethod
    def invalidate_entries(cls, *, board_id, sprint_number):
        CacheHelper.invalidate_group(
            namespace=cls.NAMESPACE,
            group={"board_id": board_id, "sprint_number": sprint_number},
        )
