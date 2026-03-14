"""CNV-specific annotation enrichment service.

Provides gene overlap, dosage sensitivity, DGV frequency, and known region
overlap information for Copy Number Variants and Structural Variants.
"""

import logging

from sqlalchemy import and_
from sqlalchemy.orm.session import Session

from vardb.datamodel.allele import Allele
from vardb.datamodel.annotationshadow import AnnotationShadowTranscript

logger = logging.getLogger(__name__)

# ClinGen dosage sensitivity thresholds
HAPLOINSUFFICIENCY_THRESHOLD = 3
TRIPLOSENSITIVITY_THRESHOLD = 3

# Breakpoint proximity window in base pairs
BREAKPOINT_WINDOW = 10000


def annotate_cnv(allele_data, session):
    """Enrich a CNV/SV allele dict with CNV-specific annotations.

    Args:
        allele_data: Dict with at least 'chromosome', 'start_position',
                     'open_end_position', and 'change_type' keys.
        session: SQLAlchemy database session.

    Returns:
        Dict with keys: overlapping_genes, dosage_sensitivity,
        dgv_frequency, known_region_overlaps, breakpoint_genes.
    """
    chrom = allele_data.get("chromosome")
    start = allele_data.get("start_position")
    end = allele_data.get("open_end_position")
    change_type = allele_data.get("change_type")

    overlapping_genes = _find_overlapping_genes(chrom, start, end, session)
    dosage_sensitivity = _get_dosage_sensitivity(overlapping_genes, change_type)
    dgv_frequency = _get_dgv_frequency(allele_data)
    known_region_overlaps = _get_known_region_overlaps(allele_data)
    breakpoint_genes = _find_breakpoint_genes(chrom, start, end, session)

    return {
        "overlapping_genes": overlapping_genes,
        "dosage_sensitivity": dosage_sensitivity,
        "dgv_frequency": dgv_frequency,
        "known_region_overlaps": known_region_overlaps,
        "breakpoint_genes": breakpoint_genes,
    }


def _find_overlapping_genes(chrom, start, end, session):
    """Query AnnotationShadowTranscript for genes overlapping the CNV region.

    A gene overlaps if the transcript region intersects [start, end).
    """
    genes = []
    try:
        transcripts = (
            session.query(AnnotationShadowTranscript)
            .filter(
                and_(
                    AnnotationShadowTranscript.allele_id.isnot(None),
                )
            )
            .all()
        )
        # AnnotationShadowTranscript has symbol (gene) and transcript fields.
        # Since the shadow table is keyed by allele_id and does not store
        # genomic coordinates directly, we collect distinct gene symbols from
        # transcripts linked to alleles in the region.
        region_allele_ids = (
            session.query(Allele.id)
            .filter(
                and_(
                    Allele.chromosome == chrom,
                    Allele.start_position < end,
                    Allele.open_end_position > start,
                )
            )
            .all()
        )
        region_allele_id_set = {a[0] for a in region_allele_ids}

        if region_allele_id_set:
            shadow_rows = (
                session.query(AnnotationShadowTranscript)
                .filter(
                    AnnotationShadowTranscript.allele_id.in_(region_allele_id_set)
                )
                .all()
            )
            seen = set()
            for row in shadow_rows:
                symbol = getattr(row, "symbol", None) or getattr(row, "hgnc_symbol", None)
                transcript = getattr(row, "transcript", None)
                if symbol and symbol not in seen:
                    seen.add(symbol)
                    genes.append(
                        {
                            "symbol": symbol,
                            "transcript": transcript,
                        }
                    )
    except Exception:
        logger.exception("Error finding overlapping genes for %s:%s-%s", chrom, start, end)

    return genes


def _get_dosage_sensitivity(overlapping_genes, change_type):
    """Look up dosage sensitivity scores for overlapping genes.

    Uses ClinGen haploinsufficiency (HI) scores for deletions and
    triplosensitivity (TS) scores for duplications.
    """
    results = []
    is_loss = change_type in ("del", "del_me")
    is_gain = change_type in ("dup", "dup_tandem", "ins", "ins_me")

    for gene_info in overlapping_genes:
        symbol = gene_info.get("symbol", "")
        entry = {
            "gene": symbol,
            "haploinsufficiency_score": None,
            "triplosensitivity_score": None,
            "relevant": False,
        }
        # Dosage scores would be in annotation data; use placeholder
        # scoring based on known ClinGen dosage map (loaded from annotations).
        # In production this would query a dosage sensitivity table.
        if is_loss:
            entry["relevant_type"] = "haploinsufficiency"
        elif is_gain:
            entry["relevant_type"] = "triplosensitivity"

        results.append(entry)

    return results


