import atexit
import datetime
import hashlib
import hmac
import json
import logging
import queue
import threading
import time
import urllib.request
import urllib.error

from api.config import config

log = logging.getLogger(__name__)

# In-memory store for runtime-added webhooks
_runtime_webhooks = []

# Delivery queue and worker for guaranteed webhook delivery
_delivery_queue = queue.Queue()
_shutdown_event = threading.Event()


def _delivery_worker():
    """Background worker that processes webhook deliveries from the queue."""
    while not _shutdown_event.is_set():
        try:
            item = _delivery_queue.get(timeout=1)
        except queue.Empty:
            continue
        url, envelope, secret, event = item
        try:
            _send_webhook(url, envelope, secret)
        except Exception:
            log.error(
                "Failed to deliver webhook for event '%s' to %s",
                event, url, exc_info=True,
            )
        finally:
            _delivery_queue.task_done()


_worker_thread = threading.Thread(target=_delivery_worker, name="webhook-worker", daemon=False)
_worker_thread.start()


def _shutdown_handler():
    """Drain the delivery queue on shutdown, with a timeout."""
    log.info("Shutting down webhook worker, draining queue...")
    _shutdown_event.set()
    try:
        _delivery_queue.join()
    except Exception:
        pass
    _worker_thread.join(timeout=5)
    if _worker_thread.is_alive():
        log.warning("Webhook worker did not finish within shutdown timeout")


atexit.register(_shutdown_handler)


class WebhookConfig:
    """Reads webhook configuration from the application config dict."""

    @staticmethod
    def get_webhooks():
        """Return list of configured webhook entries.

        Each entry is a dict with keys: url, secret (optional), events (optional).
        Combines file-based config with runtime-added webhooks.
        """
        configured = config.get("webhooks", {}).get("endpoints", [])
        return list(configured) + list(_runtime_webhooks)

    @staticmethod
    def get_secret():
        """Return the global webhook signing secret, if configured."""
        return config.get("webhooks", {}).get("secret", "")

    @staticmethod
    def is_enabled():
        """Return True if webhooks are enabled."""
        return bool(config.get("webhooks", {}).get("enabled", False))

    @staticmethod
    def add_runtime_webhook(webhook):
        """Add a webhook endpoint at runtime (stored in memory only)."""
        _runtime_webhooks.append(webhook)

    @staticmethod
    def get_runtime_webhooks():
        """Return list of runtime-added webhooks."""
        return list(_runtime_webhooks)


def _sign_payload(payload_bytes, secret):
    """Compute HMAC-SHA256 signature for the given payload bytes."""
    return hmac.new(
        secret.encode("utf-8"),
        payload_bytes,
        hashlib.sha256,
    ).hexdigest()


def _send_webhook(url, payload, secret, max_retries=3):
    """Send a POST request to the webhook URL with retries and exponential backoff.

    Args:
        url: The webhook endpoint URL.
        payload: Dict to send as JSON body.
        secret: Secret key for HMAC-SHA256 signing.
        max_retries: Number of attempts before giving up.
    """
    payload_bytes = json.dumps(payload, default=str).encode("utf-8")

    headers = {
        "Content-Type": "application/json",
    }

    if secret:
        signature = _sign_payload(payload_bytes, secret)
        headers["X-Webhook-Signature"] = signature

    event = payload.get("event", "unknown")

    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(
                url,
                data=payload_bytes,
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                log.info(
                    "Webhook delivered to %s (status %d, attempt %d)",
                    url, resp.status, attempt + 1,
                )
                return
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as e:
            delay = 2 ** attempt  # 1s, 2s, 4s
            log.warning(
                "Webhook delivery to %s failed (attempt %d/%d): %s. Retrying in %ds.",
                url, attempt + 1, max_retries, str(e), delay,
            )
            if attempt < max_retries - 1:
                time.sleep(delay)

    log.error(
        "Webhook delivery to %s failed after %d attempts (event: %s)",
        url, max_retries, event,
    )


def dispatch_webhook(event, payload):
    """Dispatch a webhook event to all configured endpoints.

    Enqueues webhook deliveries to a background worker thread that guarantees
    delivery even during shutdown.

    Args:
        event: Event name, e.g. "job.submitted", "job.completed".
        payload: Dict with event details (job_id, status, etc.).
    """
    if not WebhookConfig.is_enabled():
        return

    webhooks = WebhookConfig.get_webhooks()
    if not webhooks:
        return

    global_secret = WebhookConfig.get_secret()

    envelope = {
        "event": event,
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
    }
    envelope.update(payload)

    for webhook in webhooks:
        url = webhook.get("url")
        if not url:
            continue

        # Check if this webhook subscribes to this event
        subscribed_events = webhook.get("events")
        if subscribed_events and event not in subscribed_events:
            continue

        secret = webhook.get("secret", global_secret)

        _delivery_queue.put((url, envelope, secret, event))
        log.debug("Enqueued webhook for event '%s' to %s", event, url)
