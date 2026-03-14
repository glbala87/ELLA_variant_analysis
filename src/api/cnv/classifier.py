"""ACMG/ClinGen CNV classification following the 2019 guidelines.

Implements a point-based scoring system for Copy Number Variant
interpretation, separate from the SNV ACMG criteria.
"""

import logging

logger = logging.getLogger(__name__)

# Classification thresholds (point-based mapped to 0-1 scale)
PATHOGENIC_THRESHOLD = 0.99
LIKELY_PATHOGENIC_THRESHOLD = 0.90
VUS_UPPER_THRESHOLD = 0.89
VUS_LOWER_THRESHOLD = 0.40
LIKELY_BENIGN_THRESHOLD = 0.10

# Evidence point ranges
MAX_GENE_CONTENT_POINTS = 0.30
MAX_DOSAGE_POINTS = 0.40
MAX_KNOWN_REGION_POINTS = 0.20
MAX_SIZE_POINTS = 0.05
MAX_BREAKPOINT_POINTS = 0.05

# Size thresholds in base pairs
LARGE_CNV_SIZE = 5_000_000
MEDIUM_CNV_SIZE = 1_000_000
SMALL_CNV_SIZE = 100_000

# Change types that indicate copy number loss vs gain
LOSS_TYPES = {"del", "del_me"}
GAIN_TYPES = {"dup", "dup_tandem", "ins", "ins_me"}


def _determine_cnv_type(change_type):
    """Determine if CNV is a loss or gain."""
    if change_type in LOSS_TYPES:
        return "loss"
    elif change_type in GAIN_TYPES:
        return "gain"
    return "unknown"


