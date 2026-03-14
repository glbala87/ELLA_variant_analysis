import logging

from flask import jsonify, make_response, request
from flask_restful import Resource as flask_resource

from api.beacon.beacon_service import beacon_info, beacon_query
from api.util.util import provide_session

logger = logging.getLogger(__name__)


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


class BeaconInfoResource(flask_resource):
    def get(self):
        """Return beacon metadata. Public endpoint, no auth required."""
        return jsonify(beacon_info())


class BeaconQueryResource(flask_resource):
    method_decorators = [provide_session]

    def get(self, session):
        """
        GA4GH Beacon v1 query endpoint.
        Query params: referenceName, start, referenceBases, alternateBases,
                      assemblyId, includeDatasetResponses
        """
        reference_name = request.args.get("referenceName")
        start = request.args.get("start")
        reference_bases = request.args.get("referenceBases")
        alternate_bases = request.args.get("alternateBases")
        assembly_id = request.args.get("assemblyId", "GRCh37")
        include_details = request.args.get("includeDatasetResponses", "false").lower() == "true"

        if not all([reference_name, start, reference_bases, alternate_bases]):
            return _error_response(
                "Missing required parameters: referenceName, start, referenceBases, alternateBases",
                400,
            )

        try:
            result = beacon_query(
                session,
                reference_name,
                start,
                reference_bases,
                alternate_bases,
                assembly_id=assembly_id,
                include_details=include_details,
            )
            return jsonify(result)
        except Exception as e:
            logger.error("Beacon query failed: %s", str(e))
            return _error_response(str(e), 500)
