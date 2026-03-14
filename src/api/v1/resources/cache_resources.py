import logging

from flask import jsonify
from flask_restful import Resource as flask_resource

from api.cache import cache

logger = logging.getLogger(__name__)


class CacheResource(flask_resource):
    pass


class CacheStatsResource(CacheResource):
    def get(self):
        return jsonify(cache.stats())


class CacheClearResource(CacheResource):
    def post(self):
        cache.clear()
        logger.info("Cache cleared via API")
        return jsonify({"message": "Cache cleared"})
