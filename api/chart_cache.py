"""Share rendered catalog charts between API processes through Redis."""

from collections.abc import Callable
from hashlib import sha256

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from api.schemas import Catalog, SlideType


class ChartCache:
    def __init__(self, url: str, catalog: Catalog):
        self.client = Redis.from_url(url, socket_connect_timeout=0.3, socket_timeout=0.3,
                                     retry=Retry(NoBackoff(), 0))
        digest = sha256(catalog.model_dump_json().encode('utf-8')).hexdigest()
        self.prefix = f'mars:catalog-chart:v1:{digest}'

    def render(self, chart: str, selected: SlideType | None, draw: Callable[[], bytes]) -> bytes:
        key = f'{self.prefix}:{chart}:{selected or "all"}'
        try:
            cached = self.client.get(key)
        except RedisError:
            return draw()
        if cached is not None:
            return cached

        image = draw()
        try:
            self.client.set(key, image, ex=900)
        except RedisError:
            pass
        return image

    def close(self) -> None:
        self.client.close()
