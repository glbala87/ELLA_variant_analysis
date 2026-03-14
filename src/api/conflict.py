import logging

from sqlalchemy import func

from vardb.datamodel.assessment import AlleleAssessment

log = logging.getLogger(__name__)


def detect_conflicts(session, allele_id=None):
    """
    Finds alleles with conflicting classifications across assessments.

    If allele_id is given, checks that specific allele; otherwise scans all alleles.
    Only considers current (non-superceded) assessments.

    Returns a list of conflict dicts:
        {
            "allele_id": ...,
            "classifications": [...],
            "assessments": [...]
        }
    """
    # Build base query for current (non-superceded) assessments
    base_query = session.query(AlleleAssessment).filter(
        AlleleAssessment.date_superceeded.is_(None)
    )

    if allele_id is not None:
        base_query = base_query.filter(AlleleAssessment.allele_id == allele_id)

    # Find allele_ids that have more than one distinct classification
    conflict_subquery = (
        session.query(AlleleAssessment.allele_id)
        .filter(AlleleAssessment.date_superceeded.is_(None))
    )
    if allele_id is not None:
        conflict_subquery = conflict_subquery.filter(
            AlleleAssessment.allele_id == allele_id
        )

    conflict_subquery = (
        conflict_subquery.group_by(AlleleAssessment.allele_id)
        .having(func.count(func.distinct(AlleleAssessment.classification)) > 1)
        .subquery()
    )

    # Get all assessments for conflicting alleles
    conflicting_assessments = (
        session.query(AlleleAssessment)
        .filter(
            AlleleAssessment.date_superceeded.is_(None),
            AlleleAssessment.allele_id.in_(
                session.query(conflict_subquery.c.allele_id)
            ),
        )
        .order_by(AlleleAssessment.allele_id, AlleleAssessment.date_created)
        .all()
    )

    # Group by allele_id
    conflicts = {}
    for assessment in conflicting_assessments:
        aid = assessment.allele_id
        if aid not in conflicts:
            conflicts[aid] = {
                "allele_id": aid,
                "classifications": set(),
                "assessments": [],
            }
        conflicts[aid]["classifications"].add(assessment.classification)
        conflicts[aid]["assessments"].append(
            {
                "assessment_id": assessment.id,
                "classification": assessment.classification,
                "user_id": assessment.user_id,
                "date_created": assessment.date_created.isoformat()
                if assessment.date_created
                else None,
                "genepanel_name": assessment.genepanel_name,
                "genepanel_version": assessment.genepanel_version,
            }
        )

    # Convert sets to sorted lists for JSON serialization
    result = []
    for conflict in conflicts.values():
        conflict["classifications"] = sorted(conflict["classifications"])
        result.append(conflict)

    return result
