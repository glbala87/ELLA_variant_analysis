import logging

from flask import jsonify, make_response, request
from flask_restful import Resource as flask_resource

from api.literature.pubmed import search_pubmed, search_variant_literature
from api.util.util import provide_session

logger = logging.getLogger(__name__)


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


class LiteratureSearchResource(flask_resource):
    def get(self):
        """
        Search PubMed for literature related to a gene/variant.
        Query params: gene, hgvsc, limit
        """
        gene = request.args.get("gene")
        hgvsc = request.args.get("hgvsc")
        limit = request.args.get("limit", 10, type=int)

        if not gene and not hgvsc:
            return _error_response("At least one of 'gene' or 'hgvsc' is required", 400)

        try:
            articles = search_variant_literature(gene, hgvsc=hgvsc, max_results=limit)
            return jsonify({"articles": articles, "count": len(articles)})
        except Exception as e:
            logger.error("Literature search failed: %s", str(e))
            return _error_response(str(e), 500)


class LiteratureVariantResource(flask_resource):
    method_decorators = [provide_session]

    def get(self, session, allele_id):
        """
        Auto-search for literature related to a specific allele.
        Looks up the allele's gene and HGVSc, then searches PubMed.
        """
        from vardb.datamodel.allele import Allele

        allele = session.query(Allele).get(allele_id)
        if not allele:
            return _error_response("Allele {} not found".format(allele_id), 404)

        # Extract gene symbol and HGVSc from allele annotation
        gene = None
        hgvsc = None

        if hasattr(allele, "annotation") and allele.annotation:
            annotations = allele.annotation
            if isinstance(annotations, list) and len(annotations) > 0:
                anno = annotations[-1]  # Latest annotation
                if hasattr(anno, "annotations") and anno.annotations:
                    anno_data = anno.annotations
                    # Try to extract gene from transcript annotations
                    transcripts = anno_data.get("transcripts", [])
                    if transcripts:
                        gene = transcripts[0].get("symbol", transcripts[0].get("gene_symbol"))
                        hgvsc = transcripts[0].get("HGVSc", transcripts[0].get("hgvsc"))

        limit = request.args.get("limit", 10, type=int)

        if not gene and not hgvsc:
            return jsonify({
                "articles": [],
                "count": 0,
                "message": "No gene or HGVSc annotation found for this allele",
            })

        try:
            articles = search_variant_literature(gene, hgvsc=hgvsc, max_results=limit)
            return jsonify({
                "articles": articles,
                "count": len(articles),
                "gene": gene,
                "hgvsc": hgvsc,
            })
        except Exception as e:
            logger.error("Literature variant search failed: %s", str(e))
            return _error_response(str(e), 500)
