USE cnc_wearpoint;

CREATE TABLE IF NOT EXISTS wear_alert_mail_cursor (
    id TINYINT UNSIGNED NOT NULL,
    last_event_id BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (id)
) ENGINE=InnoDB;

-- Existing alert history remains untouched and is not emailed.
INSERT IGNORE INTO wear_alert_mail_cursor (id, last_event_id)
SELECT 1, COALESCE(MAX(id), 0) FROM monitoring_alert_events;
