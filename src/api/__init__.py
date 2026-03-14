import os
import sys
import time

from applogger import setup_logger
from flask import Flask, g, request
from vardb.datamodel import DB
from werkzeug.contrib.fixers import ProxyFix
from werkzeug.exceptions import HTTPException

DEVELOPMENT_MODE = os.environ.get("PRODUCTION", "").lower() in ["false", "0"]
if DEVELOPMENT_MODE:
    print("~~~~DEVELOPMENT MODE~~~~", file=sys.stderr)

setup_logger()

app = Flask(__name__)
# Sets REMOTE_ADDR from proxy headers etc
app.wsgi_app = ProxyFix(app.wsgi_app)  # type: ignore


db = DB()
engine_kwargs = {"pool_size": 20, "max_overflow": 30, "pool_timeout": 30}
db.connect(engine_kwargs=engine_kwargs)
if DEVELOPMENT_MODE:
    print(f"Using database URL: {db.engine.url}", file=sys.stderr)


# Initialize anno worker pools (integrated annotation service)
import anno  # noqa: F401

# Metrics instrumentation
from api.metrics import metrics


@app.before_request
def _start_request_timer():
    g.start_time = time.time()


@app.after_request
def _record_request_metrics(response):
    duration = time.time() - getattr(g, "start_time", time.time())
    endpoint = request.path
    method = request.method
    status_code = str(response.status_code)

    metrics.inc_counter(
        "ella_api_requests_total",
        {"method": method, "endpoint": endpoint, "status_code": status_code},
    )
    metrics.observe_histogram(
        "ella_api_request_duration_seconds",
        duration,
        {"method": method, "endpoint": endpoint},
    )
    return response


class ApiError(HTTPException):
    """
    Flask-restful documentation is very lacking when it comes to
    error handling. See source code of handle_error for
    a better understanding.
    """

    def __init__(self, message, status_code=500):
        HTTPException.__init__(self, message)
        self.code = status_code


class AuthenticationError(ApiError):
    def __init__(self, message, status_code=401):
        ApiError.__init__(self, message, status_code=status_code)


class ConflictError(ApiError):
    def __init__(self, message, status_code=409):
        ApiError.__init__(self, message, status_code=status_code)
