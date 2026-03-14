import logging
import threading

log = logging.getLogger(__name__)

# Sync status constants
SYNC_STATUS_IDLE = "IDLE"
SYNC_STATUS_RUNNING = "RUNNING"
SYNC_STATUS_FAILED = "FAILED"

# Default sync interval: 24 hours in seconds
DEFAULT_SYNC_INTERVAL = 24 * 60 * 60


class SyncScheduler:
    """
    Background sync scheduler using threading.Timer for periodic execution.
    Configurable interval with thread-safe start/stop.
    """

    def __init__(self, interval=DEFAULT_SYNC_INTERVAL):
        self.interval = interval
        self._status = SYNC_STATUS_IDLE
        self._timer = None
        self._lock = threading.Lock()
        self._session_factory = None
        self._syncers = {}

    @property
    def status(self):
        with self._lock:
            return self._status

    def configure(self, session_factory, syncers=None):
        """
        Configure the scheduler with a session factory and optional syncers.

        :param session_factory: Callable that returns a new SQLAlchemy session.
        :param syncers: Dict mapping source name to syncer class, e.g. {"clinvar": ClinVarSyncer}
        """
        self._session_factory = session_factory
        if syncers:
            self._syncers = syncers

    def start(self):
        """Start the periodic sync scheduler."""
        with self._lock:
            if self._timer is not None:
                return
            self._schedule_next()
            log.info("Sync scheduler started with interval %d seconds", self.interval)

    def stop(self):
        """Stop the periodic sync scheduler."""
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            self._status = SYNC_STATUS_IDLE
            log.info("Sync scheduler stopped")

    def _schedule_next(self):
        """Schedule the next sync run."""
        self._timer = threading.Timer(self.interval, self._run)
        self._timer.daemon = True
        self._timer.start()

    def _run(self):
        """Execute all configured syncers."""
        with self._lock:
            self._status = SYNC_STATUS_RUNNING

        try:
            if self._session_factory is None:
                log.warning("Sync scheduler has no session factory configured")
                return

            session = self._session_factory()
            try:
                for source_name, syncer_class in self._syncers.items():
                    log.info("Running sync for source: %s", source_name)
                    syncer = syncer_class(session)
                    syncer.sync()
            finally:
                session.close()

            with self._lock:
                self._status = SYNC_STATUS_IDLE

        except Exception as e:
            log.error("Sync scheduler run failed: %s", str(e))
            with self._lock:
                self._status = SYNC_STATUS_FAILED

        finally:
            with self._lock:
                self._schedule_next()

    def trigger_sync(self, source):
        """
        Manually trigger a sync for a given source.

        :param source: The source name (e.g. "clinvar")
        """
        if self._session_factory is None:
            raise RuntimeError("Sync scheduler has no session factory configured")

        if source not in self._syncers:
            raise ValueError("Unknown sync source: {}".format(source))

        with self._lock:
            if self._status == SYNC_STATUS_RUNNING:
                raise RuntimeError("A sync is already running")
            self._status = SYNC_STATUS_RUNNING

        def _do_sync():
            try:
                session = self._session_factory()
                try:
                    syncer = self._syncers[source](session)
                    syncer.sync()
                finally:
                    session.close()

                with self._lock:
                    self._status = SYNC_STATUS_IDLE
            except Exception as e:
                log.error("Manual sync for '%s' failed: %s", source, str(e))
                with self._lock:
                    self._status = SYNC_STATUS_FAILED

        thread = threading.Thread(target=_do_sync, daemon=True)
        thread.start()


# Global scheduler instance
sync_scheduler = SyncScheduler()
