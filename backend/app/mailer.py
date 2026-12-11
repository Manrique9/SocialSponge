"""Email seam. Dev: logs to the console and keeps an in-memory outbox (used by tests).
Production: replace `send_email` with SES / Postmark / SendGrid / Resend."""
import logging

log = logging.getLogger("socialsponge.mail")
outbox: list[dict] = []


def send_email(to: str, subject: str, body: str) -> None:
    email = {"to": to, "subject": subject, "body": body}
    outbox.append(email)
    log.warning("EMAIL to=%s subject=%s\n%s", to, subject, body)
