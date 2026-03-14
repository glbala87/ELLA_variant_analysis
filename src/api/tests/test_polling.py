"""Testing is done using the integrated annotation service (no HTTP)."""
import re

import pytest

from api.polling import (
    AnnotationJobsInterface,
    AnnotationServiceInterface,
    process_annotated,
    process_running,
    process_submitted,
)

ANNOTATION_JOBS_PATH = "/api/v1/import/service/jobs/"


def test_annotationserver_running(client):
    response = client.get("/api/v1/import/service/running/")
    assert response.status_code == 200
    assert response.get_json()["running"]


def test_polling(session, client, test_database):
    # Submit to database
    data = dict(
        mode="Analysis",
        user_id=1,
        data="Dummy vcf data for testing",
        genepanel_name="HBOC",
        genepanel_version="v1.0.0",
        properties=dict(analysis_name="abc", create_or_append="Create", sample_type="HTS"),
    )

    response = client.post(ANNOTATION_JOBS_PATH, data=data)
    assert response.status_code == 200

    annotationjob_interface = AnnotationJobsInterface(session)
    annotationservice_interface = AnnotationServiceInterface(session)

    # Process submitted
    submitted = annotationjob_interface.get_with_status("SUBMITTED")
    updates_submitted = list(process_submitted(annotationservice_interface, submitted))

    running = annotationjob_interface.get_with_status("RUNNING")
    updates_running = list(process_running(annotationservice_interface, running))

    annotated = annotationjob_interface.get_with_status(
        ["ANNOTATED", "FAILED (PROCESSING)", "FAILED (DEPOSIT)"]
    )
    updates_annotated = list(
        process_annotated(annotationservice_interface, annotationjob_interface, annotated)
    )

    assert len(updates_submitted) == 1
    assert len(updates_running) == 0
    assert len(updates_annotated) == 0

    id, update = updates_submitted[0]
    assert update["status"] == "RUNNING"
    assert update["task_id"]  # Task ID is now generated, not a fixed value

    # Update database
    annotationjob_interface.patch(
        id, status=update["status"], message=update["message"], task_id=update["task_id"]
    )

    # Process running
    # With integrated anno, task status is checked directly via Task.get_status()
    running = annotationjob_interface.get_with_status("RUNNING")
    updates_running = list(process_running(annotationservice_interface, running))

    assert len(updates_running) == 1

    id, update = updates_running[0]
    # Task may still be running or annotated depending on timing
    assert update["status"] in ["RUNNING", "ANNOTATED"]

    # Update database with whatever status we got
    annotationjob_interface.patch(
        id, status=update["status"], message=update["message"], task_id=update["task_id"]
    )
