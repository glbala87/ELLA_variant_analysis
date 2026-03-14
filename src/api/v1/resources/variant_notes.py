import datetime
import logging

import pytz
from flask import jsonify, make_response, request
from api.util.util import authenticate, logger, paginate
from api.v1.resource import LogRequestResource
from sqlalchemy.orm.session import Session
from vardb.datamodel import user
from vardb.datamodel.variant_note import VariantNote


log = logging.getLogger(__name__)


def _note_to_dict(note):
    """Serialize a VariantNote to a dictionary."""
    return {
        "id": note.id,
        "allele_id": note.allele_id,
        "user_id": note.user_id,
        "user": {
            "id": note.user.id,
            "username": note.user.username,
            "first_name": note.user.first_name,
            "last_name": note.user.last_name,
        } if note.user else None,
        "content": note.content,
        "date_created": note.date_created.isoformat() if note.date_created else None,
        "date_updated": note.date_updated.isoformat() if note.date_updated else None,
        "parent_id": note.parent_id,
    }


class VariantNoteListResource(LogRequestResource):
    @authenticate()
    @paginate
    @logger(exclude=True)
    def get(self, session: Session, allele_id: int, page: int, per_page: int, user: user.User, **kwargs):
        """
        Lists notes for a given allele, with pagination.

        ---
        summary: List variant notes
        tags:
            - Variant Notes
        """
        query = (
            session.query(VariantNote)
            .filter(VariantNote.allele_id == allele_id)
            .order_by(VariantNote.date_created.desc())
        )
        count = query.count()
        notes = query.limit(per_page).offset((page - 1) * per_page).all()
        result = [_note_to_dict(n) for n in notes]
        return result, count

    @authenticate()
    def post(self, session: Session, allele_id: int, user: user.User, **kwargs):
        """
        Creates a new note for a given allele.

        ---
        summary: Create variant note
        tags:
            - Variant Notes
        """
        data = request.get_json(force=True, silent=True) or {}
        content = data.get("content")
        if not content:
            return make_response(jsonify({"error": "Missing 'content'"}), 400)

        parent_id = data.get("parent_id")

        note = VariantNote(
            allele_id=allele_id,
            user_id=user.id,
            content=content,
            parent_id=parent_id,
        )
        session.add(note)
        session.commit()
        return jsonify(_note_to_dict(note))


class VariantNoteResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, allele_id: int, note_id: int, user: user.User, **kwargs):
        """
        Returns a single variant note.

        ---
        summary: Get variant note
        tags:
            - Variant Notes
        """
        note = (
            session.query(VariantNote)
            .filter(VariantNote.id == note_id, VariantNote.allele_id == allele_id)
            .first()
        )
        if not note:
            return make_response(jsonify({"error": "Note not found"}), 404)
        return jsonify(_note_to_dict(note))

    @authenticate()
    def patch(self, session: Session, allele_id: int, note_id: int, user: user.User, **kwargs):
        """
        Updates the content of a variant note. Only the author may update.

        ---
        summary: Update variant note
        tags:
            - Variant Notes
        """
        note = (
            session.query(VariantNote)
            .filter(VariantNote.id == note_id, VariantNote.allele_id == allele_id)
            .first()
        )
        if not note:
            return make_response(jsonify({"error": "Note not found"}), 404)
        if note.user_id != user.id:
            return make_response(jsonify({"error": "Only the author may edit this note"}), 403)

        data = request.get_json(force=True, silent=True) or {}
        content = data.get("content")
        if not content:
            return make_response(jsonify({"error": "Missing 'content'"}), 400)

        note.content = content
        note.date_updated = datetime.datetime.now(pytz.utc)
        session.commit()
        return jsonify(_note_to_dict(note))

    @authenticate()
    def delete(self, session: Session, allele_id: int, note_id: int, user: user.User, **kwargs):
        """
        Deletes a variant note. Only the author may delete.

        ---
        summary: Delete variant note
        tags:
            - Variant Notes
        """
        note = (
            session.query(VariantNote)
            .filter(VariantNote.id == note_id, VariantNote.allele_id == allele_id)
            .first()
        )
        if not note:
            return make_response(jsonify({"error": "Note not found"}), 404)
        if note.user_id != user.id:
            return make_response(jsonify({"error": "Only the author may delete this note"}), 403)

        session.delete(note)
        session.commit()
        return "", 204
