import datetime
import json
import logging
import os
import shlex
import subprocess
import tempfile
import time
import traceback
from typing import Sequence
from pathlib import Path

import pytz
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, joinedload
from vardb.datamodel.annotationjob import AnnotationJob
from vardb.datamodel.batch import AnnotationBatch
from vardb.deposit.analysis_config import AnalysisConfigData
from vardb.deposit.deposit_alleles import DepositAlleles
from vardb.deposit.deposit_analysis import DepositAnalysis

from api.config import config
from api.util.genepanel_to_bed import genepanel_to_bed
from api.webhooks import dispatch_webhook

from anno.annotation.task import Task
from anno.util import extract_data
from anno.sample_utils import read_samples
from api.metrics import metrics

log = logging.getLogger(__name__)

# Job status constants
JOB_STATUS_SUBMITTED = "SUBMITTED"
JOB_STATUS_RUNNING = "RUNNING"
JOB_STATUS_ANNOTATED = "ANNOTATED"
JOB_STATUS_DONE = "DONE"
JOB_STATUS_FAILED_SUBMISSION = "FAILED (SUBMISSION)"
JOB_STATUS_FAILED_ANNOTATION = "FAILED (ANNOTATION)"
JOB_STATUS_FAILED_PROCESSING = "FAILED (PROCESSING)"
JOB_STATUS_FAILED_DEPOSIT = "FAILED (DEPOSIT)"


def _format_error(e):
    """Consistently format exception messages."""
    return "{}: {}".format(e.__class__.__name__, str(e))


def run_preimport(job):
    preimport_script = config["import"].get("preimport_script")
    if preimport_script is None:
        return {"files": {}, "variables": {}}

    if not os.path.isfile(preimport_script):
        raise FileNotFoundError("Preimport script not found: {}".format(preimport_script))
    priority = job.properties.get("priority", 1) if job.properties else 1

    # Use environment variables instead of shell string concatenation to prevent injection
    env = os.environ.copy()
    env["GENEPANEL_NAME"] = str(job.genepanel_name)
    env["GENEPANEL_VERSION"] = str(job.genepanel_version)
    env["SAMPLE_ID"] = str(job.sample_id)
    env["USERGROUP"] = str(job.user.group.name)
    env["PRIORITY"] = str(priority)

    try:
        output = subprocess.check_output(
            [preimport_script],
            env=env,
            stderr=subprocess.PIPE,
        ).decode()
    except subprocess.CalledProcessError as e:
        log.error("Preimport script failed (exit code %d): %s", e.returncode, e.stderr.decode() if e.stderr else "")
        raise RuntimeError("Preimport script failed with exit code {}".format(e.returncode))

    try:
        unparsed_data = json.loads(output)
    except json.JSONDecodeError as e:
        log.error("Preimport script returned invalid JSON: %s", str(e))
        raise RuntimeError("Preimport script returned invalid JSON: {}".format(str(e)))

    if "variables" not in unparsed_data:
        raise RuntimeError("Preimport script output missing 'variables' key")

    parsed_data = {
        "variables": unparsed_data["variables"],
        "files": {},
    }

    for key, path in unparsed_data.get("files", {}).items():
        if not os.path.isfile(path):
            log.error("Preimport file not found: %s", path)
            raise FileNotFoundError("Preimport file not found: {}".format(path))
        filename = os.path.basename(path)
        with open(path, "r") as f:
            contents = f.read()
        parsed_data["files"][key] = (filename, contents)
    return parsed_data


