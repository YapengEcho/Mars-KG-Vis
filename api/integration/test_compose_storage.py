"""Exercise the optional storage backends in a fresh local Compose project."""

from contextlib import closing
import os
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from urllib.parse import quote

from fastapi.testclient import TestClient
import pytest
from redis import Redis

from api.main import create_app
from api.classifier import prepare_image
from api.image_policy import decode_image
from api.mysql_catalog import import_mysql_catalog
from api.mysql_connection import MySQLConfig, mysql_connection
from api.mysql_recognition import MySQLTaskStore, MySQLWorkerLock
from api.recognition_worker import RecognitionWorker
from api.schemas import Catalog
from api.tests.test_recognition import FakeBinaryScreen, FakeClassifier, credential, png, submit, wait_result


@pytest.mark.skipif(os.getenv('MARS_TEST_COMPOSE_STORAGE') != '1', reason='requires a disposable Compose project')
def test_catalog_chart_cache_and_private_task_survive_api_restart(monkeypatch):
    password = quote(os.environ['MARS_MYSQL_PASSWORD'], safe='')
    mysql = f"mysql://mars:{password}@127.0.0.1:{int(os.getenv('MARS_MYSQL_PORT', '3307'))}"
    redis_password = quote(os.environ['MARS_REDIS_PASSWORD'], safe='')
    redis_url = f"redis://:{redis_password}@127.0.0.1:{int(os.getenv('MARS_REDIS_PORT', '6380'))}/0"
    catalog_url, task_url = mysql + '/mars_catalog', mysql + '/mars_recognition'
    for url in (catalog_url, task_url):
        with mysql_connection(MySQLConfig.from_url(url)) as connection, closing(connection.cursor()) as cursor:
            cursor.execute('SHOW TABLES')
            assert not cursor.fetchall(), 'Start the smoke test with fresh Compose volumes.'

    path = Path(__file__).resolve().parents[2] / 'examples/catalog.demo.json'
    catalog = Catalog.model_validate_json(path.read_bytes())
    import_mysql_catalog(MySQLConfig.from_url(catalog_url), catalog)
    monkeypatch.setenv('MARS_MYSQL_CATALOG_URL', catalog_url)
    monkeypatch.setenv('MARS_MYSQL_RECOGNITION_URL', task_url)
    monkeypatch.setenv('MARS_REDIS_URL', redis_url)

    chart = '/api/catalog?chart=latitude&type=SP'
    with TestClient(create_app(classifier=FakeClassifier(), binary_screen=FakeBinaryScreen())) as client:
        assert client.get('/api/catalog').json() == catalog.model_dump()
        image = client.get(chart)
        assert image.status_code == 200 and image.content.startswith(b'\x89PNG\r\n\x1a\n')
        with Redis.from_url(redis_url) as cache:
            keys = list(cache.scan_iter(match='mars:catalog-chart:*:latitude:SP'))
            assert len(keys) == 1 and cache.get(keys[0]) == image.content
            assert 0 < cache.ttl(keys[0]) <= 900
        owner, other = credential(client), credential(client)
        response = submit(client, owner)
        assert response.status_code == 202
        task_id = response.json()['taskId']
        result = wait_result(client, owner, task_id)
        assert result['status'] == 'completed' and result['result']['prediction'] == 'CL'

    def unexpected_draw(*args, **kwargs):
        pytest.fail('The second API instance should reuse the cached PNG.')

    monkeypatch.setattr('api.catalog_charts.render_catalog_chart', unexpected_draw)
    with TestClient(create_app()) as restarted:
        assert restarted.get(chart).content == image.content
        task_url_path = '/api/recognition/tasks/' + task_id
        assert restarted.get(task_url_path, headers=owner).json() == result
        assert restarted.get(task_url_path, headers=other).status_code == 404


@pytest.mark.skipif(os.getenv('MARS_TEST_COMPOSE_STORAGE') != '1', reason='requires a disposable Compose project')
def test_mysql_worker_recovers_running_and_queued_tasks_after_lock_session_loss():
    password = quote(os.environ['MARS_MYSQL_PASSWORD'], safe='')
    port = int(os.getenv('MARS_MYSQL_PORT', '3307'))
    config = MySQLConfig.from_url(f'mysql://mars:{password}@127.0.0.1:{port}/mars_recognition')
    store = MySQLTaskStore(config)
    entered, resume = Event(), Event()

    class PausedClassifier(FakeClassifier):
        calls = 0

        def predict(self, prepared):
            self.calls += 1
            if self.calls == 1:
                entered.set()
                assert resume.wait(10)
            return super().predict(prepared)

    def wait_for(predicate):
        deadline = monotonic() + 8
        while monotonic() < deadline:
            if predicate():
                return True
            sleep(.025)
        return False

    worker = RecognitionWorker(store, PausedClassifier(), binary_screen=FakeBinaryScreen(),
                               worker_lock=MySQLWorkerLock(config))
    worker.start()
    try:
        old_connection = worker.lock.connection.connection_id
        owner = store.authenticate(store.issue_session()['token'])
        image = png()
        prepared = prepare_image(decode_image(image))
        running = store.enqueue(owner, prepared, worker.model.version, screen_input=image)
        queued = store.enqueue(owner, prepared, worker.model.version, screen_input=image)
        worker.wake.set()
        assert entered.wait(5)
        with mysql_connection(config) as connection, closing(connection.cursor()) as cursor:
            cursor.execute(f'KILL CONNECTION {int(old_connection)}')
            cursor.execute('SELECT GET_LOCK(%s, 5)', (worker.lock.name,))
            assert cursor.fetchone() == (1,)
            resume.set()
            assert wait_for(lambda: not worker.available)
            assert store.get(owner, running)['status'] == 'running'
            assert store.get(owner, queued)['status'] == 'queued'
        assert wait_for(lambda: all(store.get(owner, task)['status'] == 'completed'
                                    for task in (running, queued)))
        assert worker.available
        assert worker.lock.connection.connection_id != old_connection
        assert worker.model.calls == 3
    finally:
        resume.set()
        worker.close()
