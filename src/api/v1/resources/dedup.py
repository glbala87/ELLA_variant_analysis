import logging

from flask import jsonify, make_response, request

from api import schemas
from api.dedup import compute_variant_hash, find_duplicate_jobs
from api.util.util import authenticate, logger
from api.v1.resource import LogRequestResource
from sqlalchemy.orm.session import Session

log = logging.getLogger(__name__)


class DedupCheckResource(LogRequestResource):
    @authenticate()
    def post(self, session: Session, **kwargs):
        """
        Checks for duplicate completed jobs matching the given variant data.

        Accepts JSON body with "data" field containing VCF/HGVSc content.

        ---
        summary: Check for duplicate variant jobs
        tags:
            - Deduplication
        """
        body = request.get_json(force=True, silent=True)
        if not body or "data" not in body:
            return make_response(
                jsonify({"error": "Request body must contain 'data' field"}), 400
            )

        variant_data = body["data"]
        variant_hash = compute_variant_hash(variant_data)

        if variant_hash is None:
            return make_response(
                jsonify({"error": "Could not compute hash from provided data"}), 400
            )

        exclude_id = body.get("exclude_id")
        duplicates = find_duplicate_jobs(session, variant_hash, exclude_id=exclude_id)

        return {
            "variant_hash": variant_hash,
            "duplicates": [
                {
                    "id": job.id,
                    "status": job.status,
                    "sample_id": job.sample_id,
                    "date_submitted": job.date_submitted.isoformat()
                    if job.date_submitted
                    else None,
                    "genepanel_name": job.genepanel_name,
                    "genepanel_version": job.genepanel_version,
                }
                for job in duplicates
            ],
        }
