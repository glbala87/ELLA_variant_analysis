import logging

from flask import jsonify, make_response, request
from sqlalchemy.orm.session import Session

from api.family.pedigree import parse_ped_file
from api.family.segregation import analyze_family_variants, find_compound_hets
from api.util.util import authenticate, logger
from api.v1.resource import LogRequestResource

log = logging.getLogger(__name__)


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


class FamilyAnalysisResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def post(self, session: Session, **kwargs):
        """
        Perform segregation analysis on family variants.

        Accepts JSON with 'ped' (PED file content) and 'variants' (list of variant dicts).

        ---
        summary: Analyze family variant segregation
        tags:
            - Family
        """
        data = request.get_json()
        if not data:
            return _error_response("Request body must be JSON", 400)

        ped_content = data.get("ped")
        if not ped_content:
            return _error_response("Missing required field: ped", 400)

        variants = data.get("variants")
        vcf_content = data.get("vcf")

        if not variants and not vcf_content:
            return _error_response("Must provide either 'variants' or 'vcf'", 400)

        try:
            pedigree = parse_ped_file(ped_content)
        except Exception as e:
            log.error("Failed to parse PED file: %s", str(e))
            return _error_response("Failed to parse PED file: {}".format(str(e)), 400)

        if not variants:
            variants = []

        try:
            results = analyze_family_variants(variants, pedigree)
        except Exception as e:
            log.error("Family analysis failed: %s", str(e))
            return _error_response("Analysis failed: {}".format(str(e)), 500)

        return jsonify({
            "family_id": pedigree.family_id,
            "is_trio": pedigree.is_trio(),
            "proband": pedigree.proband.sample_id if pedigree.proband else None,
            "variants": results,
        })


class CompoundHetResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def post(self, session: Session, **kwargs):
        """
        Find compound heterozygous variant candidates in family data.

        Accepts JSON with 'ped' (PED file content) and 'variants' (list of variant dicts).

        ---
        summary: Find compound heterozygous candidates
        tags:
            - Family
        """
        data = request.get_json()
        if not data:
            return _error_response("Request body must be JSON", 400)

        ped_content = data.get("ped")
        if not ped_content:
            return _error_response("Missing required field: ped", 400)

        variants = data.get("variants")
        if not variants:
            return _error_response("Missing required field: variants", 400)

        try:
            pedigree = parse_ped_file(ped_content)
        except Exception as e:
            log.error("Failed to parse PED file: %s", str(e))
            return _error_response("Failed to parse PED file: {}".format(str(e)), 400)

        try:
            compound_hets = find_compound_hets(variants, pedigree)
        except Exception as e:
            log.error("Compound het analysis failed: %s", str(e))
            return _error_response("Analysis failed: {}".format(str(e)), 500)

        return jsonify({
            "family_id": pedigree.family_id,
            "compound_hets": compound_hets,
            "count": len(compound_hets),
        })
