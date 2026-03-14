import logging

from flask import jsonify, make_response, request
from api.config import config
from api.email_service import email_service
from api.util.util import authenticate, logger
from api.v1.resource import LogRequestResource
from sqlalchemy.orm.session import Session
from vardb.datamodel import user


log = logging.getLogger(__name__)


class EmailTestResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def post(self, session: Session, user: user.User, **kwargs):
        """
        Send a test email to verify SMTP configuration.

        ---
        summary: Send test email
        tags:
            - Email
        """
        data = request.get_json(force=True, silent=True) or {}
        to = data.get("to")
        if not to:
            return make_response(jsonify({"error": "Missing 'to' email address"}), 400)

        if not email_service.enabled:
            return make_response(
                jsonify({"error": "Email notifications are not enabled"}), 400
            )

        try:
            email_service._send(
                to=to,
                subject="[ELLA] Test email",
                body="This is a test email from ELLA to verify your SMTP configuration.",
            )
            return jsonify({"message": f"Test email sent to {to}"})
        except Exception as e:
            log.error("Test email failed: %s", str(e))
            return make_response(
                jsonify({"error": f"Failed to send test email: {str(e)}"}), 500
            )


class EmailConfigResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, user: user.User, **kwargs):
        """
        Returns current email configuration (with password masked).

        ---
        summary: Get email configuration
        tags:
            - Email
        """
        email_config = config.get("email", {})
        masked_config = {
            "enabled": email_config.get("enabled", False),
            "smtp_host": email_config.get("smtp_host", "localhost"),
            "smtp_port": email_config.get("smtp_port", 587),
            "smtp_user": email_config.get("smtp_user", ""),
            "smtp_password": "********" if email_config.get("smtp_password") else "",
            "from_address": email_config.get("from_address", "ella@localhost"),
            "use_tls": email_config.get("use_tls", True),
        }
        return jsonify(masked_config)
