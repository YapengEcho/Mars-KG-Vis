CREATE TABLE IF NOT EXISTS catalog_metadata (
    singleton TINYINT UNSIGNED PRIMARY KEY CHECK (singleton = 1),
    version TEXT NOT NULL,
    mode ENUM('demo', 'catalog', 'reference') NOT NULL,
    coordinate_system JSON NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS catalog_landslides (
    id VARCHAR(255) PRIMARY KEY,
    record_order INT UNSIGNED NOT NULL UNIQUE,
    source_id BIGINT UNSIGNED,
    name TEXT NOT NULL,
    type ENUM('SL', 'SP', 'FL', 'CL') NOT NULL,
    longitude DOUBLE NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    latitude DOUBLE NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    area_km2 DOUBLE CHECK (area_km2 >= 0),
    perimeter_km DOUBLE CHECK (perimeter_km >= 0),
    summary LONGTEXT NOT NULL,
    image_url TEXT,
    source_title TEXT NOT NULL,
    source_url TEXT,
    is_demo BOOLEAN NOT NULL CHECK (is_demo IN (0, 1)),
    KEY catalog_source_id (source_id),
    KEY catalog_type (type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;
