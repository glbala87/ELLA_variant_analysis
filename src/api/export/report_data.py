"""Data gathering module for structured report export."""
import logging

from sqlalchemy.orm import Session

from vardb.datamodel.sample import Analysis, Sample
from vardb.datamodel.allele import Allele
from vardb.datamodel.annotation import Annotation
from vardb.datamodel.assessment import AlleleAssessment
from vardb.datamodel.genotype import Genotype

log = logging.getLogger(__name__)


def get_analysis_report_data(session, analysis_id):
    """
    Queries analysis, alleles, assessments, and annotations for a given analysis.

    Returns a structured dict with the following keys:
    - analysis: dict with name, genepanel_name, genepanel_version, date_deposited
    - samples: list of sample identifiers
    - variants: list of dicts with allele/annotation/assessment info
    """
    analysis = session.query(Analysis).filter(Analysis.id == analysis_id).first()
    if not analysis:
        return None

    # Get samples for this analysis
    samples = (
        session.query(Sample)
        .filter(Sample.analysis_id == analysis_id)
        .all()
    )

    # Get proband sample(s) to find genotypes
    proband_samples = [s for s in samples if s.proband]

    # Collect all allele IDs from genotypes linked to this analysis's proband samples
    allele_ids = set()
    for sample in proband_samples:
        genotypes = (
            session.query(Genotype)
            .filter(Genotype.sample_id == sample.id)
            .all()
        )
        for gt in genotypes:
            allele_ids.add(gt.allele_id)
            if gt.secondallele_id:
                allele_ids.add(gt.secondallele_id)

    allele_ids = list(allele_ids)

    # Get alleles
    alleles = (
        session.query(Allele)
        .filter(Allele.id.in_(allele_ids))
        .all()
    ) if allele_ids else []

    # Build variant data
    variants = []
    for allele in alleles:
        # Get current annotation (not superseded)
        annotation = (
            session.query(Annotation)
            .filter(
                Annotation.allele_id == allele.id,
                Annotation.date_superceeded.is_(None),
            )
            .first()
        )

        # Get current assessment (not superseded)
        assessment = (
            session.query(AlleleAssessment)
            .filter(
                AlleleAssessment.allele_id == allele.id,
                AlleleAssessment.date_superceeded.is_(None),
            )
            .first()
        )

        # Extract annotation details
        anno_data = annotation.annotations if annotation else {}
        transcripts = anno_data.get("transcripts", [])

        # Pick the first transcript for gene/HGVSc/HGVSp if available
        gene = ""
        transcript_name = ""
        hgvsc = ""
        hgvsp = ""
        if transcripts:
            t = transcripts[0]
            gene = t.get("symbol", t.get("gene", ""))
            transcript_name = t.get("transcript", "")
            hgvsc = t.get("HGVSc", t.get("hgvsc", ""))
            hgvsp = t.get("HGVSp", t.get("hgvsp", ""))

        # Extract frequency from annotation
        frequencies = anno_data.get("frequencies", {})
        freq_value = ""
        if frequencies:
            # Try to get the most common frequency source
            for source in ["ExAC", "gnomAD", "1000g", "esp6500"]:
                if source in frequencies:
                    freq_data = frequencies[source]
                    if isinstance(freq_data, dict):
                        freq_value = str(freq_data.get("freq", freq_data.get("AF", "")))
                    else:
                        freq_value = str(freq_data)
                    break
            if not freq_value and frequencies:
                first_key = next(iter(frequencies))
                freq_val = frequencies[first_key]
                if isinstance(freq_val, dict):
                    freq_value = str(freq_val.get("freq", freq_val.get("AF", "")))
                else:
                    freq_value = str(freq_val)

        # Extract assessment details
        classification = assessment.classification if assessment else ""
        evaluation = assessment.evaluation if assessment else {}
        assessment_text = ""
        if isinstance(evaluation, dict):
            # evaluation may contain various keys like 'comment', 'classification'
            assessment_text = evaluation.get("comment", evaluation.get("classification", ""))
            if not assessment_text:
                # Try to serialize the whole evaluation as a summary
                parts = []
                for k, v in evaluation.items():
                    if isinstance(v, str) and v:
                        parts.append("{}: {}".format(k, v))
                assessment_text = "; ".join(parts)

        variants.append({
            "chromosome": allele.chromosome,
            "position": allele.start_position,
            "gene": gene,
            "transcript": transcript_name,
            "hgvsc": hgvsc,
            "hgvsp": hgvsp,
            "classification": classification,
            "frequency": freq_value,
            "assessment_text": assessment_text,
            "change_from": allele.change_from,
            "change_to": allele.change_to,
            "change_type": allele.change_type,
        })

    return {
        "analysis": {
            "id": analysis.id,
            "name": analysis.name,
            "genepanel_name": analysis.genepanel_name,
            "genepanel_version": analysis.genepanel_version,
            "date_deposited": (
                analysis.date_deposited.isoformat() if analysis.date_deposited else ""
            ),
        },
        "samples": [s.identifier for s in samples],
        "variants": variants,
    }