class AnnotationJobsInterface:
    def __init__(self, session: Session):
        self.session = session

    def get_all(self):
        query = self.session.query(AnnotationJob)
        return query.all()

    def get_with_status(self, status):
        if isinstance(status, str):
            status = [status]
        if not isinstance(status, (tuple, list)):
            raise ValueError("status must be a string, tuple, or list")
        return (
            self.session.query(AnnotationJob)
            .options(joinedload(AnnotationJob.user))
            .filter(AnnotationJob.status.in_(status))
        )

    def get_with_id(self, id: int):
        return self.session.query(AnnotationJob).filter(AnnotationJob.id == id).one()

    def create(self, data):
        return AnnotationJob(**data)

    def patch(self, id: int, **kwargs):
        patched = False
        job = self.get_with_id(id)
        allowed_keys = ["status", "message", "task_id", "retry_count", "dead_letter"]
        illegal_keys = set(kwargs) - set(allowed_keys)
        if illegal_keys:
            raise ValueError("Illegal values passed to patch: " + str(illegal_keys))

        if kwargs.get("status") and kwargs["status"] != job.status:
            if "history" not in job.status_history:
                job.status_history["history"] = list()

            job.status_history["history"].insert(
                0, {"time": datetime.datetime.now(pytz.utc).isoformat(), "status": job.status}
            )
            patched = True

        for k, v in list(kwargs.items()):
            if not hasattr(job, k):
                raise ValueError("AnnotationJob has no attribute: {}".format(k))
            if v is not None and getattr(job, k) != v:
                setattr(job, k, v)
                patched = True

        if patched:
            job.date_last_update = datetime.datetime.now(pytz.utc)
        return job

    def deposit(self, id, annotated_vcf):
        job = self.get_with_id(id)
        mode = job.mode
        with tempfile.TemporaryDirectory() as folder:
            vcf_file = Path(folder) / "{}.vcf".format(job.id)
            analysis_file = Path(folder) / "{}.analysis".format(job.id)
            with open(vcf_file, "w") as vcf, open(analysis_file, "w") as af:
                vcf.write(annotated_vcf)
                vcf.flush()

                gp_name = job.genepanel_name
                gp_version = job.genepanel_version

                if mode == "Analysis":
                    analysis_name = job.properties["analysis_name"]
                    append = job.properties["create_or_append"] != "Create"
                    if append:
                        analysis_name = job.properties["analysis_name"]
                    else:
                        analysis_name = "{}.{}_{}".format(analysis_name, gp_name, gp_version)

                    af_data = {
                        "name": analysis_name,
                        "genepanel_name": job.genepanel_name,
                        "genepanel_version": job.genepanel_version,
                        "priority": job.properties.get("priority", 1),
                        "data": [
                            {"vcf": str(vcf_file), "technology": job.properties["sample_type"]}
                        ],
                    }

                    json.dump(af_data, af)
                    af.flush()

                    acd = AnalysisConfigData(analysis_file)
                    da = DepositAnalysis(self.session)
                    da.import_vcf(acd, append=append)

                elif mode in ["Variants", "Single variant"]:
                    deposit = DepositAlleles(self.session)
                    deposit.import_vcf(str(vcf_file), gp_name, gp_version)
                else:
                    raise RuntimeError("Unknown mode: %s" % mode)

    def deposit_file(self, id, vcf_path):
        """Deposit using a VCF file path directly, avoiding reading into memory.

        Unlike deposit(), this method uses the file path as-is instead of
        writing content to a temporary file, which is more efficient for
        large VCF files.
        """
        job = self.get_with_id(id)
        mode = job.mode
        with tempfile.TemporaryDirectory() as folder:
            analysis_file = Path(folder) / "{}.analysis".format(job.id)
            vcf_file = Path(vcf_path)

            gp_name = job.genepanel_name
            gp_version = job.genepanel_version

            if mode == "Analysis":
                analysis_name = job.properties["analysis_name"]
                append = job.properties["create_or_append"] != "Create"
                if append:
                    analysis_name = job.properties["analysis_name"]
                else:
                    analysis_name = "{}.{}_{}".format(analysis_name, gp_name, gp_version)

                af_data = {
                    "name": analysis_name,
                    "genepanel_name": job.genepanel_name,
                    "genepanel_version": job.genepanel_version,
                    "priority": job.properties.get("priority", 1),
                    "data": [
                        {"vcf": str(vcf_file), "technology": job.properties["sample_type"]}
                    ],
                }

                with open(analysis_file, "w") as af:
                    json.dump(af_data, af)

                acd = AnalysisConfigData(analysis_file)
                da = DepositAnalysis(self.session)
                da.import_vcf(acd, append=append)

            elif mode in ["Variants", "Single variant"]:
                deposit = DepositAlleles(self.session)
                deposit.import_vcf(str(vcf_file), gp_name, gp_version)
            else:
                raise RuntimeError("Unknown mode: %s" % mode)

    def delete(self, job: AnnotationJob):
        self.session.delete(job)

    def add(self, data: AnnotationJob):
        self.session.add(data)

    def commit(self):
        self.session.commit()

    def rollback(self):
        self.session.rollback()


