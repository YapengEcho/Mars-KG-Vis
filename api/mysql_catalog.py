"""Import and read the active geospatial catalog from MySQL."""

from contextlib import closing
import json

from api.mysql_connection import MySQLConfig, create_mysql_tables, mysql_connection
from api.schemas import Catalog


def import_mysql_catalog(config: MySQLConfig, catalog: Catalog) -> None:
    metadata = (catalog.version, catalog.mode, catalog.coordinateSystem.model_dump_json())
    with mysql_connection(config) as db, closing(db.cursor()) as cursor:
        create_mysql_tables(cursor, 'mysql_catalog.sql')
        # The singleton row serializes imports. Readers see one complete release.
        cursor.execute('''INSERT INTO catalog_metadata (singleton,version,mode,coordinate_system)
            VALUES (1,%s,%s,%s) ON DUPLICATE KEY UPDATE version=%s,mode=%s,coordinate_system=%s''',
            metadata + metadata)
        cursor.execute('DELETE FROM catalog_landslides')
        cursor.executemany('''INSERT INTO catalog_landslides
            (id,record_order,source_id,name,type,longitude,latitude,area_km2,perimeter_km,
             summary,image_url,source_title,source_url,is_demo)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''', [
            (record.id, order, record.sourceId, record.name, record.type, record.longitude,
             record.latitude, record.areaKm2, record.perimeterKm, record.summary, record.imageUrl,
             record.source.title, record.source.url, record.isDemo)
            for order, record in enumerate(catalog.records)
        ])


def load_mysql_catalog(config: MySQLConfig) -> Catalog:
    with mysql_connection(config) as db, closing(db.cursor(dictionary=True, buffered=True)) as cursor:
        db.start_transaction(isolation_level='REPEATABLE READ', readonly=True)
        cursor.execute('SELECT version,mode,coordinate_system FROM catalog_metadata WHERE singleton=1')
        metadata = cursor.fetchone()
        if metadata is None:
            raise ValueError('Import a catalog into MySQL before starting the API.')
        cursor.execute('''SELECT id,source_id AS sourceId,name,type,longitude,latitude,
            area_km2 AS areaKm2,perimeter_km AS perimeterKm,summary,image_url AS imageUrl,
            source_title,source_url,is_demo FROM catalog_landslides ORDER BY record_order''')
        records = cursor.fetchall()
    for record in records:
        record['source'] = {'title': record.pop('source_title'), 'url': record.pop('source_url')}
        record['isDemo'] = bool(record.pop('is_demo'))
    return Catalog.model_validate({
        'version': metadata['version'], 'mode': metadata['mode'],
        'coordinateSystem': json.loads(metadata['coordinate_system']), 'records': records,
    })
