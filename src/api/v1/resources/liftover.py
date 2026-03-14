import logging

from flask import jsonify, make_response, request
from flask_restful import Resource as flask_resource

from api.liftover.liftover import liftover_variant, liftover_variants_batch

logger = logging.getLogger(__name__)


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


class LiftoverResource(flask_resource):
    def post(self):
        """
        Lift over a batch of variants between genome builds.
        Accepts: {"variants": [{"chrom": "1", "pos": 12345, "ref": "A", "alt": "G"}],
                  "source": "GRCh37", "target": "GRCh38"}
        """
        data = request.get_json()
        if not data:
            return _error_response("Request body must be JSON", 400)

        variants = data.get("variants")
        source_build = data.get("source", "GRCh37")
        target_build = data.get("target", "GRCh38")

        if not variants or not isinstance(variants, list):
            return _error_response("'variants' must be a non-empty list", 400)

        try:
            results = liftover_variants_batch(variants, source_build, target_build)
            return jsonify({"results": results, "count": len(results)})
        except Exception as e:
            logger.error("Liftover batch failed: %s", str(e))
            return _error_response(str(e), 500)


class LiftoverSingleResource(flask_resource):
    def get(self):
        """
        Lift over a single variant between genome builds.
        Query params: chrom, pos, ref, alt, source, target
        """
        chrom = request.args.get("chrom")
        pos = request.args.get("pos")
        ref = request.args.get("ref")
        alt = request.args.get("alt")
        source_build = request.args.get("source", "GRCh37")
        target_build = request.args.get("target", "GRCh38")

        if not all([chrom, pos, ref, alt]):
            return _error_response(
                "Missing required parameters: chrom, pos, ref, alt", 400
            )

        try:
            result = liftover_variant(chrom, int(pos), ref, alt, source_build, target_build)
            return jsonify(result.to_dict())
        except Exception as e:
            logger.error("Liftover single failed: %s", str(e))
            return _error_response(str(e), 500)
