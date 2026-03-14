import logging

from flask import jsonify, make_response
from sqlalchemy.orm.session import Session

from api.util.util import authenticate, logger
from api.v1.resource import LogRequestResource
from vardb.datamodel.annotation_version import AnnotationVersion

log = logging.getLogger(__name__)


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


class AnnotationVersionResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, job_id: int, **kwargs):
        """
        Get annotation version info for a specific annotation job.

        ---
        summary: Get annotation version by job ID
        tags:
            - Annotation Versions
        """
        version = (
            session.query(AnnotationVersion)
            .filter(AnnotationVersion.annotation_job_id == job_id)
            .first()
        )

        if not version:
            return _error_response(
                "No annotation version found for job {}".format(job_id), 404
            )

        return jsonify({
            "id": version.id,
            "annotation_job_id": version.annotation_job_id,
            "vep_version": version.vep_version,
            "vcfanno_version": version.vcfanno_version,
            "clinvar_version": version.clinvar_version,
            "gnomad_version": version.gnomad_version,
            "reference_genome": version.reference_genome,
            "tool_versions": version.tool_versions,
            "date_created": version.date_created.isoformat() if version.date_created else None,
        })


class AnnotationVersionListResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, **kwargs):
        """
        List all tracked annotation versions.

        ---
        summary: List annotation versions
        tags:
            - Annotation Versions
        """
        versions = (
            session.query(AnnotationVersion)
            .order_by(AnnotationVersion.date_created.desc())
            .all()
        )

        result = []
        for v in versions:
            result.append({
                "id": v.id,
                "annotation_job_id": v.annotation_job_id,
                "vep_version": v.vep_version,
                "vcfanno_version": v.vcfanno_version,
                "clinvar_version": v.clinvar_version,
                "gnomad_version": v.gnomad_version,
                "reference_genome": v.reference_genome,
                "tool_versions": v.tool_versions,
                "date_created": v.date_created.isoformat() if v.date_created else None,
            })

        return jsonify(result)
