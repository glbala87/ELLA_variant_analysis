import logging

from flask import jsonify, make_response

from api.sync.scheduler import sync_scheduler
from api.util.util import authenticate, logger, provide_session
from api.v1.resource import LogRequestResource
from sqlalchemy.orm.session import Session
from vardb.datamodel.sync_log import SyncLog

log = logging.getLogger(__name__)


class SyncStatusResource(LogRequestResource):
    @authenticate()
    def get(self, session: Session, **kwargs):
        """
        Returns sync status for all configured sources.

        ---
        summary: Get sync status
        tags:
            - Sync
        """
        sources = list(sync_scheduler._syncers.keys()) if sync_scheduler._syncers else []
        result = {}

        for source in sources:
            last_log = (
                session.query(SyncLog)
                .filter(SyncLog.source == source)
                .order_by(SyncLog.started_at.desc())
                .first()
            )
            result[source] = {
                "last_sync": last_log.started_at.isoformat() if last_log else None,
                "last_status": last_log.status if last_log else None,
                "variants_updated": last_log.variants_updated if last_log else 0,
                "variants_added": last_log.variants_added if last_log else 0,
                "error_message": last_log.error_message if last_log else None,
                "scheduler_status": sync_scheduler.status,
                "sync_interval_seconds": sync_scheduler.interval,
            }

        return result


class SyncTriggerResource(LogRequestResource):
    @authenticate()
    def post(self, session: Session, source: str, **kwargs):
        """
        Triggers a manual sync for a given source.

        ---
        summary: Trigger manual sync
        tags:
            - Sync
        """
        try:
            sync_scheduler.trigger_sync(source)
        except ValueError as e:
            return make_response(jsonify({"error": str(e)}), 404)
        except RuntimeError as e:
            return make_response(jsonify({"error": str(e)}), 409)

        return {"message": "Sync triggered for source: {}".format(source)}, 202
