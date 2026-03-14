import datetime
import logging

import pytz
from flask import jsonify, make_response, request
from api.util.util import authenticate, logger, paginate
from api.v1.resource import LogRequestResource
from sqlalchemy import or_
from sqlalchemy.orm.session import Session
from vardb.datamodel import user
from vardb.datamodel.saved_filter import SavedFilter


log = logging.getLogger(__name__)


def _filter_to_dict(f):
    """Serialize a SavedFilter to a dictionary."""
    return {
        "id": f.id,
        "name": f.name,
        "description": f.description,
        "user_id": f.user_id,
        "user": {
            "id": f.user.id,
            "username": f.user.username,
            "first_name": f.user.first_name,
            "last_name": f.user.last_name,
        } if f.user else None,
        "shared": f.shared,
        "filter_config": f.filter_config,
        "category": f.category,
        "date_created": f.date_created.isoformat() if f.date_created else None,
        "date_updated": f.date_updated.isoformat() if f.date_updated else None,
    }


class SavedFilterListResource(LogRequestResource):
    @authenticate()
    @paginate
    @logger(exclude=True)
    def get(self, session: Session, page: int, per_page: int, user: user.User, **kwargs):
        """
        Lists the current user's filters plus any shared filters.

        ---
        summary: List saved filters
        tags:
            - Saved Filters
        """
        query = (
            session.query(SavedFilter)
            .filter(
                or_(
                    SavedFilter.user_id == user.id,
                    SavedFilter.shared.is_(True),
                )
            )
            .order_by(SavedFilter.date_created.desc())
        )

        category = request.args.get("category")
        if category:
            query = query.filter(SavedFilter.category == category)

        count = query.count()
        filters = query.limit(per_page).offset((page - 1) * per_page).all()
        result = [_filter_to_dict(f) for f in filters]
        return result, count

    @authenticate()
    def post(self, session: Session, user: user.User, **kwargs):
        """
        Creates a new saved filter.

        ---
        summary: Create saved filter
        tags:
            - Saved Filters
        """
        data = request.get_json(force=True, silent=True) or {}
        name = data.get("name")
        filter_config = data.get("filter_config")
        if not name:
            return make_response(jsonify({"error": "Missing 'name'"}), 400)
        if not filter_config:
            return make_response(jsonify({"error": "Missing 'filter_config'"}), 400)

        saved_filter = SavedFilter(
            name=name,
            description=data.get("description"),
            user_id=user.id,
            shared=data.get("shared", False),
            filter_config=filter_config,
            category=data.get("category"),
        )
        session.add(saved_filter)
        session.commit()
        return jsonify(_filter_to_dict(saved_filter))


class SavedFilterResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, filter_id: int, user: user.User, **kwargs):
        """
        Returns a single saved filter.

        ---
        summary: Get saved filter
        tags:
            - Saved Filters
        """
        saved_filter = (
            session.query(SavedFilter)
            .filter(SavedFilter.id == filter_id)
            .first()
        )
        if not saved_filter:
            return make_response(jsonify({"error": "Filter not found"}), 404)
        # Only owner or shared filters are visible
        if saved_filter.user_id != user.id and not saved_filter.shared:
            return make_response(jsonify({"error": "Filter not found"}), 404)
        return jsonify(_filter_to_dict(saved_filter))

    @authenticate()
    def patch(self, session: Session, filter_id: int, user: user.User, **kwargs):
        """
        Updates a saved filter. Only the author may update.

        ---
        summary: Update saved filter
        tags:
            - Saved Filters
        """
        saved_filter = (
            session.query(SavedFilter)
            .filter(SavedFilter.id == filter_id)
            .first()
        )
        if not saved_filter:
            return make_response(jsonify({"error": "Filter not found"}), 404)
        if saved_filter.user_id != user.id:
            return make_response(jsonify({"error": "Only the author may edit this filter"}), 403)

        data = request.get_json(force=True, silent=True) or {}

        if "name" in data:
            saved_filter.name = data["name"]
        if "description" in data:
            saved_filter.description = data["description"]
        if "shared" in data:
            saved_filter.shared = data["shared"]
        if "filter_config" in data:
            saved_filter.filter_config = data["filter_config"]
        if "category" in data:
            saved_filter.category = data["category"]

        saved_filter.date_updated = datetime.datetime.now(pytz.utc)
        session.commit()
        return jsonify(_filter_to_dict(saved_filter))

    @authenticate()
    def delete(self, session: Session, filter_id: int, user: user.User, **kwargs):
        """
        Deletes a saved filter. Only the author may delete.

        ---
        summary: Delete saved filter
        tags:
            - Saved Filters
        """
        saved_filter = (
            session.query(SavedFilter)
            .filter(SavedFilter.id == filter_id)
            .first()
        )
        if not saved_filter:
            return make_response(jsonify({"error": "Filter not found"}), 404)
        if saved_filter.user_id != user.id:
            return make_response(jsonify({"error": "Only the author may delete this filter"}), 403)

        session.delete(saved_filter)
        session.commit()
        return "", 204
