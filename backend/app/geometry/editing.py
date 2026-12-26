"""Pure document edits shared by agent tools. They mirror the interactive workspace."""

from __future__ import annotations

from app.geometry.engine import get_parent_ids
from app.geometry.models import GeometryDocument, GeometryObject


def replace_object(document: GeometryDocument, updated: GeometryObject) -> GeometryDocument:
    objects = [updated if item.id == updated.id else item for item in document.objects]
    return document.model_copy(update={"objects": objects})


def delete_object(document: GeometryDocument, object_id: str) -> tuple[GeometryDocument, tuple[str, ...]]:
    """Remove an object and everything built on it; return the removed ids in document order."""

    removed = {object_id}
    pending = True
    while pending:
        dependants = {
            item.id
            for item in document.objects
            if item.id not in removed and not removed.isdisjoint(get_parent_ids(item))
        }
        removed |= dependants
        pending = bool(dependants)

    groups = []
    for group in document.groups:
        members = [member for member in group.members if member.object_id not in removed]
        if len(members) >= 2 and any(member.role == "primary" for member in members):
            groups.append(group.model_copy(update={"members": members}))
    return (
        document.model_copy(
            update={
                "objects": [item for item in document.objects if item.id not in removed],
                "groups": groups,
            }
        ),
        tuple(item.id for item in document.objects if item.id in removed),
    )