class AnnotationServiceInterface:
    """Direct interface to annotation service via Python calls (no HTTP)."""

    def __init__(self, session: Session):
        self.session = session

    def annotate(self, job):
        """Create and queue an annotation task from job data."""
        vcf, hgvsc = extract_data(job.data)
        target_data = {"variables": {}, "files": {}}
        task_id, task_priority = Task.create_task(
            vcf=vcf, hgvsc=hgvsc, target_data=target_data
        )
        Task.queue(task_id, task_priority)
        return {"task_id": task_id}

    def annotate_sample(self, job):
        """Create and queue an annotation task for a sample."""
        regions = genepanel_to_bed(self.session, job.genepanel_name, job.genepanel_version)

        data = run_preimport(job)

        data["variables"]["SAMPLE_ID"] = job.sample_id

        samples = read_samples()
        if job.sample_id not in samples:
            raise ValueError("Sample '{}' not found".format(job.sample_id))
        sample = samples[job.sample_id]

        samples_dir = os.environ.get("SAMPLES")
        if not samples_dir:
            raise RuntimeError("SAMPLES environment variable is not set")
        if "vcf" not in sample:
            raise ValueError("Sample '{}' has no 'vcf' field".format(job.sample_id))
        vcf_file = os.path.join(samples_dir, sample["vcf"])

        task_id, task_priority = Task.create_task(
            vcf=vcf_file,
            hgvsc=None,
            regions=regions,
            target_data=data,
        )
        Task.queue(task_id, task_priority)
        return {"task_id": task_id}

    def process(self, task_id: str):
        """Wait for task completion and return the result file path.

        Returns the file path directly instead of reading file contents
        into memory, avoiding large memory allocations for big VCF files.
        """
        Task.wait_for_task(task_id)
        if Task.is_failed(task_id):
            error_log = Task.get_log(task_id, failed_only=True)
            raise RuntimeError("Annotation task failed: " + error_log)
        return Task.get_result(task_id)

    def status(self, task_id: str = None):
        """Get status of task_id or all tasks."""
        if task_id:
            status = Task.get_status(str(task_id))
            return status[str(task_id)]
        else:
            return Task.get_status_all()

    def search_samples(self, search_term, limit):
        """Search for samples and return results."""
        samples = read_samples()

        if search_term:
            samples = {
                k: v for k, v in samples.items() if search_term.lower() in k.lower()
            }

        result = []
        for k, v in samples.items():
            v_copy = dict(v)
            v_copy.update(name=k)
            result.append(v_copy)

        result = sorted(result, key=lambda x: x["name"])

        if limit:
            result = result[:int(limit)]

        return result

    def annotation_service_running(self):
        """Anno is always running since it's in-process."""
        return True


def process_running(annotation_service, running_jobs):
    for job in running_jobs:
        id = job.id
        status = job.status
        task_id = job.task_id
        try:
            response = annotation_service.status(task_id)
            if not response["active"]:
                status = JOB_STATUS_ANNOTATED
            message = ""
        except Exception as e:
            log.error("Failed to check status for job %s (task %s): %s", id, task_id, str(e))
            status = JOB_STATUS_FAILED_ANNOTATION
            message = _format_error(e)

        yield id, {"task_id": task_id, "status": status, "message": message}


