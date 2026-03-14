import logging

log = logging.getLogger(__name__)

# ACMG/AMP criteria thresholds
POPULATION_FREQ_THRESHOLDS = {
    "BA1": 0.05,  # >5% in any population = standalone benign
    "BS1": 0.01,  # >1% = strong benign
    "PM2": 0.0001,  # <0.01% = moderate pathogenic (absent/rare)
}

CONSEQUENCE_WEIGHTS = {
    "transcript_ablation": {"PVS1": True},
    "splice_acceptor_variant": {"PVS1": True},
    "splice_donor_variant": {"PVS1": True},
    "stop_gained": {"PVS1": True},
    "frameshift_variant": {"PVS1": True},
    "stop_lost": {"PM4": True},
    "start_lost": {"PM4": True},
    "inframe_insertion": {"PM4": True},
    "inframe_deletion": {"PM4": True},
    "missense_variant": {"PP3_or_BP4": True},  # depends on in-silico prediction
    "synonymous_variant": {"BP7": True},
}

PREDICTION_THRESHOLDS = {
    "SIFT": {"deleterious": "PP3", "tolerated": "BP4"},
    "PolyPhen": {"probably_damaging": "PP3", "possibly_damaging": "PP3", "benign": "BP4"},
    "REVEL": {"pathogenic_threshold": 0.5, "benign_threshold": 0.25},
    "CADD": {"pathogenic_threshold": 20},
}


