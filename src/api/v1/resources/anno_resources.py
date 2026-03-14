import logging
import os
import shutil
import subprocess

from flask import jsonify, make_response, request, send_file
from flask_restful import Resource as flask_resource

from anno.annotation.task import Task, TaskNotFoundError, TaskTimeoutError
from anno.config import config as anno_config
from anno.decorators import parse_request, rest_filter
from anno.util import extract_data, str2bool, validate_target
from anno.sample_utils import read_samples
from api.cache import cached

logger = logging.getLogger("anno")


def _error_response(message, status_code):
    """Create a JSON error response."""
    return make_response(jsonify({"error": message}), status_code)


class AnnoResource(flask_resource):
    pass


class AnnoAnnotateResource(AnnoResource):
    @parse_request(["input"], ["regions", "target", "targets"])
    def post(self, input, regions, target, targets, data=None):
        if target and targets:
            return _error_response("Cannot specify both 'target' and 'targets'", 400)
        if not target:
            target = targets

        wait = str2bool(request.args.get("wait", False))

        try:
            vcf, hgvsc = extract_data(input)
        except RuntimeError as e:
            return _error_response(str(e), 400)

        try:
            task_id, task_priority = Task.create_task(
                vcf=vcf, hgvsc=hgvsc, regions=regions, target=target, target_data=data
            )
            Task.queue(task_id, task_priority, wait=wait)
        except Exception as e:
            logger.error("Failed to create annotation task: %s", str(e))
            return _error_response(str(e), 500)

        if not wait:
            return make_response(jsonify({"task_id": task_id}), 202)
        else:
            return send_file(Task.get_result(task_id))


class AnnoStatusResource(AnnoResource):
    def get(self, id=None):
        if id is None:
            return self._get_all_status()
        else:
            try:
                return jsonify(Task.get_status(str(id))[str(id)])
            except TaskNotFoundError:
                return _error_response("Task {} not found".format(id), 404)

    @cached(ttl=2, key_prefix="anno_status_all")
    def _get_all_status(self):
        return jsonify(Task.get_status_all())


class AnnoConvertResource(AnnoResource):
    @parse_request(["input"], ["regions"])
    def post(self, input, regions, data=None):
        wait = str2bool(request.args.get("wait", False))

        try:
            vcf, hgvsc = extract_data(input)
        except RuntimeError as e:
            return _error_response(str(e), 400)

        try:
            task_id, task_priority = Task.create_task(
                vcf=vcf,
                hgvsc=hgvsc,
                regions=regions,
                target_data=data,
                convert_only=True
            )
            Task.queue(task_id, task_priority, wait=wait)
        except Exception as e:
            logger.error("Failed to create conversion task: %s", str(e))
            return _error_response(str(e), 500)

        if not wait:
            return make_response(jsonify({"task_id": task_id}), 202)
        else:
            return send_file(Task.get_result(task_id))


class AnnoProcessResource(AnnoResource):
    def get(self, id):
        id = str(id)
        try:
            Task.wait_for_task(id)
        except TaskNotFoundError:
            return _error_response("Task {} not found".format(id), 404)
        except TaskTimeoutError as e:
            return _error_response(str(e), 504)

        if Task.is_failed(id):
            error_log = Task.get_log(id, failed_only=True)
            return _error_response("Task failed: " + error_log, 500)
        result_file = Task.get_result(id)
        return send_file(result_file)


class AnnoCancelResource(AnnoResource):
    def get(self, id):
        try:
            Task.cancel(str(id))
        except TaskNotFoundError:
            return _error_response("Task {} not found".format(id), 404)
        return "", 204


class AnnoDeleteResource(AnnoResource):
    def get(self, id):
        try:
            Task.delete(str(id))
        except TaskNotFoundError:
            return _error_response("Task {} not found".format(id), 404)
        return "", 204


class AnnoDebugResource(AnnoResource):
    def get(self, id):
        id = str(id)
        try:
            log_content = Task.get_log(id)
        except TaskNotFoundError:
            return _error_response("Task {} not found".format(id), 404)
        response = make_response(log_content)
        response.headers["content-type"] = "text/plain"
        return response


