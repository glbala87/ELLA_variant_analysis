import logging

log = logging.getLogger(__name__)


class InheritancePattern:
    AUTOSOMAL_DOMINANT = "autosomal_dominant"
    AUTOSOMAL_RECESSIVE = "autosomal_recessive"
    X_LINKED = "x_linked"
    DE_NOVO = "de_novo"
    COMPOUND_HET = "compound_heterozygous"
    INHERITED = "inherited"
    UNKNOWN = "unknown"


def check_de_novo(proband_gt, father_gt, mother_gt):
    """Check if variant is de novo (present in proband, absent in both parents)."""
    if proband_gt in (None, "./."):
        return False
    proband_has_alt = "1" in proband_gt
    father_has_alt = father_gt is not None and "1" in father_gt
    mother_has_alt = mother_gt is not None and "1" in mother_gt
    return proband_has_alt and not father_has_alt and not mother_has_alt


def check_inheritance(proband_gt, father_gt, mother_gt, chrom="autosome"):
    """Determine inheritance pattern for a variant."""
    if not proband_gt or proband_gt == "./.":
        return InheritancePattern.UNKNOWN

    proband_has_alt = "1" in proband_gt
    if not proband_has_alt:
        return InheritancePattern.UNKNOWN

    father_has = father_gt is not None and "1" in father_gt
    mother_has = mother_gt is not None and "1" in mother_gt

    is_hom = proband_gt in ("1/1", "1|1")

    if not father_has and not mother_has:
        return InheritancePattern.DE_NOVO

    if is_hom:
        if father_has and mother_has:
            return InheritancePattern.AUTOSOMAL_RECESSIVE

    if father_has or mother_has:
        if chrom in ("X", "chrX"):
            return InheritancePattern.X_LINKED
        return InheritancePattern.AUTOSOMAL_DOMINANT

    return InheritancePattern.INHERITED


def analyze_family_variants(variants, pedigree):
    """
    Analyze variants across family members.

    variants: list of dicts with keys: chrom, pos, ref, alt, genotypes={sample_id: gt_string}
    pedigree: Pedigree object

    Returns list of variant dicts with added inheritance_pattern and de_novo fields.
    """
    results = []

    if not pedigree.proband:
        return [dict(v, inheritance_pattern=InheritancePattern.UNKNOWN, de_novo=False) for v in variants]

    father, mother = pedigree.get_parents(pedigree.proband.sample_id)

    for variant in variants:
        genotypes = variant.get("genotypes", {})
        proband_gt = genotypes.get(pedigree.proband.sample_id)
        father_gt = genotypes.get(father.sample_id) if father else None
        mother_gt = genotypes.get(mother.sample_id) if mother else None

        chrom = variant.get("chrom", "autosome")
        de_novo = check_de_novo(proband_gt, father_gt, mother_gt)
        pattern = check_inheritance(proband_gt, father_gt, mother_gt, chrom)

        result = dict(variant)
        result["de_novo"] = de_novo
        result["inheritance_pattern"] = pattern
        result["proband_gt"] = proband_gt
        result["father_gt"] = father_gt
        result["mother_gt"] = mother_gt
        results.append(result)

    return results


def find_compound_hets(variants, pedigree):
    """Find potential compound heterozygous variants (two het variants in same gene)."""
    if not pedigree.proband:
        return []

    father, mother = pedigree.get_parents(pedigree.proband.sample_id)

    # Group by gene
    gene_variants = {}
    for v in variants:
        gene = v.get("gene", "unknown")
        if gene not in gene_variants:
            gene_variants[gene] = []
        gene_variants[gene].append(v)

    compound_hets = []
    for gene, gene_vars in gene_variants.items():
        het_vars = []
        for v in gene_vars:
            gt = v.get("genotypes", {}).get(pedigree.proband.sample_id, "")
            if gt in ("0/1", "0|1", "1/0", "1|0"):
                het_vars.append(v)

        if len(het_vars) >= 2:
            # Check if variants come from different parents (trans configuration)
            for i, v1 in enumerate(het_vars):
                for v2 in het_vars[i+1:]:
                    g1_f = v1.get("genotypes", {}).get(father.sample_id if father else "", "")
                    g1_m = v1.get("genotypes", {}).get(mother.sample_id if mother else "", "")
                    g2_f = v2.get("genotypes", {}).get(father.sample_id if father else "", "")
                    g2_m = v2.get("genotypes", {}).get(mother.sample_id if mother else "", "")

                    # Check trans: one from father, one from mother
                    v1_from_father = "1" in g1_f and "1" not in g1_m
                    v1_from_mother = "1" in g1_m and "1" not in g1_f
                    v2_from_father = "1" in g2_f and "1" not in g2_m
                    v2_from_mother = "1" in g2_m and "1" not in g2_f

                    is_trans = (v1_from_father and v2_from_mother) or (v1_from_mother and v2_from_father)

                    compound_hets.append({
                        "gene": gene,
                        "variant_1": {"chrom": v1["chrom"], "pos": v1["pos"], "ref": v1["ref"], "alt": v1["alt"]},
                        "variant_2": {"chrom": v2["chrom"], "pos": v2["pos"], "ref": v2["ref"], "alt": v2["alt"]},
                        "confirmed_trans": is_trans,
                    })

    return compound_hets
