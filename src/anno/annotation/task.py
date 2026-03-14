import errno
import glob
import logging
import os
import shutil
import subprocess
import time
import uuid
from collections import OrderedDict
from datetime import datetime
from functools import wraps

import psutil
from anno.config import config
from .command import Command
from anno.util import validate_target


logger = logging.getLogger("anno")

# Task status constants to prevent typo-related bugs
TASK_STATUS_QUEUED = "QUEUED"
TASK_STATUS_STARTED = "STARTED"
TASK_STATUS_CANCELLED = "CANCELLED"
TASK_STATUS_FINALIZED = "FINALIZED"

# Default timeout for wait_for_task (seconds)
DEFAULT_TASK_TIMEOUT = 3600  # 1 hour


class TaskNotFoundError(RuntimeError):
    pass


class TaskAlreadyFinishedError(RuntimeError):
    pass


class TaskTimeoutError(RuntimeError):
    pass


def check_task(provide_task_dir=False):
    def _check_task(func):
        @wraps(func)
        def inner(*args, **kwargs):
            id = args[0]
            task_dir = os.path.join(config["work_folder"], id)
            if provide_task_dir:
                kwargs["task_dir"] = task_dir

            if not os.path.isdir(task_dir):
                raise TaskNotFoundError("Task with id {} does not exist".format(id))
            return func(*args, **kwargs)

        return inner

    return _check_task


def _kill_recursive(pid):
    """Recursively kill processes, starting from descendants"""
    try:
        p = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return
    for c in p.children():
        _kill_recursive(c.pid)
    try:
        os.kill(pid, 9)
    except (OSError, psutil.NoSuchProcess):
        pass


def mkdir_p(path):
    try:
        os.makedirs(path)
    except OSError as exc:
        if exc.errno == errno.EEXIST and os.path.isdir(path):
            pass
        else:
            raise


def generate_id():
    """Generate a unique task ID using timestamp + random suffix to prevent collisions."""
    ts = str(int(time.time() * 1e6))
    suffix = uuid.uuid4().hex[:6]
    return "{}_{}".format(ts, suffix)


def _touch_file(filepath):
    """Create an empty file without shell=True."""
    with open(filepath, "a"):
        os.utime(filepath, None)


