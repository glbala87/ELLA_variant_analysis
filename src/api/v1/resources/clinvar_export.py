import logging

from flask import jsonify, make_response, request
from flask_restful import Resource as flask_resource

from api.beacon.clinvar_submit import generate_clinvar_submission
from api.util.util import provide_session

logger = logging.getLogger(__name__)


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


class ClinVarExportResource(flask_resource):
    method_decorators = [provide_session]

    def post(self, session):
        """
        Generate ClinVar submission JSON for given allele IDs.
        Accepts: {"allele_ids": [1,2,3], "submitter": {"org": "...", "contact": "..."}}
        """
        data = request.get_json()
        if not data:
            return _error_response("Request body must be JSON", 400)

        allele_ids = data.get("allele_ids")
        submitter_info = data.get("submitter")

        if not allele_ids or not isinstance(allele_ids, list):
            return _error_response("'allele_ids' must be a non-empty list", 400)

        if not submitter_info:
            return _error_response("'submitter' information is required", 400)

        try:
            result = generate_clinvar_submission(session, allele_ids, submitter_info)
            return jsonify(result)
        except Exception as e:
            logger.error("ClinVar export failed: %s", str(e))
            return _error_response(str(e), 500)
