"""CNV/SV Integration REST API endpoints.

Provides annotation enrichment, classification, overlap detection,
breakpoint analysis, and summary statistics for Copy Number Variants
and Structural Variants.
"""

import logging

from flask import jsonify, make_response, request

from api.v1.resource import LogRequestResource
from api.util.util import authenticate
from api.cnv.annotation import annotate_cnv
from api.cnv.classifier import CNVClassifier
from api.cnv.sv_analysis import (
    analyze_breakpoints,
    find_overlapping_cnvs,
    get_cnv_summary_stats,
)
from vardb.datamodel.allele import Allele

logger = logging.getLogger(__name__)

# Supported SV types and their descriptions
SV_TYPE_DESCRIPTIONS = {
    "del": "Deletion - loss of a genomic segment",
    "dup": "Duplication - gain of a genomic segment",
    "dup_tandem": "Tandem duplication - contiguous duplicated segment",
    "del_me": "Mobile element deletion",
    "ins_me": "Mobile element insertion",
    "inv": "Inversion - reversal of a genomic segment",
    "bnd": "Breakend - complex rearrangement or translocation",
}


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


def _get_allele(session, allele_id):
    """Fetch an Allele by ID or return None."""
    return session.query(Allele).filter(Allele.id == allele_id).one_or_none()


def _allele_to_dict(allele):
    """Convert an Allele model instance to a plain dict."""
    return {
        "id": allele.id,
        "chromosome": allele.chromosome,
        "start_position": allele.start_position,
        "open_end_position": allele.open_end_position,
        "change_type": allele.change_type,
        "change_from": allele.change_from,
        "change_to": allele.change_to,
        "length": allele.length,
        "caller_type": allele.caller_type,
        "vcf_pos": allele.vcf_pos,
        "vcf_ref": allele.vcf_ref,
        "vcf_alt": allele.vcf_alt,
    }


class CNVAnnotateResource(LogRequestResource):
    """POST /api/v1/cnv/annotate/ - Enrich a CNV allele with CNV-specific annotations."""

    @authenticate()
    def post(self, session, user=None, **kwargs):
        data = request.get_json()
        if not data:
            return _error_response("Request body must be JSON", 400)

        allele_id = data.get("allele_id")
        if allele_id is None:
            return _error_response("'allele_id' is required", 400)

        allele = _get_allele(session, allele_id)
        if allele is None:
            return _error_response(f"Allele with id {allele_id} not found", 404)

        allele_data = _allele_to_dict(allele)

        try:
            enrichment = annotate_cnv(allele_data, session)
            return jsonify({"allele_id": allele_id, "cnv_annotation": enrichment})
        except Exception as e:
            logger.exception("CNV annotation failed for allele %s", allele_id)
            return _error_response(str(e), 500)


class CNVClassifyResource(LogRequestResource):
    """POST /api/v1/cnv/classify/ - Run ACMG/ClinGen CNV classification."""

    @authenticate()
    def post(self, session, user=None, **kwargs):
        data = request.get_json()
        if not data:
            return _error_response("Request body must be JSON", 400)

        allele_id = data.get("allele_id")
        allele_data = data.get("allele_data")
        annotation_data = data.get("annotation", {})

        if allele_id is not None:
            allele = _get_allele(session, allele_id)
            if allele is None:
                return _error_response(f"Allele with id {allele_id} not found", 404)
            allele_data = _allele_to_dict(allele)
        elif allele_data is None:
            return _error_response(
                "Either 'allele_id' or 'allele_data' is required", 400
            )

        try:
            cnv_annotation = annotate_cnv(allele_data, session)
            classifier = CNVClassifier()
            result = classifier.classify(allele_data, annotation_data, cnv_annotation)
            return jsonify(
                {
                    "allele_id": allele_id,
                    "classification": result,
                    "cnv_annotation": cnv_annotation,
                }
            )
        except Exception as e:
            logger.exception("CNV classification failed")
            return _error_response(str(e), 500)


class CNVOverlapResource(LogRequestResource):
    """GET /api/v1/cnv/overlap/ - Find overlapping CNVs and genes for a region."""

    @authenticate()
    def get(self, session, user=None, **kwargs):
        chrom = request.args.get("chrom")
        start = request.args.get("start")
        end = request.args.get("end")

        if not all([chrom, start, end]):
            return _error_response(
                "Missing required query parameters: chrom, start, end", 400
            )

        try:
            start = int(start)
            end = int(end)
        except (ValueError, TypeError):
            return _error_response("'start' and 'end' must be integers", 400)

        if start >= end:
            return _error_response("'start' must be less than 'end'", 400)

        try:
            overlapping_cnvs = find_overlapping_cnvs(chrom, start, end, session)
            # Also find genes in the region via annotation
            allele_data = {
                "chromosome": chrom,
                "start_position": start,
                "open_end_position": end,
            }
            cnv_annotation = annotate_cnv(allele_data, session)

            return jsonify(
                {
                    "query": {"chrom": chrom, "start": start, "end": end},
                    "overlapping_cnvs": overlapping_cnvs,
                    "overlapping_genes": cnv_annotation.get("overlapping_genes", []),
                    "total_overlapping": len(overlapping_cnvs),
                }
            )
        except Exception as e:
            logger.exception("CNV overlap query failed")
            return _error_response(str(e), 500)


class CNVStatsResource(LogRequestResource):
    """GET /api/v1/cnv/stats/ - Return aggregate CNV statistics."""

    @authenticate()
    def get(self, session, user=None, **kwargs):
        try:
            stats = get_cnv_summary_stats(session)
            return jsonify(stats)
        except Exception as e:
            logger.exception("CNV stats query failed")
            return _error_response(str(e), 500)


class CNVBreakpointResource(LogRequestResource):
    """POST /api/v1/cnv/breakpoints/ - Analyze genes at CNV breakpoints."""

    @authenticate()
    def post(self, session, user=None, **kwargs):
        data = request.get_json()
        if not data:
            return _error_response("Request body must be JSON", 400)

        allele_id = data.get("allele_id")
        chrom = data.get("chrom")
        start = data.get("start")
        end = data.get("end")

        if allele_id is not None:
            allele = _get_allele(session, allele_id)
            if allele is None:
                return _error_response(f"Allele with id {allele_id} not found", 404)
            chrom = allele.chromosome
            start = allele.start_position
            end = allele.open_end_position
        elif not all([chrom, start, end]):
            return _error_response(
                "Either 'allele_id' or 'chrom'/'start'/'end' is required", 400
            )

        try:
            start = int(start)
            end = int(end)
        except (ValueError, TypeError):
            return _error_response("'start' and 'end' must be integers", 400)

        try:
            bp_analysis = analyze_breakpoints(chrom, start, end, session)
            return jsonify(
                {
                    "allele_id": allele_id,
                    "region": {"chrom": chrom, "start": start, "end": end},
                    "breakpoints": bp_analysis,
                }
            )
        except Exception as e:
            logger.exception("Breakpoint analysis failed")
            return _error_response(str(e), 500)


class SVTypesResource(LogRequestResource):
    """GET /api/v1/cnv/types/ - Return supported SV types and descriptions."""

    def get(self, session, **kwargs):
        types = [
            {"type": sv_type, "description": desc}
            for sv_type, desc in SV_TYPE_DESCRIPTIONS.items()
        ]
        return jsonify({"sv_types": types, "total": len(types)})
