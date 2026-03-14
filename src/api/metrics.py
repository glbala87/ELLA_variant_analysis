"""
Prometheus-compatible metrics registry.

Provides thread-safe counters, gauges, and histograms without external dependencies.
Outputs metrics in Prometheus text exposition format.
"""

import threading
import math


HISTOGRAM_DEFAULT_BUCKETS = [0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120, float("inf")]


def _labels_key(labels):
    """Convert a labels dict to a hashable, sorted tuple key."""
    if not labels:
        return ()
    return tuple(sorted(labels.items()))


def _format_labels(labels_key):
    """Format a labels key tuple into Prometheus label string."""
    if not labels_key:
        return ""
    parts = []
    for k, v in labels_key:
        # Escape backslash, newline, and double-quote in label values
        escaped = str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        parts.append('{}="{}"'.format(k, escaped))
    return "{" + ",".join(parts) + "}"


class MetricsRegistry:
    """Thread-safe metrics registry with Prometheus text format output."""

    def __init__(self):
        self._lock = threading.Lock()
        self._counters = {}  # name -> {labels_key: value}
        self._gauges = {}  # name -> {labels_key: value}
        self._histograms = {}  # name -> {labels_key: {"buckets": {...}, "sum": float, "count": int}}
        self._metric_help = {}
        self._metric_types = {}

    def register_counter(self, name, help_text=""):
        with self._lock:
            if name not in self._counters:
                self._counters[name] = {}
            self._metric_help[name] = help_text
            self._metric_types[name] = "counter"

    def register_gauge(self, name, help_text=""):
        with self._lock:
            if name not in self._gauges:
                self._gauges[name] = {}
            self._metric_help[name] = help_text
            self._metric_types[name] = "gauge"

    def register_histogram(self, name, help_text="", buckets=None):
        with self._lock:
            if name not in self._histograms:
                self._histograms[name] = {}
            self._metric_help[name] = help_text
            self._metric_types[name] = "histogram"
            # Store buckets config per metric name
            if not hasattr(self, "_histogram_buckets"):
                self._histogram_buckets = {}
            self._histogram_buckets[name] = buckets or HISTOGRAM_DEFAULT_BUCKETS

    def inc_counter(self, name, labels=None, value=1):
        key = _labels_key(labels)
        with self._lock:
            if name not in self._counters:
                self._counters[name] = {}
            self._counters[name][key] = self._counters[name].get(key, 0) + value

    def set_gauge(self, name, value, labels=None):
        key = _labels_key(labels)
        with self._lock:
            if name not in self._gauges:
                self._gauges[name] = {}
            self._gauges[name][key] = value

    def observe_histogram(self, name, value, labels=None):
        key = _labels_key(labels)
        with self._lock:
            if name not in self._histograms:
                self._histograms[name] = {}
            if not hasattr(self, "_histogram_buckets"):
                self._histogram_buckets = {}
            buckets = self._histogram_buckets.get(name, HISTOGRAM_DEFAULT_BUCKETS)

            if key not in self._histograms[name]:
                self._histograms[name][key] = {
                    "buckets": {b: 0 for b in buckets},
                    "sum": 0.0,
                    "count": 0,
                }

            entry = self._histograms[name][key]
            entry["sum"] += value
            entry["count"] += 1
            for b in buckets:
                if value <= b:
                    entry["buckets"][b] += 1

    def format_prometheus(self):
        """Return all metrics in Prometheus text exposition format."""
        lines = []
        with self._lock:
            # Counters
            for name in sorted(self._counters.keys()):
                help_text = self._metric_help.get(name, "")
                if help_text:
                    lines.append("# HELP {} {}".format(name, help_text))
                lines.append("# TYPE {} counter".format(name))
                for labels_key in sorted(self._counters[name].keys()):
                    val = self._counters[name][labels_key]
                    lines.append("{}{}  {}".format(name, _format_labels(labels_key), val))

            # Gauges
            for name in sorted(self._gauges.keys()):
                help_text = self._metric_help.get(name, "")
                if help_text:
                    lines.append("# HELP {} {}".format(name, help_text))
                lines.append("# TYPE {} gauge".format(name))
                for labels_key in sorted(self._gauges[name].keys()):
                    val = self._gauges[name][labels_key]
                    lines.append("{}{} {}".format(name, _format_labels(labels_key), val))

            # Histograms
            for name in sorted(self._histograms.keys()):
                help_text = self._metric_help.get(name, "")
                if help_text:
                    lines.append("# HELP {} {}".format(name, help_text))
                lines.append("# TYPE {} histogram".format(name))
                for labels_key in sorted(self._histograms[name].keys()):
                    entry = self._histograms[name][labels_key]
                    cumulative = 0
                    for b in sorted(entry["buckets"].keys(), key=lambda x: (x != float("inf"), x)):
                        cumulative += entry["buckets"][b]
                        if math.isinf(b):
                            le_val = "+Inf"
                        else:
                            le_val = str(b)
                        # Add le label to existing labels
                        all_labels = dict(labels_key)
                        all_labels["le"] = le_val
                        lk = _labels_key(all_labels)
                        lines.append("{}_bucket{} {}".format(name, _format_labels(lk), cumulative))
                    # Sum and count
                    lines.append("{}_sum{} {}".format(name, _format_labels(labels_key), entry["sum"]))
                    lines.append("{}_count{} {}".format(name, _format_labels(labels_key), entry["count"]))

        lines.append("")
        return "\n".join(lines)


# Global singleton
metrics = MetricsRegistry()

# Register predefined metrics
metrics.register_counter("ella_annotation_jobs_total", "Total number of annotation jobs by status")
metrics.register_gauge("ella_annotation_tasks_active", "Number of currently active annotation tasks")
metrics.register_counter("ella_annotation_tasks_failed_total", "Total number of failed annotation tasks")
metrics.register_counter("ella_api_requests_total", "Total API requests by method, endpoint, and status code")
metrics.register_histogram(
    "ella_api_request_duration_seconds",
    "API request duration in seconds",
    buckets=HISTOGRAM_DEFAULT_BUCKETS,
)
metrics.register_gauge("ella_worker_pool_active", "Number of active workers in each pool")
