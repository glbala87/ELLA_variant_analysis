from typing import Dict, Optional

from api import schemas
from api.polling import AnnotationJobsInterface, AnnotationServiceInterface
from api.schemas.pydantic.v1 import validate_output
from api.config import config
from api.schemas.pydantic.v1.resources import (
    AnnotationJobListResponse,
    AnnotationJobResponse,
    AnnotationSampleListResponse,
    AnnotationServiceStatusResponse,
    CreateAnnotationJobRequest,
    EmptyResponse,
    PatchAnnotationJobRequest,
)
from api.audit import record_audit, ACTIONS
from api.util.util import authenticate, logger, paginate, request_json, rest_filter
from api.v1.resource import LogRequestResource
from flask import request
from sqlalchemy.orm import Session, joinedload
from vardb.datamodel import annotationjob, user


class AnnotationJobList(LogRequestResource):
    @authenticate()
    @validate_output(AnnotationJobListResponse, paginated=True)
    @rest_filter
    @paginate
    @logger(exclude=True)
    def get(
        self,
        session: Session,
        rest_filter: Optional[Dict],
        page: int,
        per_page: int,
        user: user.User,
        **kwargs
    ):
        """
        Lists annotation jobs in the system.

        ---
        summary: List annotation jobs
        tags:
            - Import
        """

        if rest_filter is None:
            rest_filter = dict()
        rest_filter[("genepanel_name", "genepanel_version")] = [
            (gp.name, gp.version) for gp in user.group.genepanels
        ]

        return self.list_query(
            session,
            annotationjob.AnnotationJob,
            schemas.AnnotationJobSchema(),
            rest_filter=rest_filter,
            order_by=annotationjob.AnnotationJob.date_submitted.desc(),
            page=page,
            per_page=per_page,
        )

    @authenticate()
    @validate_output(AnnotationJobResponse)
    @request_json(model=CreateAnnotationJobRequest)
    def post(self, session: Session, data: CreateAnnotationJobRequest, user: user.User):
        """
        Creates an annotation job in the system.

        ---
        summary: Create annotation job
        tags:
            - Import
        """
        # data["user_id"] = user.id
        annotation_job_data = annotationjob.AnnotationJob(
            **{**data.dump(exclude_none=True), "user_id": user.id}
        )
        session.add(annotation_job_data)
        session.flush()
        record_audit(
            session,
            ACTIONS["DATA_IMPORTED"],
            "AnnotationJob",
            resource_id=annotation_job_data.id,
            details={
                "sample_id": annotation_job_data.sample_id,
                "genepanel_name": annotation_job_data.genepanel_name,
                "genepanel_version": annotation_job_data.genepanel_version,
                "mode": annotation_job_data.mode,
            },
        )
        session.commit()
        return schemas.AnnotationJobSchema().dump(annotation_job_data).data


class AnnotationJob(LogRequestResource):
    @authenticate()
    @validate_output(AnnotationJobResponse)
    @request_json(model=PatchAnnotationJobRequest)
    def patch(self, session: Session, id: int, data: PatchAnnotationJobRequest, **kwargs):
        """
        Updates an annotation job in the system.

        ---
        summary: Update annotation job
        tags:
            - Import
        """
        old_status = (
            session.query(annotationjob.AnnotationJob.status)
            .filter(annotationjob.AnnotationJob.id == id)
            .scalar()
        )
        annotationjob_interface = AnnotationJobsInterface(session)
        job = annotationjob_interface.patch(
            id, status=data.status, message=data.message, task_id=data.task_id
        )
        # Determine if the job reached a terminal state
        terminal_states = {
            "DONE",
            "CANCELLED",
            "FAILED (SUBMISSION)",
            "FAILED (ANNOTATION)",
            "FAILED (DEPOSIT)",
            "FAILED (PROCESSING)",
        }
        action = "annotation_job.updated"
        if data.status and data.status in terminal_states:
            action = "annotation_job.completed"
        record_audit(
            session,
            action,
            "AnnotationJob",
            resource_id=id,
            details={
                "old_status": old_status,
                "new_status": data.status,
                "message": data.message,
            },
        )
        session.commit()
        return schemas.AnnotationJobSchema().dump(job).data

    @authenticate()
    @validate_output(EmptyResponse)
    def delete(self, session: Session, id: int):
        """
        Removes an annotation job in the system.

        ---
        summary: Remove annotation job
        tags:
            - Import
        """
        job = (
            session.query(annotationjob.AnnotationJob)
            .filter(annotationjob.AnnotationJob.id == id)
            .one()
        )
        record_audit(
            session,
            "annotation_job.deleted",
            "AnnotationJob",
            resource_id=id,
            details={
                "status": job.status,
                "sample_id": job.sample_id,
            },
        )
        session.delete(job)
        session.commit()


class AnnotationServiceRunning(LogRequestResource):
    @validate_output(AnnotationServiceStatusResponse)
    def get(self, session: Session):
        """
        Checks status of annotation service.

        ---
        summary: Get annotation service status.
        tags:
            - Import
        """
        annotationservice_interface = AnnotationServiceInterface(session)
        return {"running": annotationservice_interface.annotation_service_running()}


class ImportSamples(LogRequestResource):
    @validate_output(AnnotationSampleListResponse)
    def get(self, session: Session):
        """
        Returns available samples from import service

        ---
        summary: Get samples from import service
        tags:
            - Import
        """
        search_term = request.args.get("term")
        limit = request.args.get("limit")
        annotationservice_interface = AnnotationServiceInterface(session)
        return annotationservice_interface.search_samples(search_term, limit)


class AnnotationJobDeadLetter(LogRequestResource):
    @authenticate()
    @validate_output(AnnotationJobListResponse)
    @logger(exclude=True)
    def get(self, session: Session, **kwargs):
        """
        Lists all dead-letter annotation jobs.

        ---
        summary: List dead-letter annotation jobs
        tags:
            - Import
        """
        page = int(request.args.get('page', 1))
        per_page = min(int(request.args.get('per_page', 100)), 500)  # Cap at 500

        query = (
            session.query(annotationjob.AnnotationJob)
            .options(joinedload(annotationjob.AnnotationJob.user))
            .filter(annotationjob.AnnotationJob.dead_letter.is_(True))
            .order_by(annotationjob.AnnotationJob.date_last_update.desc())
        )
        jobs = query.limit(per_page).offset((page - 1) * per_page).all()
        return schemas.AnnotationJobSchema(many=True).dump(jobs).data


class AnnotationJobRetry(LogRequestResource):
    @authenticate()
    @validate_output(AnnotationJobResponse)
    def post(self, session: Session, id: int, **kwargs):
        """
        Manually retry a dead-letter annotation job.

        Resets the job status to SUBMITTED, retry_count to 0, and dead_letter to False.

        ---
        summary: Retry a dead-letter annotation job
        tags:
            - Import
        """
        annotationjob_interface = AnnotationJobsInterface(session)
        job = annotationjob_interface.get_with_id(id)
        if not job.dead_letter:
            return {"message": "Job is not in dead letter queue"}, 400
        old_status = job.status
        job = annotationjob_interface.patch(
            id, status="SUBMITTED", retry_count=0, dead_letter=False
        )
        record_audit(
            session,
            "annotation_job.retried",
            "AnnotationJob",
            resource_id=id,
            details={
                "old_status": old_status,
                "new_status": "SUBMITTED",
                "was_dead_letter": True,
            },
        )
        session.commit()
        return schemas.AnnotationJobSchema().dump(job).data
