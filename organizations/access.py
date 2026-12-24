"""Who may do what in which organisation. The apps ask these helpers instead of the models.

The site admin is the superuser: they manage every organisation, but only use the apps of the
organisations they are a member of.
"""

from django.contrib.auth import get_user_model

from .models import Competition, CompetitionMember, Membership, Organization, OrgApp


def _member_filter(user):
    return Membership.objects.current().filter(user=user)


def organizations_of(user):
    """The active organisations the user currently belongs to, earliest joined first."""
    if not user.is_authenticated:
        return Organization.objects.none()
    return (Organization.objects.filter(memberships__in=_member_filter(user))
            .order_by("memberships__joined_at", "name"))


def members_of(org):
    """Users who currently belong to ``org`` (none for ``None``)."""
    if org is None:
        return get_user_model().objects.none()
    return get_user_model().objects.filter(pk__in=Membership.objects.current().filter(organization=org)
                                           .values("user"))


def enabled_apps(org):
    """Keys of the apps switched on for ``org``."""
    if org is None or not org.active:
        return set()
    return set(OrgApp.objects.filter(organization=org, enabled=True).values_list("app", flat=True))


def membership(user, org):
    if not user.is_authenticated or org is None:
        return None
    return _member_filter(user).filter(organization=org).first()


def is_member(user, org):
    return membership(user, org) is not None


def is_org_admin(user, org):
    member = membership(user, org)
    return member is not None and member.is_admin


def can_manage(user, org):
    """Org admin or site admin: may manage members, competitions and seasons of ``org``."""
    return user.is_authenticated and user.is_active and (user.is_superuser or is_org_admin(user, org))


def app_enabled(org, app):
    return org is not None and org.active and OrgApp.objects.filter(organization=org, app=app, enabled=True).exists()


def can_use_app(user, org, app):
    return user.is_authenticated and user.is_active and is_member(user, org) and app_enabled(org, app)


# ------------------------------------------------------------------------------------ competitions
def competitions(org, app, include_archived=False):
    """The organisation's competitions in ``app``."""
    if org is None:
        return Competition.objects.none()
    qs = Competition.objects.filter(organization=org, app=app)
    return qs if include_archived else qs.filter(archived=False)


def participants_of(competition):
    """Users currently taking part in ``competition`` (and still members of its organisation)."""
    if competition is None:
        return get_user_model().objects.none()
    entries = CompetitionMember.objects.current().filter(competition=competition).values("user")
    return members_of(competition.organization).filter(pk__in=entries)


def is_participant(user, competition):
    return (competition is not None and user.is_authenticated
            and participants_of(competition).filter(pk=user.pk).exists())


def competitions_of(user, org, app):
    """Competitions of ``org`` in ``app`` the user takes part in (not archived)."""
    if not user.is_authenticated:
        return Competition.objects.none()
    entries = CompetitionMember.objects.current().filter(user=user).values("competition")
    return competitions(org, app).filter(pk__in=entries)


def can_enter_results(user, competition):
    """Participants, and the organisation's admins, enter results in a running competition."""
    if competition is None or competition.archived:
        return False
    return is_participant(user, competition) or can_manage(user, competition.organization)


def set_participants(competition, users):
    """Make exactly ``users`` the participants: new ones join, missing ones leave (history stays)."""
    from django.utils import timezone

    wanted = {u.pk for u in users}
    now = timezone.now()
    for entry in CompetitionMember.objects.filter(competition=competition):
        if entry.user_id in wanted and entry.left_at is not None:
            entry.left_at = None
            entry.joined_at = now
            entry.save(update_fields=["left_at", "joined_at"])
        elif entry.user_id not in wanted and entry.left_at is None:
            entry.left_at = now
            entry.save(update_fields=["left_at"])
        wanted.discard(entry.user_id)
    CompetitionMember.objects.bulk_create([CompetitionMember(competition=competition, user_id=uid) for uid in wanted])