class ACMGClassifier:
    def __init__(self):
        self.criteria = {}

    def classify(self, allele_data, annotation_data):
        """
        Auto-suggest ACMG criteria based on variant annotation.

        Returns: {
            "suggested_criteria": [{"code": "PVS1", "strength": "very_strong", "reason": "..."}],
            "suggested_classification": "pathogenic|likely_pathogenic|uncertain|likely_benign|benign",
            "confidence": 0.0-1.0,
            "warnings": []
        }
        """
        criteria = []
        warnings = []

        # Check population frequency (BA1, BS1, PM2)
        criteria.extend(self._check_population_frequency(annotation_data))

        # Check consequence type (PVS1, PM4, BP7)
        criteria.extend(self._check_consequence(annotation_data))

        # Check in-silico predictions (PP3, BP4)
        criteria.extend(self._check_predictions(annotation_data))

        # Check ClinVar (PP5, BP6)
        criteria.extend(self._check_clinvar(annotation_data))

        # Check conservation
        criteria.extend(self._check_conservation(annotation_data))

        # Calculate final classification using ACMG combining rules
        classification = self._combine_criteria(criteria)
        confidence = self._calculate_confidence(criteria)

        return {
            "suggested_criteria": criteria,
            "suggested_classification": classification,
            "confidence": confidence,
            "warnings": warnings,
        }

    def _check_population_frequency(self, annotation):
        """Check gnomAD/ExAC frequencies against ACMG thresholds."""
        criteria = []
        frequencies = annotation.get("frequencies", {})

        max_freq = 0.0
        for source, pops in frequencies.items():
            for pop, freq_data in pops.items():
                if isinstance(freq_data, dict):
                    af = freq_data.get("freq", {}).get("AF", 0) or 0
                else:
                    af = freq_data or 0
                max_freq = max(max_freq, float(af))

        if max_freq > POPULATION_FREQ_THRESHOLDS["BA1"]:
            criteria.append(
                {
                    "code": "BA1",
                    "strength": "standalone",
                    "reason": f"Population frequency {max_freq:.4f} > 5%",
                }
            )
        elif max_freq > POPULATION_FREQ_THRESHOLDS["BS1"]:
            criteria.append(
                {
                    "code": "BS1",
                    "strength": "strong",
                    "reason": f"Population frequency {max_freq:.4f} > 1%",
                }
            )
        elif max_freq < POPULATION_FREQ_THRESHOLDS["PM2"]:
            criteria.append(
                {
                    "code": "PM2",
                    "strength": "moderate",
                    "reason": f"Absent/rare in population databases (AF={max_freq:.6f})",
                }
            )

        return criteria

    def _check_consequence(self, annotation):
        """Check variant consequence type."""
        criteria = []
        consequences = annotation.get("consequences", [])
        if isinstance(consequences, str):
            consequences = [consequences]

        for csq in consequences:
            if csq in CONSEQUENCE_WEIGHTS:
                weights = CONSEQUENCE_WEIGHTS[csq]
                if weights.get("PVS1"):
                    criteria.append(
                        {
                            "code": "PVS1",
                            "strength": "very_strong",
                            "reason": f"Null variant: {csq}",
                        }
                    )
                if weights.get("PM4"):
                    criteria.append(
                        {
                            "code": "PM4",
                            "strength": "moderate",
                            "reason": f"Protein length change: {csq}",
                        }
                    )
                if weights.get("BP7"):
                    criteria.append(
                        {
                            "code": "BP7",
                            "strength": "supporting",
                            "reason": "Synonymous variant with no splice impact predicted",
                        }
                    )

        return criteria

    def _check_predictions(self, annotation):
        """Check in-silico prediction tools."""
        criteria = []
        predictions = annotation.get("predictions", {})

        pathogenic_count = 0
        benign_count = 0

        sift = predictions.get("sift", {})
        if isinstance(sift, dict):
            pred = sift.get("prediction", "")
        else:
            pred = str(sift)
        if "deleterious" in pred.lower():
            pathogenic_count += 1
        elif "tolerated" in pred.lower():
            benign_count += 1

        polyphen = predictions.get("polyphen", {})
        if isinstance(polyphen, dict):
            pred = polyphen.get("prediction", "")
        else:
            pred = str(polyphen)
        if "damaging" in pred.lower():
            pathogenic_count += 1
        elif "benign" in pred.lower():
            benign_count += 1

        revel = predictions.get("revel", None)
        if revel is not None:
            try:
                revel_score = (
                    float(revel) if not isinstance(revel, dict) else float(revel.get("score", 0))
                )
                if revel_score >= PREDICTION_THRESHOLDS["REVEL"]["pathogenic_threshold"]:
                    pathogenic_count += 1
                elif revel_score <= PREDICTION_THRESHOLDS["REVEL"]["benign_threshold"]:
                    benign_count += 1
            except (ValueError, TypeError):
                pass

        if pathogenic_count >= 2:
            criteria.append(
                {
                    "code": "PP3",
                    "strength": "supporting",
                    "reason": f"Multiple in-silico tools predict damaging ({pathogenic_count} tools)",
                }
            )
        elif benign_count >= 2:
            criteria.append(
                {
                    "code": "BP4",
                    "strength": "supporting",
                    "reason": f"Multiple in-silico tools predict benign ({benign_count} tools)",
                }
            )

        return criteria

    def _check_clinvar(self, annotation):
        """Check ClinVar classifications."""
        criteria = []
        clinvar = annotation.get("clinvar", {})
        if isinstance(clinvar, dict):
            significance = clinvar.get("clinical_significance", "")
            review_status = clinvar.get("review_status", "")

            has_expert_review = (
                "expert" in review_status.lower() or "practice" in review_status.lower()
            )

            if "pathogenic" in significance.lower() and has_expert_review:
                criteria.append(
                    {
                        "code": "PP5",
                        "strength": "supporting",
                        "reason": f"ClinVar: {significance} ({review_status})",
                    }
                )
            elif "benign" in significance.lower() and has_expert_review:
                criteria.append(
                    {
                        "code": "BP6",
                        "strength": "supporting",
                        "reason": f"ClinVar: {significance} ({review_status})",
                    }
                )

        return criteria

    def _check_conservation(self, annotation):
        """Check conservation scores."""
        criteria = []
        conservation = annotation.get("conservation", {})

        phylop = conservation.get("phylop", None)
        if phylop is not None:
            try:
                score = float(phylop)
                if score > 2.0:
                    criteria.append(
                        {
                            "code": "PP3_conservation",
                            "strength": "supporting",
                            "reason": f"Highly conserved position (phyloP={score:.2f})",
                        }
                    )
            except (ValueError, TypeError):
                pass

        return criteria

    def _combine_criteria(self, criteria):
        """Apply ACMG combining rules to determine classification."""
        strength_map = {
            "standalone": 4,
            "very_strong": 4,
            "strong": 3,
            "moderate": 2,
            "supporting": 1,
        }

        pathogenic_codes = {
            "PVS1",
            "PS1",
            "PS2",
            "PS3",
            "PS4",
            "PM1",
            "PM2",
            "PM3",
            "PM4",
            "PM5",
            "PM6",
            "PP1",
            "PP2",
            "PP3",
            "PP4",
            "PP5",
        }
        benign_codes = {
            "BA1",
            "BS1",
            "BS2",
            "BS3",
            "BS4",
            "BP1",
            "BP2",
            "BP3",
            "BP4",
            "BP5",
            "BP6",
            "BP7",
        }

        has_standalone_benign = False
        has_pvs = False
        path_strong = 0
        path_moderate = 0
        path_supporting = 0
        benign_strong = 0
        benign_supporting = 0

        for c in criteria:
            code = c["code"].split("_")[0]  # Handle PP3_conservation etc.
            strength = c["strength"]

            if code == "BA1":
                has_standalone_benign = True
            elif code in pathogenic_codes:
                if strength == "very_strong":
                    has_pvs = True
                elif strength == "strong":
                    path_strong += 1
                elif strength == "moderate":
                    path_moderate += 1
                elif strength == "supporting":
                    path_supporting += 1
            elif code in benign_codes:
                if strength == "strong":
                    benign_strong += 1
                elif strength == "supporting":
                    benign_supporting += 1

        # ACMG combining rules
        if has_standalone_benign:
            return "benign"

        if benign_strong >= 2 or (benign_strong >= 1 and benign_supporting >= 1):
            return "benign"
        if benign_strong >= 1:
            return "likely_benign"

        # Pathogenic
        if has_pvs and (
            path_strong >= 1
            or path_moderate >= 2
            or (path_moderate >= 1 and path_supporting >= 1)
            or path_supporting >= 2
        ):
            return "pathogenic"
        if path_strong >= 2:
            return "pathogenic"
        if has_pvs and path_moderate >= 1:
            return "likely_pathogenic"
        if has_pvs and path_supporting >= 1:
            return "likely_pathogenic"
        if path_strong >= 1 and path_moderate >= 1:
            return "likely_pathogenic"
        if path_strong >= 1 and path_supporting >= 2:
            return "likely_pathogenic"
        if path_moderate >= 3:
            return "likely_pathogenic"
        if path_moderate >= 2 and path_supporting >= 2:
            return "likely_pathogenic"

        return "uncertain_significance"

    def _calculate_confidence(self, criteria):
        """Calculate confidence score (0-1) based on criteria count and strength."""
        if not criteria:
            return 0.0

        total_weight = 0
        for c in criteria:
            weights = {
                "standalone": 1.0,
                "very_strong": 0.9,
                "strong": 0.7,
                "moderate": 0.5,
                "supporting": 0.3,
            }
            total_weight += weights.get(c["strength"], 0.1)

        return min(1.0, total_weight / 3.0)


# Global classifier instance
classifier = ACMGClassifier()
