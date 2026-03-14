import logging

from flask import jsonify, make_response

from api.conflict import detect_conflicts
from api.util.util import authenticate, logger
from api.v1.resource import LogRequestResource
from sqlalchemy.orm.session import Session

log = logging.getLogger(__name__)


class ConflictListResource(LogRequestResource):
    @authenticate()
    def get(self, session: Session, **kwargs):
        """
        Lists all alleles with conflicting classifications.

        ---
        summary: List classification conflicts
        tags:
            - Conflicts
        """
        conflicts = detect_conflicts(session)
        return conflicts


class ConflictDetailResource(LogRequestResource):
    @authenticate()
    def get(self, session: Session, allele_id: int, **kwargs):
        """
        Returns conflict details for a specific allele.

        ---
        summary: Get allele conflict details
        tags:
            - Conflicts
        """
        conflicts = detect_conflicts(session, allele_id=allele_id)
        if not conflicts:
            return make_response(
                jsonify({"message": "No conflicts found for allele {}".format(allele_id)}),
                404,
            )
        return conflicts[0]
