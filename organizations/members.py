"""Find people by what the site admin types: username, else unique first name, else full name."""

from django.contrib.auth import get_user_model
from django.db.models import Value
from django.db.models.functions import Concat


def find_user(name):
    """``(user, None)`` or ``(None, reason)``."""
    users = get_user_model().objects
    exact = list(users.filter(username__iexact=name))
    if len(exact) == 1:
        return exact[0], None
    for qs in (users.filter(first_name__iexact=name),
               users.annotate(full=Concat("first_name", Value(" "), "last_name")).filter(full__iexact=name)):
        found = list(qs[:5])
        if len(found) == 1:
            return found[0], None
        if len(found) > 1:
            return None, "mehrdeutig: " + ", ".join(u.username for u in found)
    return None, "nicht gefunden"


def without_organization():
    """Accounts that currently belong to no organisation."""
    from .models import Membership

    current = Membership.objects.filter(left_at__isnull=True).values("user")
    return get_user_model().objects.exclude(pk__in=current)
