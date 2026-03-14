import json
import logging
import time

from flask import Response, stream_with_context

from api import db
from api.v1.resource import Resource
from vardb.datamodel.annotationjob import AnnotationJob

log = logging.getLogger(__name__)

# Terminal job statuses that indicate no further updates
TERMINAL_STATUSES = {
    "DONE",
    "DEAD_LETTER",
    "FAILED (SUBMISSION)",
    "FAILED (ANNOTATION)",
    "FAILED (PROCESSING)",
    "FAILED (DEPOSIT)",
}

# Maximum streaming duration in seconds (30 minutes)
MAX_STREAM_DURATION = 30 * 60


class JobStreamResource(Resource):

    def get(self, id, **kwargs):
        """
        Streams job status updates via Server-Sent Events.

        Uses short-lived database sessions for each status check to avoid
        holding a session open for the entire streaming duration.

        ---
        summary: Stream job status updates
        tags:
            - Import
        """

        def generate():
            start_time = time.monotonic()

            while True:
                # Enforce maximum streaming duration
                elapsed = time.monotonic() - start_time
                if elapsed >= MAX_STREAM_DURATION:
                    yield "event: timeout\ndata: {}\n\n".format(
                        json.dumps({"error": "Maximum streaming duration exceeded"})
                    )
                    break

                # Use a fresh session for each status check
                session = db.session()
                try:
                    job = session.query(AnnotationJob).get(id)
                    if job is None:
                        yield "event: error\ndata: {}\n\n".format(
                            json.dumps({"error": "Job not found"})
                        )
                        break

                    status_data = {
                        "job_id": id,
                        "status": job.status,
                        "message": job.message or "",
                    }
                finally:
                    session.remove()

                yield "data: {}\n\n".format(json.dumps(status_data))

                if status_data["status"] in TERMINAL_STATUSES:
                    yield "event: complete\ndata: {}\n\n".format(
                        json.dumps(status_data)
                    )
                    break

                time.sleep(2)

        return Response(
            stream_with_context(generate()),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
