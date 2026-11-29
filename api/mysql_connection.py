"""Connections for the optional MySQL catalog and recognition stores."""

from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


SCHEMA_ROOT = Path(__file__).with_name('db')


class MySQLStorageError(OSError):
    pass


class MySQLWorkerLockBusy(RuntimeError):
    pass


@dataclass(frozen=True)
class MySQLConfig:
    host: str
    port: int
    database: str
    user: str
    password: str = field(repr=False)

    @classmethod
    def from_url(cls, url: str) -> 'MySQLConfig':
        try:
            parts = urlsplit(url)
            database = unquote(parts.path.removeprefix('/'))
            if (parts.scheme == 'mysql' and parts.hostname and parts.username
                    and not parts.query and not parts.fragment
                    and re.fullmatch(r'[A-Za-z0-9_]{1,64}', database)):
                port = parts.port if parts.port is not None else 3306
                if port > 0:
                    return cls(parts.hostname, port, database, unquote(parts.username),
                               unquote(parts.password or ''))
        except ValueError:
            pass
        raise ValueError('Use a MySQL URL of the form mysql://user:password@host:port/database.')

    @property
    def location(self) -> tuple[str, int, str]:
        return self.host.lower(), self.port, self.database


@contextmanager
def mysql_connection(config: MySQLConfig, *, persistent=False):
    import mysql.connector

    connection = None
    try:
        # The worker needs connector.Error even if a commit loses its connection.
        driver_options = {'use_pure': True} if persistent else {}
        connection = mysql.connector.connect(
            host=config.host, port=config.port, database=config.database,
            user=config.user, password=config.password, charset='utf8mb4',
            connection_timeout=5, read_timeout=10, write_timeout=10,
            **driver_options,
        )
        yield connection
        if not persistent:
            connection.commit()
    except mysql.connector.Error as error:
        raise MySQLStorageError(f'MySQL could not complete the storage operation ({error.errno}).') from None
    finally:
        if connection is not None:
            with suppress(mysql.connector.Error):
                connection.close()


def create_mysql_tables(cursor, schema: str) -> None:
    for statement in (SCHEMA_ROOT / schema).read_text(encoding='utf-8').split(';'):
        if statement.strip():
            cursor.execute(statement)
