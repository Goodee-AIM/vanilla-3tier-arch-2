-- Virtual IoT Batch processing
-- 기존 measurements, predictions 테이블은 변경하지 않음.

CREATE TABLE IF NOT EXISTS iot_batches (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    batch_number INT UNSIGNED NOT NULL,
    request_key VARCHAR(100) NOT NULL COMMENT 'IoT Batch 생성 요청의 멱등성 키',

    status ENUM(
        'pending',
        'uploading',
        'ready',
        'processing',
        'completed',
        'failed'
    ) NOT NULL DEFAULT 'pending',

    expected_count INT UNSIGNED NOT NULL DEFAULT 40,
    registered_count INT UNSIGNED NOT NULL DEFAULT 0,
    completed_count INT UNSIGNED NOT NULL DEFAULT 0,
    failed_count INT UNSIGNED NOT NULL DEFAULT 0,

    worker_id VARCHAR(64) DEFAULT NULL,
    lease_until DATETIME(6) DEFAULT NULL,

    started_at DATETIME(6) DEFAULT NULL,
    completed_at DATETIME(6) DEFAULT NULL,

    error_message TEXT DEFAULT NULL,

    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    PRIMARY KEY (id),
    UNIQUE KEY uq_iot_batches_number (batch_number),
    UNIQUE KEY uq_iot_batches_request_key (request_key),
    KEY idx_iot_batches_status (status, created_at),
    KEY idx_iot_batches_lease (status, lease_until)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci;


CREATE TABLE IF NOT EXISTS iot_batch_items (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    batch_id BIGINT UNSIGNED NOT NULL,
    measurement_id BIGINT UNSIGNED NOT NULL,
    set_id BIGINT UNSIGNED NOT NULL,

    position TINYINT UNSIGNED NOT NULL
        COMMENT '해당 Set 내 Batch 순서 (1~5)',

    status ENUM(
        'pending',
        'processing',
        'completed',
        'failed'
    ) NOT NULL DEFAULT 'pending',

    attempt_count INT UNSIGNED NOT NULL DEFAULT 0,

    started_at DATETIME(6) DEFAULT NULL,
    completed_at DATETIME(6) DEFAULT NULL,

    error_message TEXT DEFAULT NULL,

    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    PRIMARY KEY (id),

    UNIQUE KEY uq_iot_batch_items_measurement (measurement_id),
    UNIQUE KEY uq_iot_batch_items_position (batch_id, set_id, position),

    KEY idx_iot_batch_items_status (batch_id, status),
    KEY idx_iot_batch_items_set (batch_id, set_id),

    CONSTRAINT fk_iot_batch_items_batch
        FOREIGN KEY (batch_id)
        REFERENCES iot_batches (id),

    CONSTRAINT fk_iot_batch_items_measurement
        FOREIGN KEY (measurement_id)
        REFERENCES measurements (id),

    CONSTRAINT fk_iot_batch_items_set
        FOREIGN KEY (set_id)
        REFERENCES tool_sets (set_id),

    CONSTRAINT chk_iot_batch_items_position
        CHECK (position BETWEEN 1 AND 5)

) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci;
