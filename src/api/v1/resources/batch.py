import uuid

from api.util.util import authenticate, logger
from api.v1.resource import LogRequestResource
from flask import request
from sqlalchemy.orm import Session
from vardb.datamodel.annotationjob import AnnotationJob
from vardb.datamodel.batch import AnnotationBatch


class BatchListResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, **kwargs):
        """
        Lists all batches with summary info.

        ---
        summary: List annotation batches
        tags:
            - Import
        """
        batches = (
            session.query(AnnotationBatch)
            .order_by(AnnotationBatch.date_created.desc())
            .all()
        )

        return [
            {
                "batch_id": b.batch_id,
                "status": b.status,
                "total_jobs": b.total_jobs,
                "completed_jobs": b.completed_jobs,
                "failed_jobs": b.failed_jobs,
                "date_created": b.date_created.isoformat() if b.date_created else None,
                "date_completed": b.date_completed.isoformat() if b.date_completed else None,
            }
            for b in batches
        ]

    @authenticate()
    @logger(exclude=True)
    def post(self, session: Session, user, **kwargs):
        """
        Creates a batch of annotation jobs.

        Accepts a JSON body with:
        - jobs: list of job dicts, each with keys like mode, data, sample_id,
                genepanel_name, genepanel_version, properties
        - callback_url: optional URL to notify when batch completes

        ---
        summary: Create annotation batch
        tags:
            - Import
        """
        body = request.get_json()
        if not body or "jobs" not in body:
            return {"message": "Request must include 'jobs' list"}, 400

        jobs_data = body["jobs"]
        if not isinstance(jobs_data, list) or len(jobs_data) == 0:
            return {"message": "'jobs' must be a non-empty list"}, 400

        callback_url = body.get("callback_url")
        batch_id = str(uuid.uuid4())

        annotation_batch = AnnotationBatch(
            batch_id=batch_id,
            total_jobs=len(jobs_data),
            completed_jobs=0,
            failed_jobs=0,
            status="PENDING",
            callback_url=callback_url,
        )
        session.add(annotation_batch)

        created_jobs = []
        for job_data in jobs_data:
            job = AnnotationJob(
                mode=job_data.get("mode"),
                data=job_data.get("data"),
                sample_id=job_data.get("sample_id"),
                genepanel_name=job_data.get("genepanel_name"),
                genepanel_version=job_data.get("genepanel_version"),
                properties=job_data.get("properties"),
                user_id=user.id,
                batch_id=batch_id,
            )
            session.add(job)
            created_jobs.append(job)

        session.commit()

        return {
            "batch_id": batch_id,
            "status": annotation_batch.status,
            "total_jobs": annotation_batch.total_jobs,
            "job_ids": [j.id for j in created_jobs],
        }


class BatchStatusResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, batch_id: str, **kwargs):
        """
        Returns the status of a batch, including per-job statuses.

        ---
        summary: Get batch status
        tags:
            - Import
        """
        batch = (
            session.query(AnnotationBatch)
            .filter(AnnotationBatch.batch_id == batch_id)
            .first()
        )
        if not batch:
            return {"message": "Batch not found"}, 404

        jobs = (
            session.query(AnnotationJob)
            .filter(AnnotationJob.batch_id == batch_id)
            .order_by(AnnotationJob.id)
            .all()
        )

        job_statuses = [
            {
                "id": job.id,
                "status": job.status,
                "message": job.message,
                "mode": job.mode,
                "date_submitted": job.date_submitted.isoformat() if job.date_submitted else None,
                "date_last_update": (
                    job.date_last_update.isoformat() if job.date_last_update else None
                ),
            }
            for job in jobs
        ]

        return {
            "batch_id": batch.batch_id,
            "status": batch.status,
            "total_jobs": batch.total_jobs,
            "completed_jobs": batch.completed_jobs,
            "failed_jobs": batch.failed_jobs,
            "callback_url": batch.callback_url,
            "date_created": batch.date_created.isoformat() if batch.date_created else None,
            "date_completed": (
                batch.date_completed.isoformat() if batch.date_completed else None
            ),
            "jobs": job_statuses,
        }
