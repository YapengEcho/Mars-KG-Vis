"""Import a frontend-ready JSON catalog or a ready SQLite catalog into MySQL."""

import argparse
import os
from pathlib import Path

from api.mysql_catalog import import_mysql_catalog
from api.mysql_connection import MySQLConfig
from api.schemas import Catalog
from api.sqlite_store import load_sqlite_catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--input', type=Path, help='Validated catalog JSON')
    inputs.add_argument('--sqlite', type=Path, help='Ready SQLite catalog')
    args = parser.parse_args()
    url = os.environ.get('MARS_MYSQL_CATALOG_URL')
    if not url:
        parser.error('Set MARS_MYSQL_CATALOG_URL.')
    config = MySQLConfig.from_url(url)
    catalog = (load_sqlite_catalog(args.sqlite) if args.sqlite else
               Catalog.model_validate_json(args.input.read_text(encoding='utf-8-sig')))
    import_mysql_catalog(config, catalog)
    print(f'Imported {len(catalog.records):,} records. Version {catalog.version}.')


if __name__ == '__main__':
    main()
