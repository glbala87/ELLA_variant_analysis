import datetime
import hashlib
import secrets

import pytz
from flask import request

from api import ApiError, db
from api.util.util import authenticate, logger, request_json
from api.v1.resource import LogRequestResource
from vardb.datamodel.apikey import ApiKey


class ApiKeyListResource(LogRequestResource):
    @authenticate()
    @logger(hide_payload=True)
    def get(self, session, user_id, user, **kwargs):
        """
        Lists API keys for a user (key values are masked).

        ---
        summary: List API keys
        tags:
            - Security
        """
        if user.id != user_id:
            return {"error": "Not authorized to view API keys for this user"}, 403

        api_keys = (
            session.query(ApiKey)
            .filter(ApiKey.user_id == user_id, ApiKey.active.is_(True))
            .all()
        )

        result = []
        for key in api_keys:
            result.append({
                "id": key.id,
                "name": key.name,
                "active": key.active,
                "rate_limit_override": key.rate_limit_override,
                "date_created": key.date_created.isoformat() if key.date_created else None,
                "date_last_used": key.date_last_used.isoformat() if key.date_last_used else None,
                "date_expires": key.date_expires.isoformat() if key.date_expires else None,
            })

        return result

    @authenticate()
    @request_json(required_fields=["name"], allowed_fields=["rate_limit_override", "expires_days"])
    @logger(hide_payload=True)
    def post(self, session, user_id, user, data, **kwargs):
        """
        Creates a new API key. The raw key is returned ONCE in the response.

        ---
        summary: Create API key
        tags:
            - Security
        """
        if user.id != user_id:
            return {"error": "Not authorized to create API keys for this user"}, 403

        # Generate a secure random key
        raw_key = secrets.token_urlsafe(32)
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

        date_expires = None
        if data.get("expires_days"):
            date_expires = datetime.datetime.now(pytz.utc) + datetime.timedelta(
                days=int(data["expires_days"])
            )

        api_key = ApiKey(
            user_id=user_id,
            key_hash=key_hash,
            name=data["name"],
            active=True,
            rate_limit_override=data.get("rate_limit_override"),
            date_expires=date_expires,
        )
        session.add(api_key)
        session.commit()

        return {
            "id": api_key.id,
            "name": api_key.name,
            "key": raw_key,  # Only returned once at creation time
            "active": api_key.active,
            "rate_limit_override": api_key.rate_limit_override,
            "date_created": api_key.date_created.isoformat() if api_key.date_created else None,
            "date_expires": api_key.date_expires.isoformat() if api_key.date_expires else None,
        }, 201


class ApiKeyDetailResource(LogRequestResource):
    @authenticate()
    @logger(hide_payload=True)
    def delete(self, session, user_id, key_id, user, **kwargs):
        """
        Revokes (deactivates) an API key.

        ---
        summary: Revoke API key
        tags:
            - Security
        """
        if user.id != user_id:
            return {"error": "Not authorized to revoke API keys for this user"}, 403

        api_key = (
            session.query(ApiKey)
            .filter(ApiKey.id == key_id, ApiKey.user_id == user_id)
            .one_or_none()
        )

        if api_key is None:
            return {"error": "API key not found"}, 404

        api_key.active = False
        session.commit()

        return {"message": "API key revoked"}, 200
