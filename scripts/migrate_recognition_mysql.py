"""Copy device sessions and recognition history from SQLite into an empty MySQL recognition schema."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3

from api.mysql_connection import MySQLConfig
from api.mysql_recognition import MySQLTaskStore


JOB_COLUMNS = ('id', 'owner_hash', 'kind', 'status', 'created_at', 'finished_at', 'model_version',
               'preprocessing_version', 'input_json', 'pixels', 'weights_json', 'preview',
               'result_json', 'error_code', 'screen_input', 'screening_json')
LEGACY_COLUMNS = {'kind': "'classify'", 'screen_input': 'NULL', 'screening_json': 'NULL'}


def migrate_recognition(path: Path, config: MySQLConfig) -> tuple[int, int]:
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as source:
        source.execute('BEGIN')
        columns = {row[1] for row in source.execute('PRAGMA table_info(recognition_jobs)')}
        if set(JOB_COLUMNS) - columns - LEGACY_COLUMNS.keys():
            raise ValueError('The SQLite file has an unsupported recognition schema.')
        sessions = source.execute('SELECT token_hash,created_at,expires_at FROM recognition_sessions')
        source_columns = [name if name in columns else LEGACY_COLUMNS[name] for name in JOB_COLUMNS]
        jobs = source.execute(f'SELECT {", ".join(source_columns)} FROM recognition_jobs ORDER BY rowid')

        store = MySQLTaskStore(config)
        with store.cursor(lock_queue=True) as destination:
            destination.execute('SELECT 1 FROM recognition_sessions LIMIT 1')
            if destination.fetchone() is not None:
                raise ValueError('The MySQL recognition schema already contains sessions.')
            session_count = 0
            for session in sessions:
                destination.execute('INSERT INTO recognition_sessions VALUES (%s,%s,%s)', session)
                session_count += 1
            placeholders = ', '.join(['%s'] * len(JOB_COLUMNS))
            insert_job = f'INSERT INTO recognition_jobs ({", ".join(JOB_COLUMNS)}) VALUES ({placeholders})'
            job_count = 0
            for job in jobs:
                destination.execute(insert_job, job)
                job_count += 1
    return session_count, job_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sqlite', type=Path, required=True, help='Existing SQLite recognition database')
    args = parser.parse_args()
    url = os.environ.get('MARS_MYSQL_RECOGNITION_URL')
    if not url:
        parser.error('Set MARS_MYSQL_RECOGNITION_URL.')
    sessions, jobs = migrate_recognition(args.sqlite, MySQLConfig.from_url(url))
    print(f'Copied {sessions:,} device sessions and {jobs:,} recognition tasks.')


if __name__ == '__main__':
    main()
