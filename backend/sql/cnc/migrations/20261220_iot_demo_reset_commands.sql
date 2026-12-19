CREATE TABLE IF NOT EXISTS iot_demo_reset_commands (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    status ENUM('pending', 'processing', 'completed', 'failed')
        NOT NULL DEFAULT 'pending',
    requested_by VARCHAR(128) DEFAULT NULL,
    worker_id VARCHAR(128) DEFAULT NULL,
    lease_until DATETIME(6) DEFAULT NULL,
    error_message VARCHAR(500) DEFAULT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    started_at DATETIME(6) DEFAULT NULL,
    completed_at DATETIME(6) DEFAULT NULL,
    PRIMARY KEY (id),
    KEY idx_iot_reset_poll (status, lease_until, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