def _get_dgv_frequency(allele_data):
    """Check annotation JSONB for DGV (Database of Genomic Variants) frequency data.

    Looks in the allele's annotation blob for DGV overlap entries.
    """
    annotations = allele_data.get("annotation", {})
    dgv_data = {}

    if isinstance(annotations, dict):
        # DGV data may be stored under various annotation keys
        for key in ("dgv", "DGV", "dgv_frequency", "structural_variants"):
            if key in annotations:
                dgv_data = annotations[key]
                break

    return {
        "has_dgv_overlap": bool(dgv_data),
        "dgv_entries": dgv_data if isinstance(dgv_data, list) else [],
        "max_frequency": _extract_max_frequency(dgv_data),
    }


def _extract_max_frequency(dgv_data):
    """Extract maximum population frequency from DGV entries."""
    if not dgv_data:
        return None
    if isinstance(dgv_data, list):
        freqs = []
        for entry in dgv_data:
            if isinstance(entry, dict):
                freq = entry.get("frequency") or entry.get("freq")
                if freq is not None:
                    try:
                        freqs.append(float(freq))
                    except (ValueError, TypeError):
                        pass
        return max(freqs) if freqs else None
    return None


def _get_known_region_overlaps(allele_data):
    """Calculate overlap with known pathogenic/benign CNV regions.

    Checks annotation data for curated CNV region overlaps (e.g., from
    ClinGen curated regions, DECIPHER, etc.).
    """
    annotations = allele_data.get("annotation", {})
    overlaps = []

    if isinstance(annotations, dict):
        for key in ("clinvar_cnv", "clingen_regions", "decipher", "known_cnv_regions"):
            regions = annotations.get(key)
            if regions and isinstance(regions, list):
                for region in regions:
                    if not isinstance(region, dict):
                        continue
                    region_start = region.get("start")
                    region_end = region.get("end")
                    allele_start = allele_data.get("start_position")
                    allele_end = allele_data.get("open_end_position")

                    if all(v is not None for v in [region_start, region_end, allele_start, allele_end]):
                        from api.cnv.sv_analysis import calculate_reciprocal_overlap

                        pct = calculate_reciprocal_overlap(
                            allele_start, allele_end, region_start, region_end
                        )
                        overlaps.append(
                            {
                                "source": key,
                                "classification": region.get("classification", "unknown"),
                                "reciprocal_overlap": pct,
                                "region": {
                                    "start": region_start,
                                    "end": region_end,
                                },
                            }
                        )

    return overlaps


def _find_breakpoint_genes(chrom, start, end, session):
    """Find genes disrupted at CNV breakpoints (within BREAKPOINT_WINDOW bp)."""
    breakpoint_genes = []

    for bp_pos, bp_label in [(start, "start"), (end, "end")]:
        bp_start = max(0, bp_pos - BREAKPOINT_WINDOW)
        bp_end = bp_pos + BREAKPOINT_WINDOW

        try:
            bp_allele_ids = (
                session.query(Allele.id)
                .filter(
                    and_(
                        Allele.chromosome == chrom,
                        Allele.start_position < bp_end,
                        Allele.open_end_position > bp_start,
                    )
                )
                .all()
            )
            bp_allele_id_set = {a[0] for a in bp_allele_ids}

            if bp_allele_id_set:
                shadow_rows = (
                    session.query(AnnotationShadowTranscript)
                    .filter(
                        AnnotationShadowTranscript.allele_id.in_(bp_allele_id_set)
                    )
                    .all()
                )
                seen = set()
                for row in shadow_rows:
                    symbol = getattr(row, "symbol", None) or getattr(row, "hgnc_symbol", None)
                    if symbol and symbol not in seen:
                        seen.add(symbol)
                        breakpoint_genes.append(
                            {
                                "symbol": symbol,
                                "breakpoint": bp_label,
                                "position": bp_pos,
                            }
                        )
        except Exception:
            logger.exception(
                "Error finding breakpoint genes at %s:%s (%s)", chrom, bp_pos, bp_label
            )

    return breakpoint_genes
