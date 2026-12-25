"""Private task database, separate from the read-only geological catalog."""
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import uuid


# Status and history reads must not load pending images or preview BLOBs.
TASK_FIELDS = ('id,kind,status,created_at,finished_at,model_version,preprocessing_version,'
               'input_json,result_json,error_code,screening_json')


def now():
    return datetime.now(timezone.utc).isoformat()


class QueueFull(Exception):
    pass


class TaskStore:
    placeholder = '?'
    queue_order = 'rowid'
    cursor_options = {}

    def __init__(self, path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS recognition_sessions (
                    token_hash TEXT PRIMARY KEY, created_at TEXT NOT NULL, expires_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS recognition_jobs (
                    id TEXT PRIMARY KEY, owner_hash TEXT NOT NULL REFERENCES recognition_sessions(token_hash),
                    kind TEXT NOT NULL DEFAULT 'classify' CHECK(kind IN ('classify','detect')),
                    status TEXT NOT NULL CHECK(status IN ('queued','running','completed','failed')),
                    created_at TEXT NOT NULL, finished_at TEXT, model_version TEXT NOT NULL,
                    preprocessing_version TEXT NOT NULL, input_json TEXT NOT NULL,
                    pixels BLOB, weights_json TEXT, preview BLOB NOT NULL,
                    result_json TEXT, error_code TEXT, screen_input BLOB, screening_json TEXT);
                CREATE INDEX IF NOT EXISTS recognition_owner ON recognition_jobs(owner_hash,created_at);
            ''')
            db.execute('BEGIN IMMEDIATE')
            columns = {column['name'] for column in db.execute('PRAGMA table_info(recognition_jobs)')}
            if 'kind' not in columns:
                db.execute("ALTER TABLE recognition_jobs ADD COLUMN kind TEXT NOT NULL DEFAULT 'classify' "
                           "CHECK(kind IN ('classify','detect'))")
            if 'screen_input' not in columns:
                db.execute('ALTER TABLE recognition_jobs ADD COLUMN screen_input BLOB')
            if 'screening_json' not in columns:
                db.execute('ALTER TABLE recognition_jobs ADD COLUMN screening_json TEXT')

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @contextmanager
    def cursor(self, *, lock_queue=False, connect=None):
        open_connection = self.connect if connect is None else connect
        with open_connection() as db, closing(db.cursor(**self.cursor_options)) as cursor:
            if lock_queue:
                self.lock_queue(cursor)
            yield cursor

    def lock_queue(self, cursor):
        cursor.execute('BEGIN IMMEDIATE')

    def execute(self, cursor, query, values=()):
        cursor.execute(query.replace('?', self.placeholder), values)
        return cursor

    def issue_session(self):
        token = secrets.token_urlsafe(32)
        expiry = (datetime.now(timezone.utc)+timedelta(days=90)).isoformat()
        with self.cursor(lock_queue=True) as cursor:
            self.execute(cursor, 'INSERT INTO recognition_sessions VALUES (?,?,?)',
                         (hashlib.sha256(token.encode()).hexdigest(), now(), expiry))
        return dict(token=token, tokenType='Bearer', expiresAt=expiry)

    def authenticate(self, token):
        if not isinstance(token, str) or not 40 <= len(token) <= 128:
            return None
        digest = hashlib.sha256(token.encode()).hexdigest()
        with self.cursor() as cursor:
            found = self.execute(cursor, 'SELECT 1 FROM recognition_sessions WHERE token_hash=? AND expires_at>?',
                                 (digest, now())).fetchone()
        return digest if found else None

    def enqueue(self, owner, prepared, model_version, max_pending=8, *, screen_input=None):
        return self._enqueue(owner, prepared, model_version, 'classify', max_pending, screen_input=screen_input)

    def enqueue_detection(self, owner, prepared, model_version):
        return self._enqueue(owner, prepared, model_version, 'detect', 8)

    def _enqueue(self, owner, prepared, model_version, kind, max_pending, *, screen_input=None):
        task_id = uuid.uuid4().hex
        with self.cursor(lock_queue=True) as cursor:
            pending = self.execute(cursor, "SELECT COUNT(*) AS total FROM recognition_jobs "
                                            "WHERE status IN ('queued','running')").fetchone()['total']
            if pending >= max_pending:
                raise QueueFull()
            self.execute(cursor, '''INSERT INTO recognition_jobs
                (id,owner_hash,kind,status,created_at,model_version,preprocessing_version,input_json,
                 pixels,weights_json,preview,screen_input)
                VALUES (?,?,?,'queued',?,?,?,?,?,?,?,?)''',
                (task_id,owner,kind,now(),model_version,prepared.metadata['preprocessingVersion'],
                 json.dumps(prepared.metadata),prepared.pixels,
                 json.dumps(prepared.weights) if kind == 'classify' else None,prepared.preview,screen_input))
        return task_id

    def recover_interrupted(self, *, connect=None):
        with self.cursor(lock_queue=True, connect=connect) as cursor:
            self.execute(cursor, """UPDATE recognition_jobs SET status='failed',finished_at=?,error_code='PROCESS_RESTARTED',
                pixels=NULL,weights_json=NULL,screen_input=NULL WHERE status IN ('queued','running')""", (now(),))

    def requeue_running(self, *, connect=None):
        with self.cursor(lock_queue=True, connect=connect) as cursor:
            cursor.execute("UPDATE recognition_jobs SET status='queued' WHERE status='running'")

    def claim(self, *, connect=None):
        with self.cursor(lock_queue=True, connect=connect) as cursor:
            row = self.execute(cursor, "SELECT * FROM recognition_jobs WHERE status='queued' "
                                       f"ORDER BY {self.queue_order} LIMIT 1").fetchone()
            if row:
                self.execute(cursor, "UPDATE recognition_jobs SET status='running' WHERE id=?", (row['id'],))
            return row

    def finish(self, task_id, result=None, error=None, *, screening=None, connect=None):
        with self.cursor(connect=connect) as cursor:
            self.execute(cursor, '''UPDATE recognition_jobs SET status=?,finished_at=?,result_json=?,error_code=?,screening_json=?,
                pixels=NULL,weights_json=NULL,screen_input=NULL WHERE id=? AND status='running' ''',
                ('failed' if error else 'completed', now(),
                 json.dumps(result, allow_nan=False) if result else None, error,
                 json.dumps(screening, allow_nan=False) if screening else None, task_id))

    @staticmethod
    def public(row):
        task = dict(taskId=row['id'],kind=row['kind'],status=row['status'],createdAt=row['created_at'],
            finishedAt=row['finished_at'],modelVersion=row['model_version'],
            preprocessingVersion=row['preprocessing_version'],input=json.loads(row['input_json']),
            result=json.loads(row['result_json']) if row['result_json'] else None,
            errorCode=row['error_code'],imageUrl=f'/api/recognition/tasks/{row["id"]}/image')
        if row['kind'] == 'classify':
            task['screening'] = json.loads(row['screening_json']) if row['screening_json'] else None
        return task

    def get(self, owner, task_id):
        with self.cursor() as cursor:
            row = self.execute(cursor, f'SELECT {TASK_FIELDS} FROM recognition_jobs WHERE id=? AND owner_hash=?',
                               (task_id, owner)).fetchone()
            return self.public(row) if row else None

    def list(self, owner, page, page_size, kind='classify'):
        with self.cursor() as cursor:
            rows = self.execute(cursor, f'SELECT {TASK_FIELDS} FROM recognition_jobs WHERE owner_hash=? AND kind=? '
                                        f'ORDER BY {self.queue_order} DESC LIMIT ? OFFSET ?',
                                (owner, kind, page_size, (page - 1) * page_size)).fetchall()
            if page == 1 and len(rows) < page_size:
                total = len(rows)
            else:
                total = self.execute(cursor, 'SELECT COUNT(*) AS total FROM recognition_jobs '
                                     'WHERE owner_hash=? AND kind=?', (owner, kind)).fetchone()['total']
            return dict(items=[self.public(r) for r in rows],total=total,page=page,pageSize=page_size)

    def image(self, owner, task_id):
        with self.cursor() as cursor:
            row = self.execute(cursor, 'SELECT preview FROM recognition_jobs WHERE id=? AND owner_hash=?',
                               (task_id, owner)).fetchone()
            return bytes(row['preview']) if row else None

    def delete(self, owner, task_id):
        with self.cursor(lock_queue=True) as cursor:
            row = self.execute(cursor, 'SELECT status FROM recognition_jobs WHERE id=? AND owner_hash=?',
                               (task_id, owner)).fetchone()
            if row is None:
                return 'missing'
            if row['status'] in ('queued', 'running'):
                return 'busy'
            self.execute(cursor, 'DELETE FROM recognition_jobs WHERE id=? AND owner_hash=?', (task_id, owner))
            return 'deleted'
