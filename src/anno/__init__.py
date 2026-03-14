import atexit
import os
import logging
from multiprocessing.pool import ThreadPool
from anno.annotation.task import Task

logger = logging.getLogger("anno")

WORKERPOOL = {
    "NORMAL": ThreadPool(processes=int(os.environ.get('WORKERS', 4))),
    "PRIORITY": ThreadPool(processes=1),
}
logger.info(
    "Initiated WORKERPOOL['NORMAL'] with %d threads."
    % (WORKERPOOL["NORMAL"]._processes)
)
logger.info(
    "Initiated WORKERPOOL['PRIORITY'] with %d threads."
    % (WORKERPOOL["PRIORITY"]._processes)
)


def _shutdown_workerpools():
    """Gracefully shut down worker pools on application exit."""
    logger.info("Shutting down annotation worker pools...")
    for name, pool in WORKERPOOL.items():
        try:
            pool.terminate()
            pool.join()
            logger.info("Worker pool '%s' shut down.", name)
        except Exception:
            logger.warning("Failed to shut down worker pool '%s'", name, exc_info=True)


atexit.register(_shutdown_workerpools)


def restart_active_tasks():
    all_tasks = Task.get_status_all(full=True)
    active_tasks = [k for k, v in all_tasks.items() if v["active"]]
    for id in sorted(active_tasks):
        try:
            Task.restart(id)
        except Exception:
            logger.warning("Failed to restart task %s", id, exc_info=True)
