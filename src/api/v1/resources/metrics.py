import logging

from flask import make_response
from flask_restful import Resource as flask_resource

from api.metrics import metrics
from anno import WORKERPOOL
from anno.annotation.task import Task

logger = logging.getLogger(__name__)


class MetricsResource(flask_resource):
    def get(self):
        """Return Prometheus-formatted metrics. No authentication required."""
        try:
            self._update_task_gauges()
        except Exception:
            logger.warning("Failed to update task gauges for metrics", exc_info=True)

        try:
            self._update_worker_pool_gauges()
        except Exception:
            logger.warning("Failed to update worker pool gauges for metrics", exc_info=True)

        try:
            self._update_job_gauges()
        except Exception:
            logger.warning("Failed to update job gauges for metrics", exc_info=True)

        output = metrics.format_prometheus()
        response = make_response(output)
        response.headers["Content-Type"] = "text/plain; version=0.0.4; charset=utf-8"
        return response

    def _update_task_gauges(self):
        """Query annotation task status and update gauges."""
        all_tasks = Task.get_status_all(full=True)
        active = 0
        failed = 0
        for task_id, status in all_tasks.items():
            if status.get("active"):
                active += 1
            if Task.is_failed(task_id):
                failed += 1
        metrics.set_gauge("ella_annotation_tasks_active", active)

    def _update_worker_pool_gauges(self):
        """Query worker pool stats and update gauges."""
        for pool_name, pool in WORKERPOOL.items():
            try:
                # _processes gives the configured number of threads
                # We approximate active workers using the work queue
                active = pool._processes
                metrics.set_gauge("ella_worker_pool_active", active, {"pool": pool_name})
            except Exception:
                logger.warning("Failed to read pool stats for %s", pool_name, exc_info=True)

    def _update_job_gauges(self):
        """Query database for annotation job counts by status."""
        from api import db
        from vardb.datamodel.annotationjob import AnnotationJob
        from sqlalchemy import func

        session = db.session()
        try:
            rows = (
                session.query(AnnotationJob.status, func.count(AnnotationJob.id))
                .group_by(AnnotationJob.status)
                .all()
            )
            for status, count in rows:
                metrics.set_gauge(
                    "ella_annotation_jobs_by_status",
                    count,
                    {"status": status},
                )
        except Exception:
            logger.warning("Failed to query annotation job counts", exc_info=True)
        finally:
            session.remove()
