import re
import logging

log = logging.getLogger(__name__)

# QC thresholds
QC_THRESHOLDS = {
    "min_read_depth": 20,
    "min_genotype_quality": 20,
    "min_allele_balance": 0.15,
    "max_allele_balance": 0.85,
    "min_mapping_quality": 30,
}

class VCFQualityReport:
    """Quality control report for a VCF file."""

    def __init__(self):
        self.total_variants = 0
        self.pass_variants = 0
        self.filtered_variants = 0
        self.low_quality_variants = []
        self.warnings = []
        self.summary = {}
        self.per_chromosome = {}
        self.quality_distribution = {"high": 0, "medium": 0, "low": 0}

    def to_dict(self):
        return {
            "total_variants": self.total_variants,
            "pass_variants": self.pass_variants,
            "filtered_variants": self.filtered_variants,
            "pass_rate": self.pass_variants / max(self.total_variants, 1),
            "low_quality_variants": self.low_quality_variants[:100],  # Cap at 100
            "low_quality_count": len(self.low_quality_variants),
            "warnings": self.warnings,
            "quality_distribution": self.quality_distribution,
            "per_chromosome": self.per_chromosome,
            "overall_quality": self._overall_quality(),
        }

    def _overall_quality(self):
        if self.total_variants == 0:
            return "unknown"
        ratio = self.pass_variants / self.total_variants
        if ratio >= 0.95:
            return "high"
        elif ratio >= 0.80:
            return "medium"
        return "low"


def run_qc(vcf_data, thresholds=None):
    """Run quality control checks on VCF data string."""
    if thresholds is None:
        thresholds = QC_THRESHOLDS

    report = VCFQualityReport()

    lines = vcf_data.strip().split("\n")
    header_fields = []
    format_idx = None
    sample_idx = None

    for line in lines:
        if line.startswith("##"):
            continue
        if line.startswith("#CHROM"):
            header_fields = line.split("\t")
            if "FORMAT" in header_fields:
                format_idx = header_fields.index("FORMAT")
                sample_idx = format_idx + 1
            continue

        if not line.strip():
            continue

        fields = line.split("\t")
        if len(fields) < 5:
            continue

        report.total_variants += 1
        chrom = fields[0]
        pos = fields[1]
        qual = fields[5] if len(fields) > 5 else "."
        filt = fields[6] if len(fields) > 6 else "."

        # Track per-chromosome counts
        if chrom not in report.per_chromosome:
            report.per_chromosome[chrom] = {"total": 0, "pass": 0, "fail": 0}
        report.per_chromosome[chrom]["total"] += 1

        issues = []

        # Check FILTER field
        if filt not in (".", "PASS", ""):
            issues.append(f"Filter: {filt}")

        # Check QUAL
        if qual != ".":
            try:
                q = float(qual)
                if q < thresholds["min_genotype_quality"]:
                    issues.append(f"Low QUAL={q}")
            except ValueError:
                pass

        # Check FORMAT/SAMPLE fields for depth and allele balance
        if format_idx and sample_idx and len(fields) > sample_idx:
            fmt = fields[format_idx].split(":")
            sample = fields[sample_idx].split(":")
            fmt_dict = dict(zip(fmt, sample)) if len(fmt) == len(sample) else {}

            # Read depth (DP)
            dp = fmt_dict.get("DP")
            if dp and dp != ".":
                try:
                    depth = int(dp)
                    if depth < thresholds["min_read_depth"]:
                        issues.append(f"Low depth DP={depth}")
                except ValueError:
                    pass

            # Genotype quality (GQ)
            gq = fmt_dict.get("GQ")
            if gq and gq != ".":
                try:
                    gq_val = int(gq)
                    if gq_val < thresholds["min_genotype_quality"]:
                        issues.append(f"Low GQ={gq_val}")
                except ValueError:
                    pass

            # Allele balance (AD)
            ad = fmt_dict.get("AD")
            if ad and ad != ".":
                try:
                    ad_values = [int(x) for x in ad.split(",")]
                    total_ad = sum(ad_values)
                    if total_ad > 0 and len(ad_values) >= 2:
                        alt_balance = ad_values[1] / total_ad
                        if alt_balance < thresholds["min_allele_balance"] or alt_balance > thresholds["max_allele_balance"]:
                            issues.append(f"Allele balance={alt_balance:.2f}")
                except (ValueError, ZeroDivisionError):
                    pass

        if issues:
            report.filtered_variants += 1
            report.quality_distribution["low" if len(issues) > 1 else "medium"] += 1
            report.low_quality_variants.append({
                "chrom": chrom,
                "pos": pos,
                "ref": fields[3],
                "alt": fields[4],
                "issues": issues,
            })
            report.per_chromosome[chrom]["fail"] += 1
        else:
            report.pass_variants += 1
            report.quality_distribution["high"] += 1
            report.per_chromosome[chrom]["pass"] += 1

    # Generate warnings
    if report.total_variants == 0:
        report.warnings.append("No variants found in VCF")
    elif report.pass_variants / max(report.total_variants, 1) < 0.80:
        report.warnings.append(f"Low pass rate: {report.pass_variants}/{report.total_variants} ({report.pass_variants/report.total_variants*100:.1f}%)")

    if report.filtered_variants > 0:
        report.warnings.append(f"{report.filtered_variants} variants have quality issues")

    return report
