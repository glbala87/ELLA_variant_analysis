import json
import logging
from datetime import datetime

log = logging.getLogger(__name__)


def generate_clinvar_submission(session, allele_ids, submitter_info):
    """Generate a ClinVar submission JSON for the given alleles."""
    from vardb.datamodel.allele import Allele
    from vardb.datamodel.assessment import AlleleAssessment

    submissions = []

    for allele_id in allele_ids:
        allele = session.query(Allele).get(allele_id)
        if not allele:
            continue

        assessment = session.query(AlleleAssessment).filter(
            AlleleAssessment.allele_id == allele_id,
            AlleleAssessment.date_superceeded.is_(None),
        ).first()

        if not assessment or not assessment.classification:
            continue

        # Map ELLA classification to ClinVar significance
        clinvar_map = {
            "1": "Benign",
            "2": "Likely benign",
            "3": "Uncertain significance",
            "4": "Likely pathogenic",
            "5": "Pathogenic",
        }

        significance = clinvar_map.get(assessment.classification, "not provided")

        submission = {
            "clinvarSubmission": [{
                "clinicalSignificance": {
                    "clinicalSignificanceDescription": significance,
                    "dateLastEvaluated": assessment.date_created.strftime("%Y-%m-%d") if assessment.date_created else datetime.now().strftime("%Y-%m-%d"),
                },
                "conditionSet": {
                    "condition": [{"name": "not provided"}]
                },
                "observedIn": [{
                    "affectedStatus": "yes",
                    "collectionMethod": "clinical testing",
                    "origin": "germline",
                }],
                "variantSet": {
                    "variant": [{
                        "chromosomeCoordinates": {
                            "assembly": "GRCh37",
                            "chromosome": allele.chromosome,
                            "start": allele.vcf_pos,
                            "referenceAllele": allele.vcf_ref,
                            "alternateAllele": allele.vcf_alt,
                        }
                    }]
                },
            }],
            "submissionName": f"ELLA-{allele_id}-{datetime.now().strftime('%Y%m%d')}",
        }
        submissions.append(submission)

    return {
        "submitter": submitter_info,
        "submissions": submissions,
        "generated_at": datetime.now().isoformat(),
    }
