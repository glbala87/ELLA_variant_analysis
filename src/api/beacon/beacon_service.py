import logging
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

BEACON_INFO = {
    "id": "ella-beacon",
    "name": "ELLA Variant Beacon",
    "apiVersion": "1.0.0",
    "organization": {
        "id": "ella",
        "name": "ELLA Genomics",
    },
    "description": "GA4GH Beacon for ELLA variant database",
    "version": "1.0.0",
    "datasets": [],
}


def beacon_query(session, chromosome, position, reference_base, alternate_base,
                 assembly_id="GRCh37", include_details=False):
    """
    Query variants in the ELLA database using GA4GH Beacon protocol.
    Returns whether the variant exists and optional details.
    """
    from vardb.datamodel.allele import Allele

    # Normalize chromosome
    chrom = str(chromosome).replace("chr", "")

    query = session.query(Allele).filter(
        Allele.chromosome == chrom,
        Allele.vcf_pos == int(position),
        Allele.vcf_ref == reference_base,
        Allele.vcf_alt == alternate_base,
    )

    alleles = query.all()
    exists = len(alleles) > 0

    result = {
        "beaconId": BEACON_INFO["id"],
        "apiVersion": BEACON_INFO["apiVersion"],
        "exists": exists,
        "alleleRequest": {
            "referenceName": chrom,
            "start": int(position),
            "referenceBases": reference_base,
            "alternateBases": alternate_base,
            "assemblyId": assembly_id,
        },
        "datasetAlleleResponses": [],
    }

    if exists and include_details:
        from vardb.datamodel.assessment import AlleleAssessment
        for allele in alleles:
            assessments = session.query(AlleleAssessment).filter(
                AlleleAssessment.allele_id == allele.id,
                AlleleAssessment.date_superceeded.is_(None),
            ).all()

            classifications = [a.classification for a in assessments if a.classification]

            result["datasetAlleleResponses"].append({
                "exists": True,
                "datasetId": "ella",
                "note": f"Found with {len(assessments)} assessment(s)",
                "externalUrl": f"/api/v1/alleles/?id={allele.id}",
                "info": {
                    "classifications": classifications,
                    "allele_id": allele.id,
                }
            })

    return result


def beacon_info():
    """Return beacon metadata."""
    return BEACON_INFO
