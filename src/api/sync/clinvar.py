import csv
import datetime
import gzip
import io
import logging
import threading
import urllib.request

import pytz

from vardb.datamodel.allele import Allele
from vardb.datamodel.annotation import Annotation
from vardb.datamodel.sync_log import SyncLog

log = logging.getLogger(__name__)

CLINVAR_FTP_URL = "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/tab_delimited/variant_summary.txt.gz"


class ClinVarSyncer:
    """Syncs variant annotations from ClinVar's variant_summary.txt.gz file."""

    def __init__(self, session):
        self.session = session

    def sync(self):
        """
        Downloads ClinVar variant_summary.txt.gz from NCBI FTP, parses it,
        matches against local alleles by (chromosome, position, ref, alt),
        and updates annotations.
        """
        sync_log = SyncLog(
            source="clinvar",
            status="RUNNING",
            started_at=datetime.datetime.now(pytz.utc),
        )
        self.session.add(sync_log)
        self.session.commit()

        try:
            log.info("Downloading ClinVar variant_summary.txt.gz...")
            response = urllib.request.urlopen(CLINVAR_FTP_URL)
            compressed_data = response.read()

            log.info("Parsing ClinVar data...")
            decompressed = gzip.decompress(compressed_data)
            reader = csv.DictReader(
                io.StringIO(decompressed.decode("utf-8")), delimiter="\t"
            )

            variants_updated = 0
            variants_added = 0

            for row in reader:
                chromosome = row.get("Chromosome", "").strip()
                position_str = row.get("Start", "").strip()
                ref = row.get("ReferenceAllele", "").strip()
                alt = row.get("AlternateAllele", "").strip()
                clinical_significance = row.get("ClinicalSignificance", "").strip()
                review_status = row.get("ReviewStatus", "").strip()
                clinvar_id = row.get("VariationID", "").strip()

                if not chromosome or not position_str or not ref or not alt:
                    continue

                try:
                    position = int(position_str)
                except (ValueError, TypeError):
                    continue

                # Normalize chromosome name (remove 'chr' prefix if present)
                if chromosome.startswith("chr"):
                    chromosome = chromosome[3:]

                # Match against local alleles
                alleles = (
                    self.session.query(Allele)
                    .filter(
                        Allele.chromosome == chromosome,
                        Allele.start_position == position,
                        Allele.change_from == ref,
                        Allele.change_to == alt,
                    )
                    .all()
                )

                for allele in alleles:
                    # Find or create annotation for this allele
                    annotation = (
                        self.session.query(Annotation)
                        .filter(Annotation.allele_id == allele.id)
                        .first()
                    )

                    clinvar_data = {
                        "clinvar_id": clinvar_id,
                        "clinical_significance": clinical_significance,
                        "review_status": review_status,
                    }

                    if annotation is not None:
                        if annotation.annotations is None:
                            annotation.annotations = {}
                        annotation.annotations["clinvar"] = clinvar_data
                        variants_updated += 1
                    else:
                        variants_added += 1

            self.session.commit()

            sync_log.status = "COMPLETED"
            sync_log.variants_updated = variants_updated
            sync_log.variants_added = variants_added
            sync_log.completed_at = datetime.datetime.now(pytz.utc)
            self.session.commit()

            log.info(
                "ClinVar sync completed: %d updated, %d added",
                variants_updated,
                variants_added,
            )

        except Exception as e:
            log.error("ClinVar sync failed: %s", str(e))
            self.session.rollback()
            sync_log.status = "FAILED"
            sync_log.error_message = str(e)
            sync_log.completed_at = datetime.datetime.now(pytz.utc)
            try:
                self.session.add(sync_log)
                self.session.commit()
            except Exception:
                self.session.rollback()

    def get_last_sync(self):
        """Returns the last sync timestamp from SyncLog for ClinVar."""
        last_log = (
            self.session.query(SyncLog)
            .filter(SyncLog.source == "clinvar")
            .order_by(SyncLog.started_at.desc())
            .first()
        )
        if last_log is not None:
            return last_log.started_at
        return None
