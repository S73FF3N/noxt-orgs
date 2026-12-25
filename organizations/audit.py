"""The organisation's log of what admins and competition leads did (shown under "Verwaltung").

Apps log their own admin actions too, e.g. a confirmed or deleted result::

    from organizations.audit import log
    log(org, request.user, "result.confirmed", f"Ergebnis vom {result.quiz_date:%d.%m.%Y} bestätigt")
"""

from .models import AuditEntry


def log(org, actor, action, text):
    """Record ``text``; ``org`` is an organisation or its id. Never raises (a log must not break the action)."""
    if org is None:
        return None
    try:
        return AuditEntry.objects.create(
            organization_id=getattr(org, "pk", org),
            actor=actor if actor is not None and getattr(actor, "is_authenticated", False) else None,
            action=action[:40], text=text[:300])
    except Exception:  # noqa: BLE001
        return None


def name(user):
    return (user.get_full_name() or user.get_username()) if user is not None else "jemand"
