CREATE TABLE IF NOT EXISTS recognition_queue_lock (
    id TINYINT UNSIGNED PRIMARY KEY CHECK (id = 1)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS recognition_sessions (
    token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
    created_at VARCHAR(40) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    expires_at VARCHAR(40) CHARACTER SET ascii COLLATE ascii_bin NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS recognition_jobs (
    queue_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    id CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
    owner_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    kind ENUM('classify','detect') NOT NULL DEFAULT 'classify',
    status ENUM('queued','running','completed','failed') NOT NULL,
    created_at VARCHAR(40) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    finished_at VARCHAR(40) CHARACTER SET ascii COLLATE ascii_bin,
    model_version TEXT NOT NULL,
    preprocessing_version TEXT NOT NULL,
    input_json LONGTEXT NOT NULL CHECK (JSON_VALID(input_json)),
    pixels LONGBLOB,
    weights_json LONGTEXT CHECK (JSON_VALID(weights_json)),
    preview LONGBLOB NOT NULL,
    result_json LONGTEXT CHECK (JSON_VALID(result_json)),
    error_code TEXT,
    screen_input LONGBLOB,
    screening_json LONGTEXT CHECK (JSON_VALID(screening_json)),
    FOREIGN KEY (owner_hash) REFERENCES recognition_sessions (token_hash),
    KEY recognition_owner (owner_hash, kind, queue_id),
    KEY recognition_queue (status, queue_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;
