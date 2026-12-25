from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError

from api.chart_cache import ChartCache
from api.main import create_app
from api.public_catalog import load_public_catalog


class RedisStub:
    def __init__(self):
        self.entries = {}
        self.available = True
        self.closed = False

    def get(self, key):
        if not self.available:
            raise ConnectionError('unavailable')
        return self.entries.get(key)

    def set(self, key, value, *, ex):
        assert ex == 900
        self.entries[key] = value

    def close(self):
        self.closed = True


def test_chart_reuses_redis_image_then_draws_when_redis_is_down(monkeypatch):
    redis = RedisStub()
    monkeypatch.setenv('MARS_REDIS_URL', 'redis://127.0.0.1:6379/0')
    monkeypatch.setattr('api.chart_cache.Redis.from_url', lambda *a, **kw: redis)
    rendered = []

    def draw(catalog, chart, selected):
        rendered.append((chart, selected))
        return b'chart data'

    monkeypatch.setattr('api.catalog_charts.render_catalog_chart', draw)
    with TestClient(create_app()) as client:
        url = '/api/catalog?chart=latitude&type=SP'
        assert client.get(url).content == client.get(url).content == b'chart data'
        assert rendered == [('latitude', 'SP')]
        redis.available = False
        response = client.get(url)
        assert response.status_code == 200
        assert response.headers['Content-Type'] == 'image/png'
        assert response.content == b'chart data'
        assert rendered == [('latitude', 'SP'), ('latitude', 'SP')]
    assert redis.closed


def test_catalog_correction_and_filter_use_different_keys(monkeypatch):
    redis = RedisStub()
    monkeypatch.setattr('api.chart_cache.Redis.from_url', lambda *a, **kw: redis)
    original = load_public_catalog()
    corrected = original.model_copy(deep=True)
    corrected.records[0].latitude = 4.5
    first = ChartCache('redis://127.0.0.1:6379/0', original)
    second = ChartCache('redis://127.0.0.1:6379/0', corrected)

    assert first.render('latitude', 'SP', lambda: b'original') == b'original'
    assert first.render('latitude', 'FL', lambda: b'other type') == b'other type'
    assert second.render('latitude', 'SP', lambda: b'corrected') == b'corrected'
    assert len(redis.entries) == 3

def test_concurrent_chart_misses_share_one_render(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier, local
    first_read = Barrier(8, timeout=8)
    state = local()
    redis = RedisStub()
    read = redis.get

    def get(key):
        result = read(key)
        if not getattr(state, 'checked', False):
            state.checked = True
            first_read.wait()
        return result

    monkeypatch.setattr(redis, 'get', get)
    monkeypatch.setattr('api.chart_cache.Redis.from_url', lambda *a, **kw: redis)
    cache = ChartCache('redis://localhost', load_public_catalog())
    draws = []

    def draw():
        draws.append(1)
        return b'png'

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(lambda _: cache.render('latitude', 'SL', draw), range(8))) == [b'png'] * 8
    assert len(draws) == 1
