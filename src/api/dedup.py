import hashlib
import re

from vardb.datamodel.annotationjob import AnnotationJob


def compute_variant_hash(data):
    """
    Normalizes VCF/HGVSc input and computes a SHA-256 hash.

    Normalization steps:
    - Strip leading/trailing whitespace from each line
    - Remove empty lines
    - Sort variant lines (non-header lines)
    - Normalize chromosome names (chr1 -> 1, chrX -> X, etc.)
    """
    if data is None:
        return None

    lines = data.strip().split("\n")

    header_lines = []
    variant_lines = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            header_lines.append(stripped)
        else:
            # Normalize chromosome names: chr1 -> 1, chrX -> X, etc.
            normalized = re.sub(r"^chr", "", stripped, flags=re.IGNORECASE)
            variant_lines.append(normalized)

    # Sort variant lines for consistent ordering
    variant_lines.sort()

    normalized_content = "\n".join(header_lines + variant_lines)
    return hashlib.sha256(normalized_content.encode("utf-8")).hexdigest()


def find_duplicate_jobs(session, variant_hash, exclude_id=None):
    """
    Queries AnnotationJob for matching hashes with status DONE.

    :param session: SQLAlchemy session
    :param variant_hash: SHA-256 hash to search for
    :param exclude_id: Optional job ID to exclude from results
    :returns: List of matching AnnotationJob instances
    """
    if variant_hash is None:
        return []

    query = session.query(AnnotationJob).filter(
        AnnotationJob.variant_hash == variant_hash,
        AnnotationJob.status == "DONE",
    )

    if exclude_id is not None:
        query = query.filter(AnnotationJob.id != exclude_id)

    return query.all()
