"""Structural variant analysis utilities.

Provides breakpoint analysis, overlapping CNV detection, reciprocal overlap
calculation, compound CNV detection, and summary statistics.
"""

import logging
from collections import Counter

from sqlalchemy import and_, func
from sqlalchemy.orm.session import Session

from vardb.datamodel.allele import Allele
from vardb.datamodel.annotationshadow import AnnotationShadowTranscript

logger = logging.getLogger(__name__)

# SV/CNV change types
CNV_CHANGE_TYPES = ("del", "dup", "dup_tandem", "del_me", "ins_me", "inv", "bnd")

# Breakpoint proximity window in base pairs
DEFAULT_BREAKPOINT_WINDOW = 10000


def analyze_breakpoints(chrom, start, end, session, window=DEFAULT_BREAKPOINT_WINDOW):
    """Find genes at or near CNV breakpoints.

    Searches within a configurable window (default 10 kb) around both
    the start and end breakpoints.

    Args:
        chrom: Chromosome name.
        start: CNV start position.
        end: CNV end position.
        session: SQLAlchemy session.
        window: Search window in bp around each breakpoint.

    Returns:
        Dict with 'start_breakpoint' and 'end_breakpoint' gene lists.
    """
    result = {"start_breakpoint": [], "end_breakpoint": []}

    for bp_pos, bp_key in [(start, "start_breakpoint"), (end, "end_breakpoint")]:
        bp_start = max(0, bp_pos - window)
        bp_end = bp_pos + window

        try:
            allele_ids = [
                row[0]
                for row in session.query(Allele.id)
                .filter(
                    and_(
                        Allele.chromosome == chrom,
                        Allele.start_position < bp_end,
                        Allele.open_end_position > bp_start,
                    )
                )
                .all()
            ]

            if allele_ids:
                shadow_rows = (
                    session.query(AnnotationShadowTranscript)
                    .filter(AnnotationShadowTranscript.allele_id.in_(allele_ids))
                    .all()
                )
                seen = set()
                for row in shadow_rows:
                    symbol = getattr(row, "symbol", None) or getattr(row, "hgnc_symbol", None)
                    transcript = getattr(row, "transcript", None)
                    if symbol and symbol not in seen:
                        seen.add(symbol)
                        result[bp_key].append(
                            {
                                "symbol": symbol,
                                "transcript": transcript,
                                "distance_to_breakpoint": abs(bp_pos - start),
                            }
                        )
        except Exception:
            logger.exception("Error analyzing breakpoint at %s:%s", chrom, bp_pos)

    return result


def find_overlapping_cnvs(chrom, start, end, session):
    """Find other CNVs in the database that overlap the given region.

    Args:
        chrom: Chromosome name.
        start: Region start position.
        end: Region end position.
        session: SQLAlchemy session.

    Returns:
        List of dicts with overlapping CNV allele information.
    """
    try:
        overlapping = (
            session.query(Allele)
            .filter(
                and_(
                    Allele.chromosome == chrom,
                    Allele.caller_type == "cnv",
                    Allele.start_position < end,
                    Allele.open_end_position > start,
                )
            )
            .all()
        )

        results = []
        for a in overlapping:
            overlap_pct = calculate_reciprocal_overlap(start, end, a.start_position, a.open_end_position)
            results.append(
                {
                    "allele_id": a.id,
                    "chromosome": a.chromosome,
                    "start_position": a.start_position,
                    "open_end_position": a.open_end_position,
                    "change_type": a.change_type,
                    "length": a.length,
                    "reciprocal_overlap": overlap_pct,
                }
            )

        return results

    except Exception:
        logger.exception("Error finding overlapping CNVs for %s:%s-%s", chrom, start, end)
        return []


def calculate_reciprocal_overlap(start1, end1, start2, end2):
    """Calculate reciprocal overlap percentage between two genomic intervals.

    Reciprocal overlap is the intersection length divided by the length
    of the smaller interval, expressed as a fraction between 0 and 1.

    Args:
        start1, end1: First interval coordinates.
        start2, end2: Second interval coordinates.

    Returns:
        Float between 0.0 and 1.0.
    """
    overlap_start = max(start1, start2)
    overlap_end = min(end1, end2)
    overlap_length = max(0, overlap_end - overlap_start)

    len1 = max(1, end1 - start1)
    len2 = max(1, end2 - start2)
    smaller = min(len1, len2)

    return round(overlap_length / smaller, 4) if smaller > 0 else 0.0


