"""MySQL implementation of the private device and recognition task store."""

from contextlib import closing, ExitStack, suppress
from hashlib import sha256

from mysql.connector import Error

from api.mysql_connection import MySQLConfig, MySQLStorageError, create_mysql_tables, mysql_connection
from api.recognition_store import TaskStore


class MySQLTaskStore(TaskStore):
    placeholder = '%s'
    queue_order = 'queue_id'
    cursor_options = {'dictionary': True, 'buffered': True}

    def __init__(self, config: MySQLConfig):
        self.config = config
        with self.cursor() as cursor:
            create_mysql_tables(cursor, 'mysql_recognition.sql')
            cursor.execute('INSERT INTO recognition_queue_lock (id) VALUES (1) ON DUPLICATE KEY UPDATE id=1')

    def connect(self):
        return mysql_connection(self.config)

    def lock_queue(self, cursor):
        cursor.execute('SELECT id FROM recognition_queue_lock WHERE id=1 FOR UPDATE')
        if cursor.fetchone() is None:
            raise MySQLStorageError('MySQL recognition queue has not been initialized.')


class MySQLWorkerLock:
    """Hold the single-worker lock on a dedicated MySQL session."""

    def __init__(self, config: MySQLConfig):
        self.config = config
        self.name = sha256(f'mars:recognition:{config.database.casefold()}'.encode()).hexdigest()
        self.session = ExitStack()
        self.connection = None

    def acquire(self):
        with ExitStack() as stack:
            connection = stack.enter_context(mysql_connection(self.config))
            with closing(connection.cursor()) as cursor:
                cursor.execute('SELECT GET_LOCK(%s, 0)', (self.name,))
                if cursor.fetchone()[0] != 1:
                    raise RuntimeError('Recognition database already has a worker; use one API process.')
            self.connection = connection
            self.session = stack.pop_all()

    def check(self):
        if self.connection is None:
            raise RuntimeError('The MySQL worker lock has not been acquired.')
        try:
            self.connection.ping(reconnect=False)
        except Error:
            raise MySQLStorageError('The MySQL worker lock connection was lost.') from None

    def release(self):
        self.connection = None
        with suppress(MySQLStorageError):
            self.session.close()