def process_submitted(
    annotation_service: AnnotationServiceInterface, submitted_jobs: Sequence[AnnotationJob]
):
    from api.dedup import compute_variant_hash

    for job in submitted_jobs:
        id = job.id

        # Compute and store variant hash for deduplication
        if job.data is not None and job.variant_hash is None:
            try:
                job.variant_hash = compute_variant_hash(job.data)
            except Exception as e:
                log.warning("Failed to compute variant hash for job %s: %s", id, str(e))

        try:
            if job.data is not None:
                resp = annotation_service.annotate(job)
            elif job.sample_id is not None:
                resp = annotation_service.annotate_sample(job)
            else:
                raise RuntimeError("data or sample_name must be specified to run annotation")
            status = JOB_STATUS_RUNNING
            message = ""
            task_id = resp["task_id"]
        except Exception as e:
            log.error("Failed to submit annotation job %s: %s", id, str(e))
            status = JOB_STATUS_FAILED_SUBMISSION
            message = _format_error(e)
            task_id = ""

        yield id, {"task_id": task_id, "status": status, "message": message}


def process_annotated(
    annotation_service: AnnotationServiceInterface, annotation_jobs, annotated_jobs
):
    for job in annotated_jobs:
        id = job.id
        task_id = job.task_id
        try:
            vcf_path = annotation_service.process(task_id)
            annotation_jobs.commit()
        except Exception as e:
            log.error("Failed to process annotation job %s (task %s): %s", id, task_id, str(e))
            status = JOB_STATUS_FAILED_PROCESSING
            message = _format_error(e)
            yield id, {"status": status, "message": message}
            continue
        if job.sample_id is not None and not config["import"]["automatic_deposit_with_sample_id"]:
            status = JOB_STATUS_DONE
            message = "Analysis has not been automatically imported"
            yield id, {"status": status, "message": message}
            continue
        try:
            annotation_jobs.deposit_file(id, vcf_path)
            status = JOB_STATUS_DONE
            message = ""
        except Exception as e:
            log.error("Failed to deposit annotation job %s: %s", id, str(e))
            annotation_jobs.rollback()
            status = JOB_STATUS_FAILED_DEPOSIT
            message = _format_error(e)

        yield id, {"status": status, "message": message}


def patch_annotation_job(annotation_jobs, id, updates):
    try:
        status = updates.get("status", "")
        if status.startswith("FAILED"):
            job = annotation_jobs.get_with_id(id)
            max_retries = config.get("import", {}).get("max_retries", 3)
            if job.retry_count < max_retries:
                log.info(
                    "Retrying annotation job %s (attempt %d/%d)",
                    id,
                    job.retry_count + 1,
                    max_retries,
                )
                updates["status"] = JOB_STATUS_SUBMITTED
                updates["retry_count"] = job.retry_count + 1
            else:
                log.warning(
                    "Annotation job %s exceeded max retries (%d), moving to dead letter",
                    id,
                    max_retries,
                )
                updates["dead_letter"] = True

        annotation_jobs.patch(id, **updates)
        annotation_jobs.commit()

        # Dispatch webhook notification after successful commit
        status = updates.get("status", "")
        if status == JOB_STATUS_DONE:
            event = "job.completed"
        elif status == JOB_STATUS_RUNNING:
            event = "job.running"
        elif status == JOB_STATUS_SUBMITTED:
            event = "job.submitted"
        elif status.startswith("FAILED"):
            event = "job.failed"
        else:
            event = None

        if updates.get("dead_letter"):
            event = "job.dead_letter"

        if event:
            dispatch_webhook(event, {
                "job_id": id,
                "status": status,
                "details": {
                    k: v for k, v in updates.items()
                    if k not in ("status",)
                },
            })

        # Update parent batch counters if job reached a terminal state
        is_terminal = (
            status == JOB_STATUS_DONE
            or (status.startswith("FAILED") and updates.get("dead_letter"))
        )
        if is_terminal:
            _update_batch_for_job(annotation_jobs, id)
    except Exception as e:
        log.error(
            "Failed patch of annotation job %s (%s): %s", id, str(updates), str(e)
        )
        annotation_jobs.rollback()