def detect_compound_cnvs(allele_ids, session):
    """Find CNVs that together span a gene region.

    Looks for sets of CNVs on the same chromosome that, when combined,
    cover a larger contiguous region than any individual CNV.

    Args:
        allele_ids: List of allele IDs to consider.
        session: SQLAlchemy session.

    Returns:
        List of compound CNV groups, each a dict with allele_ids,
        combined_region, and affected_genes.
    """
    if not allele_ids:
        return []

    try:
        alleles = (
            session.query(Allele)
            .filter(
                and_(
                    Allele.id.in_(allele_ids),
                    Allele.caller_type == "cnv",
                )
            )
            .order_by(Allele.chromosome, Allele.start_position)
            .all()
        )

        # Group by chromosome
        by_chrom = {}
        for a in alleles:
            by_chrom.setdefault(a.chromosome, []).append(a)

        compound_groups = []

        for chrom, chrom_alleles in by_chrom.items():
            if len(chrom_alleles) < 2:
                continue

            # Merge overlapping/adjacent intervals
            sorted_alleles = sorted(chrom_alleles, key=lambda x: x.start_position)
            groups = []
            current_group = [sorted_alleles[0]]
            current_end = sorted_alleles[0].open_end_position

            for a in sorted_alleles[1:]:
                if a.start_position <= current_end:
                    current_group.append(a)
                    current_end = max(current_end, a.open_end_position)
                else:
                    if len(current_group) > 1:
                        groups.append(current_group)
                    current_group = [a]
                    current_end = a.open_end_position

            if len(current_group) > 1:
                groups.append(current_group)

            for group in groups:
                combined_start = min(a.start_position for a in group)
                combined_end = max(a.open_end_position for a in group)
                compound_groups.append(
                    {
                        "allele_ids": [a.id for a in group],
                        "chromosome": chrom,
                        "combined_start": combined_start,
                        "combined_end": combined_end,
                        "combined_length": combined_end - combined_start,
                        "num_cnvs": len(group),
                    }
                )

        return compound_groups

    except Exception:
        logger.exception("Error detecting compound CNVs")
        return []


def get_cnv_summary_stats(session):
    """Aggregate statistics for CNVs in the database.

    Returns:
        Dict with total counts by type, average size, and size distribution.
    """
    try:
        cnv_alleles = (
            session.query(Allele)
            .filter(Allele.caller_type == "cnv")
            .all()
        )

        total = len(cnv_alleles)

        if total == 0:
            return {
                "total_cnvs": 0,
                "by_type": {},
                "average_size": 0,
                "size_distribution": {
                    "small_lt_100kb": 0,
                    "medium_100kb_1mb": 0,
                    "large_1mb_5mb": 0,
                    "very_large_gt_5mb": 0,
                },
            }

        type_counts = Counter(a.change_type for a in cnv_alleles)
        sizes = [abs(a.length) for a in cnv_alleles if a.length is not None]
        avg_size = int(sum(sizes) / len(sizes)) if sizes else 0

        size_dist = {
            "small_lt_100kb": sum(1 for s in sizes if s < 100_000),
            "medium_100kb_1mb": sum(1 for s in sizes if 100_000 <= s < 1_000_000),
            "large_1mb_5mb": sum(1 for s in sizes if 1_000_000 <= s < 5_000_000),
            "very_large_gt_5mb": sum(1 for s in sizes if s >= 5_000_000),
        }

        return {
            "total_cnvs": total,
            "by_type": dict(type_counts),
            "average_size": avg_size,
            "size_distribution": size_dist,
        }

    except Exception:
        logger.exception("Error computing CNV summary stats")
        return {"total_cnvs": 0, "by_type": {}, "average_size": 0, "size_distribution": {}}