def _get_timestamp():
    """Get formatted timestamp without shell=True."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")


def _count_lines(filepath):
    """Count lines in a file without shell=True."""
    count = 0
    with open(filepath, "r") as f:
        for _ in f:
            count += 1
    return count


class Task(object):
    # In-memory registry of known task IDs to avoid filesystem glob scanning.
    # The filesystem remains the source of truth for task status.
    _task_registry = {}

    @staticmethod
    def write_target_files(work_dir, target_data):
        target_files = dict()
        for k, (filename, content) in target_data["files"].items():
            filename = os.path.join(work_dir, filename)
            with open(filename, "w") as f:
                f.write(content)
            target_files[k] = filename

        target_env = dict()
        for k, v in target_files.items():
            target_env[k.split(".")[0]] = v

        return target_env

    @staticmethod
    def create_task(
        vcf=None,
        hgvsc=None,
        regions=None,
        target=None,
        target_data=None,
        convert_only=False,
    ):
        task_id = generate_id()
        task_dir = os.path.join(config["work_folder"], str(task_id))
        if os.path.isdir(task_dir):
            raise RuntimeError("Task directory already exists: {}".format(task_dir))
        mkdir_p(task_dir)
        Task._task_registry[task_id] = True

        priority = False
        target_env = dict(target_data["variables"])
        target_env.update(Task.write_target_files(task_dir, target_data))

        validate_target(target)

        # Copy input files to avoid modifying them in place
        input_regions = None
        if regions is not None:
            input_regions = os.path.join(task_dir, "regions.bed")

            with open(input_regions, "w") as f:
                f.write(regions)

        if vcf:
            input_vcf = os.path.join(task_dir, "input.vcf")
            if os.path.isfile(vcf):
                os.symlink(vcf, input_vcf)
                line_count = _count_lines(vcf)
                priority = line_count < 1000
            else:
                with open(input_vcf, "w") as f:
                    f.write(vcf)
                priority = vcf.count("\n") < 1000

            Command.create_from_vcf(
                task_dir,
                input_vcf,
                input_regions=input_regions,
                convert_only=convert_only,
                target=target,
                target_env=target_env,
            )

        elif hgvsc:

            input_hgvsc = os.path.join(task_dir, "input.txt")
            with open(input_hgvsc, "w") as f:
                f.write(hgvsc)
            priority = hgvsc.count("\n") < 100

            Command.create_from_hgvsc(
                task_dir,
                input_hgvsc,
                input_regions=input_regions,
                convert_only=convert_only,
                target=target,
                target_env=target_env,
            )
        else:
            raise RuntimeError("Missing data for argument vcf or hgvsc")

        return task_id, priority

    @staticmethod
    @check_task(provide_task_dir=True)
    def run(id, task_dir=None):
        if not Task.is_finished(id):
            devnull = None
            try:
                if not config["verbose"]:
                    devnull = open(os.devnull, "a")
                p = subprocess.Popen(
                    ["bash", os.path.join(task_dir, "cmd.sh")],
                    stdout=devnull,
                )
            except OSError:
                logger.error("Failed to start task %s", id)
                _touch_file(os.path.join(task_dir, "FAILED"))
                return
            finally:
                if devnull:
                    devnull.close()

            with open(os.path.join(task_dir, "PID"), "w") as f:
                f.write(str(p.pid))

            p.wait()

            pid_file = os.path.join(task_dir, "PID")
            if os.path.isfile(pid_file):
                os.unlink(pid_file)

            # A negative value indicates that the process was killed by a signal.
            if p.returncode < 0:
                return

            active_file = os.path.join(task_dir, "ACTIVE")
            if os.path.isfile(active_file):
                os.unlink(active_file)

            if p.returncode == 0:
                _touch_file(os.path.join(task_dir, "SUCCESS"))
            else:
                _touch_file(os.path.join(task_dir, "FAILED"))

    @staticmethod
    def get_all_task_ids():
        # Use in-memory registry if populated, fall back to filesystem scan
        if Task._task_registry:
            # Validate that registered IDs still exist on disk
            valid_ids = []
            stale_ids = []
            for id in list(Task._task_registry):
                task_dir = os.path.join(config["work_folder"], id)
                if os.path.isdir(task_dir):
                    valid_ids.append(id)
                else:
                    stale_ids.append(id)
            for id in stale_ids:
                Task._task_registry.pop(id, None)
            return valid_ids

        # Fall back to filesystem scan and populate registry
        pattern = config["work_folder"] + "/[0-9]*"
        ids = []
        for folder in glob.iglob(pattern):
            if not os.path.isdir(folder):
                continue
            id = os.path.split(folder)[1]
            ids.append(id)
            Task._task_registry[id] = True
        return ids

    @staticmethod
    def get_active_task_ids():
        return [id for id in Task.get_all_task_ids() if not Task.is_finished(id)]

    @staticmethod
    def get_failed_task_ids():
        return [id for id in Task.get_all_task_ids() if Task.is_failed(id)]

    @staticmethod
    def get_successful_task_ids():
        return [id for id in Task.get_all_task_ids() if Task.is_successful(id)]

    @staticmethod
    @check_task(provide_task_dir=True)
    def queue(id, priority, wait=False, task_dir=None):
        _touch_file(os.path.join(task_dir, "ACTIVE"))
        ts = _get_timestamp()
        status_file = os.path.join(task_dir, "STATUS")
        with open(status_file, "w") as f:
            f.write("\t".join([ts, TASK_STATUS_QUEUED, ""]) + "\n")
        from anno import WORKERPOOL

        if not priority:
            logger.info("NO PRIORITY: NORMAL QUEUE (id={})".format(id))
            worker = WORKERPOOL["NORMAL"].apply_async(Task.run, (id,))
        else:
            if len(WORKERPOOL["NORMAL"]._cache) < WORKERPOOL["NORMAL"]._processes:
                logger.info("PRIORITY: NORMAL QUEUE (id={})".format(id))
                worker = WORKERPOOL["NORMAL"].apply_async(Task.run, (id,))
            else:
                logger.info("PRIORITY: PRIORITY QUEUE (id={})".format(id))
                worker = WORKERPOOL["PRIORITY"].apply_async(Task.run, (id,))

        if wait:
            worker.get()

    @staticmethod
    @check_task(provide_task_dir=True)
    def get_status(id, full=True, task_dir=None):
        status_file = os.path.join(task_dir, "STATUS")
        if not os.path.isfile(status_file):
            return {}
        else:
            if not full:
                # Read last line without shell=True
                last_line = ""
                with open(status_file, "r") as f:
                    for line in f:
                        last_line = line
                status = " ".join(last_line.strip().split("\t")[1:])
                return {id: status}
            else:
                d = OrderedDict()
                with open(status_file, "rt") as s:
                    for l in s:
                        vals = l.strip().split("\t")
                        k, v = vals[0], " ".join(vals[1:])
                        d[k] = v
                return {
                    id: {
                        "status": d,
                        "active": not Task.is_finished(id),
                        "error": Task.is_failed(id),
                    }
                }

    @staticmethod
    def get_status_all(full=False):
        status = dict()
        for id in Task.get_all_task_ids():
            status.update(Task.get_status(id, full=full))
        return status

    @staticmethod
    @check_task(provide_task_dir=True)
    def get_result(id, task_dir=None):
        return os.path.join(task_dir, "output.vcf")

    @staticmethod
    @check_task()
    def is_finished(id):
        return Task.is_failed(id) or Task.is_successful(id)

    @staticmethod
    @check_task(provide_task_dir=True)
    def is_failed(id, task_dir=None):
        failed_file = os.path.join(task_dir, "FAILED")
        return os.path.isfile(failed_file)

    @staticmethod
    @check_task(provide_task_dir=True)
    def is_successful(id, task_dir=None):
        success_file = os.path.join(task_dir, "SUCCESS")
        return os.path.isfile(success_file)

    @staticmethod
    @check_task(provide_task_dir=True)
    def get_log(id, failed_only=False, task_dir=None):
        status_file = os.path.join(task_dir, "STATUS")
        modes = ["FAILED"]
        if not failed_only:
            modes.append("DONE")
        log = ""
        with open(status_file, "r") as f:
            for l in f:
                parts = l.split("\t")[1:]
                if len(parts) < 2:
                    continue
                step, mode = [v.strip() for v in parts]

                if mode in modes:
                    log_file = os.path.join(task_dir, step, "output.log")
                    log += "## {}: {} ##\n".format(step, mode)
                    if os.path.isfile(log_file):
                        with open(log_file, "r") as lf:
                            log += lf.read() + "\n"
        return log

    @staticmethod
    @check_task()
    def wait_for_task(id, timeout=DEFAULT_TASK_TIMEOUT):
        """Wait for task to finish with a configurable timeout.

        Args:
            id: Task ID to wait for
            timeout: Maximum seconds to wait (default: 3600)

        Raises:
            TaskTimeoutError: If task doesn't finish within timeout
        """
        logger.info("Waiting for task to finish (task_id=%s, timeout=%ds)" % (id, timeout))
        start = time.time()
        n = 0
        while not Task.is_finished(id):
            elapsed = time.time() - start
            if elapsed > timeout:
                raise TaskTimeoutError(
                    "Task {} did not finish within {} seconds".format(id, timeout)
                )
            time.sleep(0.5)
            n += 1
            if n % 200 == 0:
                logger.warning(
                    "Task %s still running after %.0f seconds...", id, elapsed
                )

    @staticmethod
    @check_task(provide_task_dir=True)
    def cancel(id, task_dir=None):
        if Task.is_finished(id):
            logger.warning("Task %s is already finished, skipping cancel", id)
            return
        logger.info("Cancelling task {}".format(id))
        pid_file = os.path.join(task_dir, "PID")
        status_file = os.path.join(task_dir, "STATUS")

        if os.path.isfile(pid_file):
            with open(pid_file, "r") as f:
                pid = f.read().strip()
            _kill_recursive(int(pid))
            try:
                os.unlink(pid_file)
            except OSError:
                pass

        try:
            os.unlink(os.path.join(task_dir, "ACTIVE"))
        except OSError:
            pass

        _touch_file(os.path.join(task_dir, "FAILED"))
        if not Task.is_finished(id):
            logger.error("Task %s not finished correctly after cancel", id)

        ts = _get_timestamp()
        with open(status_file, "a") as f:
            f.write("\t".join([ts, TASK_STATUS_CANCELLED, ""]) + "\n")

    @staticmethod
    @check_task(provide_task_dir=True)
    def delete(id, task_dir=None):
        if not Task.is_finished(id):
            Task.cancel(id)

        # Resolve to real path to prevent symlink traversal
        real_path = os.path.realpath(task_dir)
        work_folder = os.path.realpath(config["work_folder"])
        if not real_path.startswith(work_folder + os.sep):
            raise RuntimeError("Refusing to delete path outside work folder: {}".format(real_path))
        shutil.rmtree(task_dir)
        Task._task_registry.pop(id, None)

    @staticmethod
    @check_task(provide_task_dir=True)
    def restart(id, priority=False, task_dir=None):
        logger.info("Restarting task {}".format(id))
        # Remove files generated by interrupted or finished task
        if not Task.is_finished(id):
            Task.cancel(id)

        for f in os.listdir(task_dir):
            full_path = os.path.join(task_dir, f)
            if os.path.isdir(full_path):
                shutil.rmtree(full_path)

        for f in ["STATUS", "SUCCESS", "FAILED", "output.vcf"]:
            filepath = os.path.join(task_dir, f)
            if os.path.isfile(filepath):
                os.unlink(filepath)

        Task.queue(id, priority)
