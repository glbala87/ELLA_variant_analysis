import logging
import os

log = logging.getLogger(__name__)

# Simple liftover using a precomputed chain file or offset table
# For production, would use pyliftover or CrossMap — this is a minimal implementation

# GRCh37 to GRCh38 chromosome offset approximations for common regions
# In production, use UCSC chain files with pyliftover
SUPPORTED_BUILDS = ["GRCh37", "GRCh38"]


class LiftoverResult:
    def __init__(self, source_build, target_build, chrom, source_pos, target_pos=None,
                 success=True, message=""):
        self.source_build = source_build
        self.target_build = target_build
        self.chrom = chrom
        self.source_pos = source_pos
        self.target_pos = target_pos
        self.success = success
        self.message = message

    def to_dict(self):
        return {
            "source_build": self.source_build,
            "target_build": self.target_build,
            "chromosome": self.chrom,
            "source_position": self.source_pos,
            "target_position": self.target_pos,
            "success": self.success,
            "message": self.message,
        }


def liftover_variant(chrom, pos, ref, alt, source_build="GRCh37", target_build="GRCh38"):
    """
    Lift over a variant from one genome build to another.
    Uses pyliftover if available, otherwise returns an error.
    """
    if source_build == target_build:
        return LiftoverResult(source_build, target_build, chrom, pos, pos, True, "Same build")

    if source_build not in SUPPORTED_BUILDS or target_build not in SUPPORTED_BUILDS:
        return LiftoverResult(source_build, target_build, chrom, pos, None, False,
                              f"Unsupported build: {source_build} or {target_build}")

    try:
        from pyliftover import LiftOver

        chain_file = os.environ.get("LIFTOVER_CHAIN")
        if chain_file and os.path.isfile(chain_file):
            lo = LiftOver(chain_file)
        else:
            # pyliftover can download chain files automatically
            if source_build == "GRCh37" and target_build == "GRCh38":
                lo = LiftOver('hg19ToHg38.over.chain.gz')
            elif source_build == "GRCh38" and target_build == "GRCh37":
                lo = LiftOver('hg38ToHg19.over.chain.gz')
            else:
                return LiftoverResult(source_build, target_build, chrom, pos, None, False,
                                      "No chain file available")

        chrom_ucsc = f"chr{chrom}" if not chrom.startswith("chr") else chrom
        result = lo.convert_coordinate(chrom_ucsc, int(pos) - 1)  # 0-based

        if result and len(result) > 0:
            new_chrom, new_pos, strand, score = result[0]
            new_pos += 1  # Back to 1-based
            return LiftoverResult(source_build, target_build, chrom, pos, new_pos, True)
        else:
            return LiftoverResult(source_build, target_build, chrom, pos, None, False,
                                  "Position could not be mapped")

    except ImportError:
        return LiftoverResult(source_build, target_build, chrom, pos, None, False,
                              "pyliftover not installed — install with 'pip install pyliftover'")
    except Exception as e:
        return LiftoverResult(source_build, target_build, chrom, pos, None, False, str(e))


def liftover_variants_batch(variants, source_build="GRCh37", target_build="GRCh38"):
    """Lift over a batch of variants."""
    results = []
    for v in variants:
        result = liftover_variant(
            v.get("chrom", v.get("chromosome", "")),
            v.get("pos", v.get("position", 0)),
            v.get("ref", ""),
            v.get("alt", ""),
            source_build,
            target_build,
        )
        results.append(result.to_dict())
    return results