class CNVClassifier:
    """Classifier implementing 2019 ACMG/ClinGen CNV interpretation guidelines.

    Evaluates copy number variants using a point-based scoring system
    across several evidence categories, then maps the total score to
    a five-tier classification.
    """

    def classify(self, allele_data, annotation_data, cnv_annotation):
        """Run CNV classification and return result dict.

        Args:
            allele_data: Dict with allele fields (change_type, length, etc.).
            annotation_data: Dict with standard annotation fields.
            cnv_annotation: Dict from annotate_cnv() with overlapping_genes,
                           dosage_sensitivity, etc.

        Returns:
            Dict with classification, score, evidence list, and type.
        """
        change_type = allele_data.get("change_type", "")
        cnv_type = _determine_cnv_type(change_type)

        evidence = []

        gene_score, gene_evidence = self._check_gene_content(cnv_annotation)
        evidence.extend(gene_evidence)

        dosage_score, dosage_evidence = self._check_dosage_sensitivity(cnv_annotation, cnv_type)
        evidence.extend(dosage_evidence)

        region_score, region_evidence = self._check_known_regions(cnv_annotation)
        evidence.extend(region_evidence)

        size_score, size_evidence = self._check_size(allele_data)
        evidence.extend(size_evidence)

        bp_score, bp_evidence = self._check_breakpoints(cnv_annotation)
        evidence.extend(bp_evidence)

        total_score = min(
            1.0,
            gene_score + dosage_score + region_score + size_score + bp_score,
        )

        classification = self._score_to_classification(total_score)

        return {
            "classification": classification,
            "score": round(total_score, 4),
            "evidence": evidence,
            "type": cnv_type,
        }

    def _check_gene_content(self, cnv_annotation):
        """Score based on number and type of overlapping genes.

        Section 1: more protein-coding genes increases pathogenicity score.
        """
        genes = cnv_annotation.get("overlapping_genes", [])
        num_genes = len(genes)
        evidence = []

        if num_genes == 0:
            score = 0.0
            evidence.append(
                {
                    "category": "gene_content",
                    "description": "No protein-coding genes overlap the CNV",
                    "points": 0.0,
                }
            )
        elif num_genes <= 2:
            score = 0.10
            evidence.append(
                {
                    "category": "gene_content",
                    "description": f"{num_genes} gene(s) overlap the CNV",
                    "points": score,
                }
            )
        elif num_genes <= 10:
            score = 0.20
            evidence.append(
                {
                    "category": "gene_content",
                    "description": f"{num_genes} genes overlap the CNV",
                    "points": score,
                }
            )
        else:
            score = MAX_GENE_CONTENT_POINTS
            evidence.append(
                {
                    "category": "gene_content",
                    "description": f"{num_genes} genes overlap the CNV (large gene-rich region)",
                    "points": score,
                }
            )

        return min(score, MAX_GENE_CONTENT_POINTS), evidence

    def _check_dosage_sensitivity(self, cnv_annotation, cnv_type):
        """Score for haploinsufficiency/triplosensitivity genes.

        HI score >= 3 for deletions, TS score >= 3 for duplications
        indicate dosage-sensitive genes.
        """
        dosage_info = cnv_annotation.get("dosage_sensitivity", [])
        evidence = []
        score = 0.0

        hi_genes = []
        ts_genes = []

        for entry in dosage_info:
            gene = entry.get("gene", "unknown")
            hi_score = entry.get("haploinsufficiency_score")
            ts_score = entry.get("triplosensitivity_score")

            if hi_score is not None and hi_score >= 3:
                hi_genes.append(gene)
            if ts_score is not None and ts_score >= 3:
                ts_genes.append(gene)

        if cnv_type == "loss" and hi_genes:
            score = min(MAX_DOSAGE_POINTS, 0.15 * len(hi_genes))
            evidence.append(
                {
                    "category": "dosage_sensitivity",
                    "description": (
                        f"CNV deletion overlaps {len(hi_genes)} haploinsufficient "
                        f"gene(s): {', '.join(hi_genes[:5])}"
                    ),
                    "points": score,
                }
            )
        elif cnv_type == "gain" and ts_genes:
            score = min(MAX_DOSAGE_POINTS, 0.15 * len(ts_genes))
            evidence.append(
                {
                    "category": "dosage_sensitivity",
                    "description": (
                        f"CNV duplication overlaps {len(ts_genes)} triplosensitive "
                        f"gene(s): {', '.join(ts_genes[:5])}"
                    ),
                    "points": score,
                }
            )
        else:
            evidence.append(
                {
                    "category": "dosage_sensitivity",
                    "description": "No dosage-sensitive genes identified in CNV region",
                    "points": 0.0,
                }
            )

        return min(score, MAX_DOSAGE_POINTS), evidence

    def _check_known_regions(self, cnv_annotation):
        """Score for overlap with known pathogenic/benign regions."""
        overlaps = cnv_annotation.get("known_region_overlaps", [])
        evidence = []
        score = 0.0

        pathogenic_overlaps = [
            o for o in overlaps if o.get("classification") in ("pathogenic", "likely_pathogenic")
        ]
        benign_overlaps = [
            o for o in overlaps if o.get("classification") in ("benign", "likely_benign")
        ]

        if pathogenic_overlaps:
            max_overlap = max(o.get("reciprocal_overlap", 0) for o in pathogenic_overlaps)
            if max_overlap >= 0.75:
                score = MAX_KNOWN_REGION_POINTS
                evidence.append(
                    {
                        "category": "known_regions",
                        "description": (
                            f"High overlap ({max_overlap:.0%}) with known pathogenic region"
                        ),
                        "points": score,
                    }
                )
            elif max_overlap >= 0.50:
                score = 0.10
                evidence.append(
                    {
                        "category": "known_regions",
                        "description": (
                            f"Moderate overlap ({max_overlap:.0%}) with known pathogenic region"
                        ),
                        "points": score,
                    }
                )

        if benign_overlaps:
            max_benign = max(o.get("reciprocal_overlap", 0) for o in benign_overlaps)
            if max_benign >= 0.75:
                benign_reduction = -0.15
                score = max(0.0, score + benign_reduction)
                evidence.append(
                    {
                        "category": "known_regions",
                        "description": (
                            f"High overlap ({max_benign:.0%}) with known benign region "
                            f"(reduces score)"
                        ),
                        "points": benign_reduction,
                    }
                )

        if not pathogenic_overlaps and not benign_overlaps:
            evidence.append(
                {
                    "category": "known_regions",
                    "description": "No overlap with known pathogenic or benign CNV regions",
                    "points": 0.0,
                }
            )

        return min(score, MAX_KNOWN_REGION_POINTS), evidence

    def _check_size(self, allele_data):
        """Score based on CNV size; larger CNVs scored higher."""
        length = allele_data.get("length") or 0
        if isinstance(length, str):
            try:
                length = abs(int(length))
            except (ValueError, TypeError):
                length = 0
        else:
            length = abs(length)

        evidence = []

        if length >= LARGE_CNV_SIZE:
            score = MAX_SIZE_POINTS
            evidence.append(
                {
                    "category": "size",
                    "description": f"Large CNV ({length:,} bp, >= 5 Mb)",
                    "points": score,
                }
            )
        elif length >= MEDIUM_CNV_SIZE:
            score = 0.03
            evidence.append(
                {
                    "category": "size",
                    "description": f"Medium CNV ({length:,} bp, >= 1 Mb)",
                    "points": score,
                }
            )
        elif length >= SMALL_CNV_SIZE:
            score = 0.01
            evidence.append(
                {
                    "category": "size",
                    "description": f"Small CNV ({length:,} bp, >= 100 kb)",
                    "points": score,
                }
            )
        else:
            score = 0.0
            evidence.append(
                {
                    "category": "size",
                    "description": f"Very small CNV ({length:,} bp, < 100 kb)",
                    "points": 0.0,
                }
            )

        return min(score, MAX_SIZE_POINTS), evidence

    def _check_breakpoints(self, cnv_annotation):
        """Score for genes disrupted at breakpoints."""
        bp_genes = cnv_annotation.get("breakpoint_genes", [])
        evidence = []

        if bp_genes:
            unique_genes = {g["symbol"] for g in bp_genes}
            score = min(MAX_BREAKPOINT_POINTS, 0.02 * len(unique_genes))
            evidence.append(
                {
                    "category": "breakpoints",
                    "description": (
                        f"{len(unique_genes)} gene(s) disrupted at breakpoints: "
                        f"{', '.join(sorted(unique_genes)[:5])}"
                    ),
                    "points": score,
                }
            )
        else:
            score = 0.0
            evidence.append(
                {
                    "category": "breakpoints",
                    "description": "No genes disrupted at CNV breakpoints",
                    "points": 0.0,
                }
            )

        return min(score, MAX_BREAKPOINT_POINTS), evidence

    @staticmethod
    def _score_to_classification(score):
        """Map numeric score to five-tier classification string."""
        if score >= PATHOGENIC_THRESHOLD:
            return "Pathogenic"
        elif score >= LIKELY_PATHOGENIC_THRESHOLD:
            return "Likely pathogenic"
        elif score >= VUS_LOWER_THRESHOLD:
            return "Uncertain significance"
        elif score >= LIKELY_BENIGN_THRESHOLD:
            return "Likely benign"
        else:
            return "Benign"
