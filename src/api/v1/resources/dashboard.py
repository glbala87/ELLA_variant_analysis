import datetime
import logging
from collections import defaultdict

import pytz
from flask import jsonify
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.util.util import authenticate
from api.v1.resource import LogRequestResource
from vardb.datamodel import user as user_model
from vardb.datamodel.annotationjob import AnnotationJob
from vardb.datamodel.assessment import AlleleAssessment
from vardb.datamodel.sample import Analysis
from vardb.datamodel.workflow import (
    AlleleInterpretation,
    AnalysisInterpretation,
)

log = logging.getLogger(__name__)

# Classification code to label mapping
CLASSIFICATION_LABELS = {
    "1": "benign",
    "2": "likely_benign",
    "3": "VUS",
    "4": "likely_pathogenic",
    "5": "pathogenic",
    "NP": "not_provided",
    "RF": "risk_factor",
    "DR": "drug_response",
}


class DashboardResource(LogRequestResource):
    @authenticate()
    def get(self, session: Session, user: user_model.User):
        """Return comprehensive dashboard data."""

        result = {
            "turnaround_time": self._turnaround_time(session),
            "classification_distribution": self._classification_distribution(session),
            "analyst_workload": self._analyst_workload(session),
            "job_pipeline_status": self._job_pipeline_status(session),
            "recent_activity": self._recent_activity(session),
            "system_health": self._system_health(session),
        }

        return jsonify(result)

    def _turnaround_time(self, session):
        """Calculate turnaround time metrics from submission to finalization."""
        # Get finalized analysis interpretations with their analysis deposit dates
        finalized = (
            session.query(
                AnalysisInterpretation.date_created,
                AnalysisInterpretation.date_last_update,
                Analysis.date_deposited,
            )
            .join(Analysis, AnalysisInterpretation.analysis_id == Analysis.id)
            .filter(
                AnalysisInterpretation.finalized.is_(True),
            )
            .all()
        )

        if not finalized:
            return {"avg_hours": None, "median_hours": None, "p95_hours": None, "count": 0}

        durations = []
        for date_created, date_last_update, date_deposited in finalized:
            start = date_deposited or date_created
            end = date_last_update
            if start and end:
                delta = (end - start).total_seconds() / 3600.0
                if delta >= 0:
                    durations.append(delta)

        if not durations:
            return {"avg_hours": None, "median_hours": None, "p95_hours": None, "count": 0}

        durations.sort()
        count = len(durations)
        avg_hours = round(sum(durations) / count, 2)
        median_hours = round(durations[count // 2], 2)
        p95_idx = min(int(count * 0.95), count - 1)
        p95_hours = round(durations[p95_idx], 2)

        return {
            "avg_hours": avg_hours,
            "median_hours": median_hours,
            "p95_hours": p95_hours,
            "count": count,
        }

    def _classification_distribution(self, session):
        """Count allele assessments by classification."""
        counts = (
            session.query(
                AlleleAssessment.classification,
                func.count(AlleleAssessment.id),
            )
            .filter(AlleleAssessment.date_superceeded.is_(None))
            .group_by(AlleleAssessment.classification)
            .all()
        )

        distribution = {}
        for code, count in counts:
            label = CLASSIFICATION_LABELS.get(code, code)
            distribution[label] = count

        return distribution

    def _analyst_workload(self, session):
        """Get variants per user and pending review counts."""
        # Active (ongoing) interpretations per user
        ongoing = (
            session.query(
                user_model.User.username,
                func.count(AnalysisInterpretation.id),
            )
            .join(user_model.User, AnalysisInterpretation.user_id == user_model.User.id)
            .filter(AnalysisInterpretation.status == "Ongoing")
            .group_by(user_model.User.username)
            .all()
        )

        # Pending reviews (interpretations in review workflow status, not finalized)
        pending_reviews = (
            session.query(func.count(AnalysisInterpretation.id))
            .filter(
                AnalysisInterpretation.workflow_status == "Review",
                AnalysisInterpretation.status.in_(["Not started", "Ongoing"]),
            )
            .scalar()
        )

        workload = {
            "ongoing_per_analyst": {username: count for username, count in ongoing},
            "pending_reviews": pending_reviews or 0,
        }

        return workload

    def _job_pipeline_status(self, session):
        """Get annotation job counts by status."""
        counts = (
            session.query(
                AnnotationJob.status,
                func.count(AnnotationJob.id),
            )
            .group_by(AnnotationJob.status)
            .all()
        )

        return {status: count for status, count in counts}

    def _recent_activity(self, session):
        """Get the last 10 finalized analyses."""
        recent = (
            session.query(
                Analysis.id,
                Analysis.name,
                AnalysisInterpretation.date_last_update,
                user_model.User.username,
            )
            .join(AnalysisInterpretation, AnalysisInterpretation.analysis_id == Analysis.id)
            .outerjoin(user_model.User, AnalysisInterpretation.user_id == user_model.User.id)
            .filter(AnalysisInterpretation.finalized.is_(True))
            .order_by(AnalysisInterpretation.date_last_update.desc())
            .limit(10)
            .all()
        )

        return [
            {
                "analysis_id": analysis_id,
                "analysis_name": name,
                "finalized_date": date.isoformat() if date else None,
                "finalized_by": username,
            }
            for analysis_id, name, date, username in recent
        ]

    def _system_health(self, session):
        """Get basic system health indicators."""
        # Total annotation jobs by status category
        total_jobs = session.query(func.count(AnnotationJob.id)).scalar() or 0
        failed_jobs = (
            session.query(func.count(AnnotationJob.id))
            .filter(AnnotationJob.status.like("FAILED%"))
            .scalar()
        ) or 0
        running_jobs = (
            session.query(func.count(AnnotationJob.id))
            .filter(AnnotationJob.status == "RUNNING")
            .scalar()
        ) or 0

        return {
            "total_jobs": total_jobs,
            "failed_jobs": failed_jobs,
            "running_jobs": running_jobs,
        }


class AnalystStatsResource(LogRequestResource):
    @authenticate()
    def get(self, session: Session, user: user_model.User):
        """Return per-analyst statistics."""

        # Variants classified per analyst (current, non-superceeded assessments)
        classified_per_analyst = (
            session.query(
                user_model.User.username,
                func.count(AlleleAssessment.id),
            )
            .join(user_model.User, AlleleAssessment.user_id == user_model.User.id)
            .filter(AlleleAssessment.date_superceeded.is_(None))
            .group_by(user_model.User.username)
            .all()
        )

        # Average classification time per analyst (time from interpretation creation
        # to finalization for allele interpretations)
        avg_time_per_analyst = (
            session.query(
                user_model.User.username,
                func.avg(
                    func.extract(
                        "epoch",
                        AlleleInterpretation.date_last_update
                        - AlleleInterpretation.date_created,
                    )
                ),
            )
            .join(user_model.User, AlleleInterpretation.user_id == user_model.User.id)
            .filter(AlleleInterpretation.finalized.is_(True))
            .group_by(user_model.User.username)
            .all()
        )

        # Review turnaround time per analyst (for analysis interpretations in review)
        review_time_per_analyst = (
            session.query(
                user_model.User.username,
                func.avg(
                    func.extract(
                        "epoch",
                        AnalysisInterpretation.date_last_update
                        - AnalysisInterpretation.date_created,
                    )
                ),
            )
            .join(user_model.User, AnalysisInterpretation.user_id == user_model.User.id)
            .filter(
                AnalysisInterpretation.finalized.is_(True),
                AnalysisInterpretation.workflow_status == "Review",
            )
            .group_by(user_model.User.username)
            .all()
        )

        analysts = {}

        for username, count in classified_per_analyst:
            if username not in analysts:
                analysts[username] = {}
            analysts[username]["variants_classified"] = count

        for username, avg_seconds in avg_time_per_analyst:
            if username not in analysts:
                analysts[username] = {}
            analysts[username]["avg_classification_time_hours"] = (
                round(float(avg_seconds) / 3600.0, 2) if avg_seconds else None
            )

        for username, avg_seconds in review_time_per_analyst:
            if username not in analysts:
                analysts[username] = {}
            analysts[username]["avg_review_turnaround_hours"] = (
                round(float(avg_seconds) / 3600.0, 2) if avg_seconds else None
            )

        return jsonify({"analysts": analysts})
