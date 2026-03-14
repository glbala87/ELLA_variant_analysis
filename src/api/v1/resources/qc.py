import logging

from flask import jsonify, make_response, request
from flask_restful import Resource as flask_resource

from api.qc.vcf_qc import QC_THRESHOLDS, run_qc

logger = logging.getLogger(__name__)


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


class VCFQualityCheckResource(flask_resource):
    def post(self):
        """Run QC checks on submitted VCF data.

        Accepts VCF data as raw text in request body or as JSON with a "vcf_data" field.
        Optionally accepts custom thresholds in JSON body under "thresholds".
        """
        vcf_data = None
        thresholds = None

        content_type = request.content_type or ""

        if "application/json" in content_type:
            body = request.get_json(silent=True)
            if not body:
                return _error_response("Invalid JSON body", 400)
            vcf_data = body.get("vcf_data")
            thresholds = body.get("thresholds")
        else:
            # Accept raw text body as VCF data
            vcf_data = request.get_data(as_text=True)

        if not vcf_data or not vcf_data.strip():
            return _error_response("No VCF data provided", 400)

        try:
            report = run_qc(vcf_data, thresholds=thresholds)
        except Exception as e:
            logger.error("VCF QC failed: %s", str(e))
            return _error_response(f"QC processing failed: {str(e)}", 500)

        return jsonify(report.to_dict())


class QCThresholdsResource(flask_resource):
    def get(self):
        """Return current QC thresholds."""
        return jsonify(QC_THRESHOLDS)
