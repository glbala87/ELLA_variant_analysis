import smtplib
import logging
import threading
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from api.config import config

log = logging.getLogger(__name__)


class EmailService:
    def __init__(self):
        email_config = config.get("email", {})
        self.enabled = email_config.get("enabled", False)
        self.smtp_host = email_config.get("smtp_host", "localhost")
        self.smtp_port = email_config.get("smtp_port", 587)
        self.smtp_user = email_config.get("smtp_user", "")
        self.smtp_password = email_config.get("smtp_password", "")
        self.from_address = email_config.get("from_address", "ella@localhost")
        self.use_tls = email_config.get("use_tls", True)

    def send_async(self, to, subject, body, html_body=None):
        """Send email asynchronously."""
        if not self.enabled:
            log.debug("Email disabled, skipping: %s to %s", subject, to)
            return
        thread = threading.Thread(target=self._send, args=(to, subject, body, html_body), daemon=True)
        thread.start()

    def _send(self, to, subject, body, html_body=None):
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = self.from_address
            msg["To"] = to
            msg.attach(MIMEText(body, "plain"))
            if html_body:
                msg.attach(MIMEText(html_body, "html"))

            with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                if self.use_tls:
                    server.starttls()
                if self.smtp_user:
                    server.login(self.smtp_user, self.smtp_password)
                server.send_message(msg)
            log.info("Email sent to %s: %s", to, subject)
        except Exception as e:
            log.error("Failed to send email to %s: %s", to, str(e))

    def notify_review_ready(self, analysis_name, reviewer_email, analyst_name):
        """Notify reviewer that an analysis is ready for review."""
        subject = f"[ELLA] Analysis ready for review: {analysis_name}"
        body = f"Analysis '{analysis_name}' has been submitted for review by {analyst_name}.\n\nPlease log in to ELLA to review."
        self.send_async(reviewer_email, subject, body)

    def notify_review_returned(self, analysis_name, analyst_email, reviewer_name, message=""):
        """Notify analyst that review has been returned."""
        subject = f"[ELLA] Review returned: {analysis_name}"
        body = f"Analysis '{analysis_name}' review has been returned by {reviewer_name}."
        if message:
            body += f"\n\nMessage: {message}"
        self.send_async(analyst_email, subject, body)

    def notify_finalized(self, analysis_name, user_email):
        """Notify that analysis has been finalized."""
        subject = f"[ELLA] Analysis finalized: {analysis_name}"
        body = f"Analysis '{analysis_name}' has been finalized."
        self.send_async(user_email, subject, body)

    def notify_job_completed(self, job_id, user_email, status):
        """Notify that an annotation job has completed."""
        subject = f"[ELLA] Annotation job {job_id} {status}"
        body = f"Annotation job {job_id} has reached status: {status}."
        self.send_async(user_email, subject, body)


email_service = EmailService()
