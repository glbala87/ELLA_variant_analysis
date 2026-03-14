import logging

from flask import jsonify, make_response, request
from sqlalchemy.orm.session import Session

from api.audit import record_audit
from api.util.util import authenticate, logger
from api.v1.resource import LogRequestResource
from vardb.datamodel import assessment, workflow

log = logging.getLogger(__name__)


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


class BulkClassifyResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def post(self, session: Session, user=None, **kwargs):
        """
        Apply classification to multiple alleles at once.

        Accepts JSON with 'allele_ids' (list of ints), 'classification' (string),
        and optional 'comment' (string).

        ---
        summary: Bulk classify alleles
        tags:
            - Bulk Actions
        """
        data = request.get_json()
        if not data:
            return _error_response("Request body must be JSON", 400)

        allele_ids = data.get("allele_ids")
        classification = data.get("classification")
        comment = data.get("comment", "")

        if not allele_ids or not isinstance(allele_ids, list):
            return _error_response("Missing or invalid field: allele_ids (must be a list)", 400)

        if not classification:
            return _error_response("Missing required field: classification", 400)

        success = 0
        failed = 0
        errors = []

        for allele_id in allele_ids:
            try:
                existing = (
                    session.query(assessment.AlleleAssessment)
                    .filter(assessment.AlleleAssessment.allele_id == allele_id)
                    .order_by(assessment.AlleleAssessment.id.desc())
                    .first()
                )

                if existing:
                    existing.classification = classification
                    if comment:
                        existing.evaluation = existing.evaluation or {}
                        existing.evaluation["comment"] = comment
                else:
                    new_assessment = assessment.AlleleAssessment(
                        allele_id=allele_id,
                        classification=classification,
                        evaluation={"comment": comment} if comment else {},
                        user_id=user.id if user else None,
                    )
                    session.add(new_assessment)

                record_audit(
                    session,
                    "bulk_classify",
                    "AlleleAssessment",
                    resource_id=allele_id,
                    details={
                        "classification": classification,
                        "comment": comment,
                        "bulk_action": True,
                    },
                )
                success += 1
            except Exception as e:
                log.error("Failed to classify allele %d: %s", allele_id, str(e))
                failed += 1
                errors.append({"allele_id": allele_id, "error": str(e)})

        session.commit()

        return jsonify({
            "success": success,
            "failed": failed,
            "errors": errors,
        })


class BulkReviewResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def post(self, session: Session, user=None, **kwargs):
        """
        Apply workflow action to multiple analyses at once.

        Accepts JSON with 'analysis_ids' (list of ints) and 'action' (string).

        ---
        summary: Bulk review analyses
        tags:
            - Bulk Actions
        """
        data = request.get_json()
        if not data:
            return _error_response("Request body must be JSON", 400)

        analysis_ids = data.get("analysis_ids")
        action = data.get("action")

        if not analysis_ids or not isinstance(analysis_ids, list):
            return _error_response("Missing or invalid field: analysis_ids (must be a list)", 400)

        if not action:
            return _error_response("Missing required field: action", 400)

        success = 0
        failed = 0
        errors = []

        for analysis_id in analysis_ids:
            try:
                interpretation = (
                    session.query(workflow.AnalysisInterpretation)
                    .filter(workflow.AnalysisInterpretation.analysis_id == analysis_id)
                    .order_by(workflow.AnalysisInterpretation.id.desc())
                    .first()
                )

                if not interpretation:
                    failed += 1
                    errors.append({
                        "analysis_id": analysis_id,
                        "error": "No interpretation found",
                    })
                    continue

                if action == "mark_review":
                    interpretation.status = "Not started"
                    interpretation.workflow_status = "Review"
                elif action == "mark_interpretation":
                    interpretation.status = "Not started"
                    interpretation.workflow_status = "Interpretation"
                else:
                    failed += 1
                    errors.append({
                        "analysis_id": analysis_id,
                        "error": "Unknown action: {}".format(action),
                    })
                    continue

                record_audit(
                    session,
                    "bulk_review",
                    "AnalysisInterpretation",
                    resource_id=analysis_id,
                    details={
                        "action": action,
                        "interpretation_id": interpretation.id,
                        "bulk_action": True,
                    },
                )
                success += 1
            except Exception as e:
                log.error("Failed to apply action to analysis %d: %s", analysis_id, str(e))
                failed += 1
                errors.append({"analysis_id": analysis_id, "error": str(e)})

        session.commit()

        return jsonify({
            "success": success,
            "failed": failed,
            "errors": errors,
        })