def sizeof_fmt(num, suffix="B"):
    for unit in ["", "Ki", "Mi", "Gi", "Ti", "Pi", "Ei", "Zi"]:
        if abs(num) < 1024.0:
            return "%3.1f%s%s" % (num, unit, suffix)
        num /= 1024.0
    return "%.1f%s%s" % (num, "Yi", suffix)


def get_size(top, exclude=None):
    if exclude is None:
        exclude = []
    size = 0
    if not os.path.isdir(top):
        return 0
    for dirname, subdir, files in os.walk(top):
        if dirname in exclude:
            continue
        for f in files:
            filepath = os.path.join(dirname, f)
            if not os.path.islink(filepath):
                try:
                    size += os.path.getsize(filepath)
                except OSError:
                    pass
    return size


def check_output(cmd, on_error="N/A"):
    try:
        return subprocess.check_output(cmd, shell=True).decode("utf-8")
    except subprocess.CalledProcessError:
        return on_error


class AnnoDiagnoseResource(AnnoResource):
    def get(self):
        all_task_ids = list(Task.get_status_all().keys())
        total = len(all_task_ids)
        finalized = 0
        failed = 0
        active = 0

        for id in all_task_ids:
            if Task.is_finished(id):
                finalized += 1
                if Task.is_failed(id):
                    failed += 1
            else:
                active += 1

        res = "TASKS\n"
        res += "\tTotal: " + str(total) + "\n"
        res += "\tFinalized: " + str(finalized) + "\n"
        res += "\tFailed: " + str(failed) + "\n"
        res += "\tActive: " + str(active) + "\n"

        uta = "UTA " + os.environ.get("UTA_DB_URL", "N/A")
        seqrepo = "SEQREPO " + os.environ.get("HGVS_SEQREPO_DIR", "N/A")

        bedtools = check_output("bedtools --version")
        bedtools += " ({})".format(check_output("which bedtools"))

        vt = check_output("vt --version 2>&1 | grep vt")
        vt += " ({})".format(check_output("which vt"))

        tabix = check_output("tabix -v 2>&1 | grep Version || :")
        tabix += " ({})".format(check_output("which tabix"))

        bgzip = " ({})".format(check_output("which bgzip"))

        vcfanno = check_output("vcfanno 2>&1 | grep version")
        vcfanno += " ({})".format(check_output("which vcfanno"))

        vcftools = check_output("vcftools --version")
        vcftools += " ({})".format(check_output("which vcftools"))

        vcfvalidator = "vcf-validator: See vcftools"
        vcfvalidator += " ({})".format(check_output("which vcf-validator"))

        python = check_output("python3 --version 2>&1")
        python += " ({})".format(check_output("which python3"))

        perl = check_output(r"perl --version | perl --version | grep -oP 'This is \K.*'")
        perl += " ({})".format(check_output("which perl"))

        vep = check_output("vep | grep 'version'")
        vep += " ({})".format(check_output("which vep"))

        res += "\nTOOLS\n"
        res += "\t%s\n" % uta
        res += "\t%s\n" % seqrepo
        res += "\n"

        res += "\t{}\n".format(bedtools.replace("\n", ""))
        res += "\t{}\n".format(vt.replace("\n", ""))
        res += "\t{}\n".format(vcfanno.replace("\n", ""))
        res += "\tVEP {}\n".format(vep.replace("\n", ""))
        res += "\t{}\n".format(vcftools.replace("\n", ""))
        res += "\t{}\n".format(vcfvalidator.replace("\n", ""))

        res += "\tTabix {}\n".format(tabix.replace("\n", ""))
        res += "\tbgzip {}\n".format(bgzip.replace("\n", ""))

        res += "\t{}\n".format(python.replace("\n", ""))
        res += "\t{}\n".format(perl.replace("\n", ""))
        res += "\n"

        res += "\tPATH {}\n".format(os.environ.get("PATH", "N/A"))
        res += "\tPERL5LIB {}\n".format(os.environ.get("PERL5LIB", "N/A"))

        res += "\nENVIRONMENT\n"
        env_keys = list(os.environ.keys())
        N = max(len(k) for k in env_keys) if env_keys else 0
        for k in sorted(os.environ):
            res += "\t{:<{width}}\t{}\n".format(k, os.environ[k], width=N + 5)

        res += "\nDisk space used: " + sizeof_fmt(get_size(anno_config["work_folder"])) + "\n"

        response = make_response(res)
        response.headers["content-type"] = "text/plain"
        return response


