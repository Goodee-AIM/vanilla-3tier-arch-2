"""Deliver committed monitoring alerts to the demo SMTP inbox."""
import asyncio
from contextlib import closing
from datetime import timedelta, timezone
from email.message import EmailMessage
import logging
import smtplib

from app.core.database import get_connection


logger = logging.getLogger(__name__)
KST = timezone(timedelta(hours=9), name="KST")
SENDER = "cnc-wearpoint@example.test"
RECIPIENT = "operator@example.test"


def build_message(alert):
    severity = {"warning": "경고", "danger": "위험"}[alert["level"]]
    set_label = f'Set {alert["set_number"] - 3}'
    source = "예측 마모량" if alert["source"] == "prediction" else "판정 마모량"
    created_at = alert["created_at"].replace(tzinfo=timezone.utc).astimezone(KST)

    message = EmailMessage()
    message["From"] = SENDER
    message["To"] = RECIPIENT
    message["Subject"] = f"[CNC {severity}] {set_label} · {alert['message']}"
    message["Message-ID"] = f"<wear-alert-{alert['id']}@cnc-wearpoint.example.test>"
    message.set_content(
        f"공구: {set_label}\n"
        f"판정: {severity}\n"
        f"알림: {alert['message']}\n"
        f"{source}: {alert['judged_wear_um']:.2f} μm\n"
        f"발생 시각: {created_at:%Y-%m-%d %H:%M:%S %Z}\n"
        f"알림 ID: {alert['id']}\n"
    )
    return message


def deliver_pending(smtp_host):
    # The DB connection owns the advisory lock, so only one replica sends.
    with closing(get_connection()) as connection, closing(connection.cursor(dictionary=True)) as cursor:
        cursor.execute("SELECT GET_LOCK('cnc_wearpoint.wear_alert_mail', 0) AS acquired")
        if cursor.fetchone()["acquired"] != 1:
            return

        cursor.execute("SELECT last_event_id FROM wear_alert_mail_cursor WHERE id = 1")
        checkpoint = cursor.fetchone()
        if checkpoint is None:
            raise RuntimeError("Apply 20261223_wear_alert_mail.sql before enabling wear alert mail")

        cursor.execute(
            """
            SELECT id, set_number, level, source, message, judged_wear_um, created_at
            FROM monitoring_alert_events
            WHERE id > %s
            ORDER BY id
            LIMIT 10
            """,
            (checkpoint["last_event_id"],),
        )
        alerts = cursor.fetchall()
        if not alerts:
            return

        with smtplib.SMTP(smtp_host, 1025, timeout=5) as smtp:
            for alert in alerts:
                smtp.send_message(build_message(alert))
                cursor.execute(
                    "UPDATE wear_alert_mail_cursor SET last_event_id = %s WHERE id = 1",
                    (alert["id"],),
                )
                connection.commit()


async def run_wear_alert_mail_worker(stop, smtp_host):
    failed = False
    while not stop.is_set():
        try:
            await asyncio.to_thread(deliver_pending, smtp_host)
        except Exception:
            if not failed:
                logger.exception("Wear alert mail delivery failed")
            failed = True
        else:
            failed = False
        try:
            await asyncio.wait_for(stop.wait(), timeout=10 if failed else 2)
        except TimeoutError:
            pass