def _update_batch_for_job(annotation_jobs, job_id):
    """Update the parent batch's counters after a job reaches a terminal state."""
    try:
        session = annotation_jobs.session
        job = annotation_jobs.get_with_id(job_id)
        if not job.batch_id:
            return

        batch = (
            session.query(AnnotationBatch)
            .filter(AnnotationBatch.batch_id == job.batch_id)
            .first()
        )
        if not batch:
            return

        if job.status == JOB_STATUS_DONE:
            batch.completed_jobs += 1
        elif job.status.startswith("FAILED") and job.dead_letter:
            batch.failed_jobs += 1

        # Update batch status based on progress
        finished_count = batch.completed_jobs + batch.failed_jobs
        if finished_count >= batch.total_jobs:
            if batch.failed_jobs > 0:
                batch.status = "PARTIALLY_FAILED"
            else:
                batch.status = "COMPLETED"
            batch.date_completed = datetime.datetime.now(pytz.utc)
        elif finished_count > 0 or batch.status == "PENDING":
            batch.status = "IN_PROGRESS"

        annotation_jobs.commit()

        # Dispatch webhook if batch is complete
        if batch.status in ("COMPLETED", "PARTIALLY_FAILED"):
            dispatch_webhook("batch.completed", {
                "batch_id": batch.batch_id,
                "status": batch.status,
                "total_jobs": batch.total_jobs,
                "completed_jobs": batch.completed_jobs,
                "failed_jobs": batch.failed_jobs,
            })
    except Exception as e:
        log.error("Failed to update batch for job %s: %s", job_id, str(e))


def polling(session):
    annotation_jobs = AnnotationJobsInterface(session)
    annotation_service = AnnotationServiceInterface(session)

    def loop(session):
        while True:
            try:
                session.connection()

                if not session.bind.table_names():
                    # Database is not populated
                    session.remove()
                    time.sleep(5)
                    continue

                # Process running
                running_jobs = annotation_jobs.get_with_status(JOB_STATUS_RUNNING)
                for id, update in process_running(annotation_service, running_jobs):
                    patch_annotation_job(annotation_jobs, id, update)
                    metrics.inc_counter("ella_annotation_jobs_total", {"status": update["status"]})
                    log.info("Processed running job {} with data {}".format(id, str(update)))

                # Process submitted
                submitted_jobs = annotation_jobs.get_with_status(JOB_STATUS_SUBMITTED)
                for id, update in process_submitted(annotation_service, submitted_jobs):
                    patch_annotation_job(annotation_jobs, id, update)
                    metrics.inc_counter("ella_annotation_jobs_total", {"status": update["status"]})
                    log.info("Processed submitted job {} with data {}".format(id, str(update)))

                # Process annotated
                annotated_jobs = annotation_jobs.get_with_status(JOB_STATUS_ANNOTATED)
                for id, update in process_annotated(
                    annotation_service, annotation_jobs, annotated_jobs
                ):
                    patch_annotation_job(annotation_jobs, id, update)
                    metrics.inc_counter("ella_annotation_jobs_total", {"status": update["status"]})
                    log.info("Processed annotated job {} with data {}".format(id, str(update)))

                # Remove session to avoid a hanging session
                session.remove()
                time.sleep(5)
            except OperationalError as e:
                # Database is not alive
                log.warning("Failed to poll annotation jobs: %s", str(e))
                session.remove()
                time.sleep(5)
                continue

    try:
        loop(session)
    except Exception as e:
        session.remove()
        traceback.print_exc()
        raise e


if __name__ == "__main__":
    from applogger import setup_logger

    setup_logger()

    from vardb.datamodel import DB

    db = DB()
    db.connect()

    log.info("Starting polling worker")
    log.info("Using integrated annotation service (no HTTP)")
    polling(db.session)
