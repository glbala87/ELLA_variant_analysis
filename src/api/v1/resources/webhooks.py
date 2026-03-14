import datetime
import logging

from flask import jsonify, make_response, request
from flask_restful import Resource as flask_resource

from api.webhooks import WebhookConfig, dispatch_webhook

log = logging.getLogger(__name__)


class WebhookListResource(flask_resource):
    """List configured webhooks and add runtime webhooks."""

    def get(self):
        """Return all configured webhook endpoints."""
        webhooks = WebhookConfig.get_webhooks()
        # Redact secrets in the response
        sanitized = []
        for wh in webhooks:
            entry = dict(wh)
            if "secret" in entry:
                entry["secret"] = "***"
            sanitized.append(entry)
        return jsonify({
            "enabled": WebhookConfig.is_enabled(),
            "webhooks": sanitized,
        })

    def post(self):
        """Add a runtime webhook endpoint (stored in memory only).

        Expects JSON body: {"url": "...", "secret": "...", "events": [...]}
        """
        data = request.get_json(silent=True)
        if not data or not data.get("url"):
            return make_response(
                jsonify({"error": "Request body must include 'url'"}), 400
            )

        webhook = {
            "url": data["url"],
        }
        if data.get("secret"):
            webhook["secret"] = data["secret"]
        if data.get("events"):
            webhook["events"] = data["events"]

        WebhookConfig.add_runtime_webhook(webhook)
        log.info("Runtime webhook added: %s", data["url"])

        return make_response(jsonify({"message": "Webhook added", "webhook": {
            "url": webhook["url"],
            "events": webhook.get("events"),
        }}), 201)


class WebhookTestResource(flask_resource):
    """Send a test webhook to a given URL."""

    def post(self):
        """Send a test event to the specified URL.

        Expects JSON body: {"url": "...", "secret": "..."}
        """
        data = request.get_json(silent=True)
        if not data or not data.get("url"):
            return make_response(
                jsonify({"error": "Request body must include 'url'"}), 400
            )

        url = data["url"]
        secret = data.get("secret", WebhookConfig.get_secret())

        test_payload = {
            "job_id": 0,
            "status": "TEST",
            "details": {"message": "This is a test webhook from ELLA."},
        }

        dispatch_webhook.__wrapped__ if hasattr(dispatch_webhook, '__wrapped__') else None

        # Send directly (not through dispatch_webhook, to bypass enabled check)
        from api.webhooks import _send_webhook
        try:
            _send_webhook(url, {
                "event": "webhook.test",
                "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
                **test_payload,
            }, secret, max_retries=1)
            return jsonify({"message": "Test webhook sent to {}".format(url)})
        except Exception as e:
            log.error("Test webhook to %s failed: %s", url, str(e))
            return make_response(
                jsonify({"error": "Failed to send test webhook: {}".format(str(e))}), 502
            )
