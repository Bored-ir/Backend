from datetime import datetime, timezone
from time import time

from django.conf import settings
from django.db.models import Q
from redis import Redis

from boards.models import Board, Workspace


class RecentService:
    LIMIT = 20

    @staticmethod
    def _redis():
        return Redis.from_url(settings.CELERY_BROKER_URL, decode_responses=True)

    @classmethod
    def touch(cls, user_id, kind, object_id):
        key = f"user:{user_id}:recent:{kind}"
        client = cls._redis()
        timestamp = time()
        client.zadd(key, {str(object_id): timestamp})
        client.zremrangebyrank(key, 0, -cls.LIMIT - 1)
        return datetime.fromtimestamp(timestamp, tz=timezone.utc)

    @classmethod
    def get(cls, user, kind, limit=20):
        client = cls._redis()
        recent_entries = client.zrevrange(
            f"user:{user.pk}:recent:{kind}", 0, limit - 1, withscores=True
        )
        if not recent_entries:
            return []
        ids = [object_id for object_id, _ in recent_entries]
        if kind == "boards":
            visible = (
                Board.objects.filter(Q(owner=user) | Q(memberships__user=user))
                .filter(pk__in=ids)
                .select_related("workspace")
            )
        else:
            visible = (
                Workspace.objects.filter(pk__in=ids)
                .filter(
                    Q(owner=user)
                    | Q(boards__owner=user)
                    | Q(boards__memberships__user=user)
                )
                .distinct()
            )
        by_id = {str(item.pk): item for item in visible}
        recent_objects = []
        for object_id, score in recent_entries:
            item = by_id.get(object_id)
            if item is not None:
                item.visited_at = datetime.fromtimestamp(score, tz=timezone.utc)
                recent_objects.append(item)
        return recent_objects

