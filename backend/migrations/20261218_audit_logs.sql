-- [추가] 작업 기록 표. 기존 표는 건드리지 않음. 배포 전에 한 번 실행.
-- 지금은 관리자 승인·거절, 가입 신청 알림을 기록. 나중에 대시보드 사용자 활동도 같은 표에 기록 가능.
CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    created_at DATETIME(6) NOT NULL COMMENT 'UTC',
    actor_type VARCHAR(16) NOT NULL COMMENT 'admin / user / system',
    actor_id VARCHAR(64) NULL COMMENT 'Keycloak sub',
    actor_name VARCHAR(255) NULL,
    action VARCHAR(40) NOT NULL COMMENT 'user.approve, user.reject, user.signup ...',
    target_type VARCHAR(32) NULL,
    target_id VARCHAR(64) NULL,
    target_name VARCHAR(255) NULL,
    result VARCHAR(16) NOT NULL COMMENT 'success / failed / denied',
    detail VARCHAR(255) NULL,
    source_ip VARCHAR(45) NULL,
    event_key VARCHAR(100) NULL COMMENT '중복 방지용(가입 알림 등)',
    PRIMARY KEY (id),
    UNIQUE KEY uq_audit_logs_event_key (event_key),
    KEY idx_audit_logs_created (created_at),
    KEY idx_audit_logs_actor (actor_id, created_at),
    KEY idx_audit_logs_action (action, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