class AnnoConfigResource(AnnoResource):
    @cached(ttl=60, key_prefix="anno_config")
    def get(self):
        return jsonify(anno_config)


class AnnoListSamplesResource(AnnoResource):
    @cached(ttl=30, key_prefix="anno_list_samples")
    @rest_filter
    def get(self, rest_filter):
        try:
            samples = read_samples()
        except (FileNotFoundError, KeyError) as e:
            return _error_response("Failed to read samples: {}".format(str(e)), 500)

        if not rest_filter:
            rest_filter = {}
        keys = rest_filter.get("keys")
        name_filter = rest_filter.get("name")
        limit = int(request.args.get("limit", 0))

        if name_filter:
            samples = {
                k: v for k, v in samples.items() if name_filter.lower() in k.lower()
            }

        if keys:
            for k in samples:
                samples[k] = {
                    key: val for key, val in samples[k].items() if key in keys
                }

        if limit:
            sorted_samples = {}
            for k in sorted(samples.keys())[:limit]:
                sorted_samples[k] = samples[k]
            samples = sorted_samples

        return jsonify(samples)


class AnnoAnnotateSampleResource(AnnoResource):
    @parse_request(["sample_id"], ["regions", "target", "targets"])
    def post(self, sample_id, regions, target, targets, data=None):
        if target and targets:
            return _error_response("Cannot specify both 'target' and 'targets'", 400)
        if not target:
            target = targets

        try:
            validate_target(target)
        except (ValueError, FileNotFoundError) as e:
            return _error_response(str(e), 400)

        try:
            samples = read_samples()
        except (FileNotFoundError, KeyError) as e:
            return _error_response("Failed to read samples: {}".format(str(e)), 500)

        if sample_id not in samples:
            return _error_response("Sample '{}' not found".format(sample_id), 404)
        sample = samples[sample_id]

        samples_dir = os.environ.get("SAMPLES")
        if not samples_dir:
            return _error_response("SAMPLES environment variable is not set", 500)

        for k, v in sample.items():
            path = os.path.join(samples_dir, v)
            if os.path.isfile(path):
                data["variables"][k.upper()] = path
            else:
                data["variables"][k.upper()] = v

        data["variables"]["SAMPLE_ID"] = sample_id

        wait = str2bool(request.args.get("wait", False))

        if "vcf" not in sample:
            return _error_response("Sample '{}' has no 'vcf' field".format(sample_id), 400)
        vcf_file = os.path.join(samples_dir, sample["vcf"])

        try:
            task_id, task_priority = Task.create_task(
                vcf=vcf_file, hgvsc=None, regions=regions, target=target, target_data=data
            )
            Task.queue(task_id, task_priority, wait=wait)
        except Exception as e:
            logger.error("Failed to create sample annotation task: %s", str(e))
            return _error_response(str(e), 500)

        if not wait:
            return make_response(jsonify({"task_id": task_id}), 202)
        else:
            return send_file(Task.get_result(task_id))


def _remove_files():
    work_folder = anno_config["work_folder"]
    if not os.path.isdir(work_folder):
        return
    real_work_folder = os.path.realpath(work_folder)
    for d in os.listdir(work_folder):
        full_path = os.path.join(work_folder, d)
        real_path = os.path.realpath(full_path)
        # Safety: only delete items whose real path is inside work_folder
        if not real_path.startswith(real_work_folder + os.sep) and real_path != real_work_folder:
            logger.warning("Skipping deletion of %s (resolves outside work folder)", full_path)
            continue
        if os.path.isdir(full_path):
            shutil.rmtree(full_path)
        elif os.path.isfile(full_path):
            os.unlink(full_path)


class AnnoResetResource(AnnoResource):
    def get(self):
        for id in Task.get_active_task_ids():
            try:
                Task.cancel(id)
            except Exception:
                logger.warning("Failed to cancel task %s during reset", id, exc_info=True)

        _remove_files()

        return "", 204
