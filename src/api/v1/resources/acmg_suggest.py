import logging
from typing import Dict

from api.acmg_engine.classifier import classifier
from api.util.util import authenticate
from api.v1.resource import LogRequestResource
from flask import request
from sqlalchemy.orm import Session
from vardb.datamodel import user

log = logging.getLogger(__name__)


class ACMGSuggestResource(LogRequestResource):
    @authenticate()
    def post(self, session: Session, user: user.User):
        """
        Returns auto-suggested ACMG/AMP criteria for a single allele based on annotation data.

        Accepts either an allele_id (to look up annotation from DB) or inline annotation data.

        Input data should look like this:

        ```javascript
        {
            "allele_id": 123,       // Option A: look up by allele id
            "annotation": {...}     // Option B: provide annotation directly
        }
        ```

        ---
        summary: Get ACMG classification suggestion
        tags:
          - ACMG
        parameters:
          - name: data
            in: body
            type: object
            required: true
            schema:
              title: ACMG suggest request
              type: object
              properties:
                allele_id:
                  type: integer
                  description: Allele id to look up annotation for
                annotation:
                  type: object
                  description: Annotation data to classify directly
        responses:
          200:
            schema:
              title: ACMG suggestion
              type: object
              properties:
                suggested_criteria:
                  type: array
                  items:
                    type: object
                    properties:
                      code:
                        type: string
                      strength:
                        type: string
                      reason:
                        type: string
                suggested_classification:
                  type: string
                confidence:
                  type: number
                warnings:
                  type: array
                  items:
                    type: string
            description: ACMG classification suggestion
        """
        data = request.get_json()
        if not data:
            return {"error": "Request body is required"}, 400

        allele_id = data.get("allele_id")
        annotation_data = data.get("annotation")

        if not allele_id and not annotation_data:
            return {"error": "Either 'allele_id' or 'annotation' must be provided"}, 400

        if allele_id and not annotation_data:
            annotation_data = self._get_annotation_for_allele(session, allele_id)
            if annotation_data is None:
                return {"error": f"No annotation found for allele_id {allele_id}"}, 404

        allele_data = {"allele_id": allele_id} if allele_id else {}
        result = classifier.classify(allele_data, annotation_data)
        return result

    def _get_annotation_for_allele(self, session, allele_id):
        """Look up the latest annotation for a given allele from the database."""
        from vardb.datamodel import annotation as annotation_model

        anno = (
            session.query(annotation_model.Annotation)
            .filter(annotation_model.Annotation.allele_id == allele_id)
            .order_by(annotation_model.Annotation.date_created.desc())
            .first()
        )
        if anno is None:
            return None
        return anno.annotations if hasattr(anno, "annotations") else {}


class ACMGBulkSuggestResource(LogRequestResource):
    @authenticate()
    def post(self, session: Session, user: user.User):
        """
        Returns auto-suggested ACMG/AMP criteria for multiple alleles.

        Input data should look like this:

        ```javascript
        {
            "allele_ids": [1, 2, 3]
        }
        ```

        ---
        summary: Get ACMG classification suggestions for multiple alleles
        tags:
          - ACMG
        parameters:
          - name: data
            in: body
            type: object
            required: true
            schema:
              title: ACMG bulk suggest request
              type: object
              required:
                - allele_ids
              properties:
                allele_ids:
                  type: array
                  items:
                    type: integer
                  description: List of allele ids to classify
        responses:
          200:
            schema:
              title: ACMG bulk suggestion
              type: object
              additionalProperties:
                type: object
                properties:
                  suggested_criteria:
                    type: array
                  suggested_classification:
                    type: string
                  confidence:
                    type: number
                  warnings:
                    type: array
            description: Map of allele_id to ACMG classification suggestion
        """
        data = request.get_json()
        if not data:
            return {"error": "Request body is required"}, 400

        allele_ids = data.get("allele_ids", [])
        if not allele_ids:
            return {"error": "'allele_ids' must be a non-empty list"}, 400

        results = {}
        for allele_id in allele_ids:
            annotation_data = self._get_annotation_for_allele(session, allele_id)
            if annotation_data is None:
                results[str(allele_id)] = {
                    "suggested_criteria": [],
                    "suggested_classification": "uncertain_significance",
                    "confidence": 0.0,
                    "warnings": [f"No annotation found for allele_id {allele_id}"],
                }
            else:
                allele_data = {"allele_id": allele_id}
                results[str(allele_id)] = classifier.classify(allele_data, annotation_data)

        return results

    def _get_annotation_for_allele(self, session, allele_id):
        """Look up the latest annotation for a given allele from the database."""
        from vardb.datamodel import annotation as annotation_model

        anno = (
            session.query(annotation_model.Annotation)
            .filter(annotation_model.Annotation.allele_id == allele_id)
            .order_by(annotation_model.Annotation.date_created.desc())
            .first()
        )
        if anno is None:
            return None
        return anno.annotations if hasattr(anno, "annotations") else {}
