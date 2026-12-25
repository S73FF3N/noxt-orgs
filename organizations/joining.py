"""Joining without an invitation, and competition leads.

- **E-mail domain:** an organisation can name domains (``join_domains``, set by the site admin).
  Whoever signs in with a *confirmed* address of such a domain (e.g. through Google) becomes a
  member right away or sends a join request to the admins (``domain_join``). Checked at every
  sign-in (:func:`on_login`).
- **Competitions:** members join open competitions themselves, ask for competitions "on request",
  and leave competitions. The organisation's admins and the competition's leads decide requests.
- **Leads** (``CompetitionMember.role``) manage a competition's participants, requests and seasons
  without being organisation admins.
"""

from django.apps import apps
from django.db import transaction
from django.utils import timezone

from .access import can_manage, is_member, participants_of
from .audit import log, name
from .models import Competition, CompetitionMember, JoinRequest, Organization


class JoinError(Exception):
    pass


# ------------------------------------------------------------------------------------ domains
def verified_emails(user):
    """Confirmed addresses of ``user`` (allauth's e-mail addresses; nothing without allauth)."""
    if not apps.is_installed("allauth.account"):
        return set()
    from allauth.account.models import EmailAddress

    return {e.lower() for e in EmailAddress.objects.filter(user=user, verified=True).values_list("email", flat=True)}


def domains_of(org):
    return {d.strip().lower().lstrip("@") for d in org.join_domains.split(",") if d.strip()}


def matching_organizations(user):
    """Active organisations that take members of one of the user's confirmed e-mail domains."""
    mine = {email.rsplit("@", 1)[-1] for email in verified_emails(user) if "@" in email}
    if not mine:
        return []
    candidates = Organization.objects.filter(active=True).exclude(domain_join=Organization.DOMAIN_OFF)
    return [org for org in candidates if domains_of(org) & mine]


def on_login(user):
    """Called at sign-in: join (or ask to join) the organisations of the user's e-mail domains.
    Someone who left or was declined is not added again by their domain."""
    from .models import Membership

    for org in matching_organizations(user):
        if Membership.objects.filter(user=user, organization=org).exists():
            continue  # member, or left / was removed: an invitation brings them back
        if org.domain_join == Organization.DOMAIN_AUTO:
            Membership.objects.create(user=user, organization=org)
            log(org, user, "domain.joined", f"{name(user)} ist über die E-Mail-Domain beigetreten")
        elif not JoinRequest.objects.filter(organization=org, competition=None, user=user).exists():
            JoinRequest.objects.create(organization=org, user=user)
            log(org, user, "domain.requested", f"{name(user)} möchte über die E-Mail-Domain beitreten")


def connect_login_signal():
    from django.contrib.auth.signals import user_logged_in

    def joined_on_login(sender, request, user, **kwargs):
        try:
            on_login(user)
        except Exception:  # noqa: BLE001  (signing in must never fail because of this)
            pass

    user_logged_in.connect(joined_on_login, dispatch_uid="organizations_domain_join", weak=False)


# ------------------------------------------------------------------------------------ competitions
def entry_of(user, competition):
    return CompetitionMember.objects.current().filter(competition=competition, user=user).first()


def can_lead(user, competition):
    """Organisation admin, site admin, or lead of ``competition``."""
    if competition is None or not user.is_authenticated:
        return False
    if can_manage(user, competition.organization):
        return True
    entry = entry_of(user, competition)
    return entry is not None and entry.role == CompetitionMember.LEAD and is_member(user, competition.organization)


def led_competitions(user, org, app=None):
    """Competitions of ``org`` the user leads (all of them for admins)."""
    qs = Competition.objects.filter(organization=org)
    if app:
        qs = qs.filter(app=app)
    if can_manage(user, org):
        return qs
    leads = CompetitionMember.objects.current().filter(user=user, role=CompetitionMember.LEAD).values("competition")
    return qs.filter(pk__in=leads) if is_member(user, org) else qs.none()


def leads_of(competition):
    entries = CompetitionMember.objects.current().filter(competition=competition, role=CompetitionMember.LEAD)
    return participants_of(competition).filter(pk__in=entries.values("user"))


def set_leads(competition, users):
    """Make exactly ``users`` (who must take part) the leads of ``competition``."""
    wanted = {u.pk for u in users}
    for entry in CompetitionMember.objects.current().filter(competition=competition):
        role = CompetitionMember.LEAD if entry.user_id in wanted else CompetitionMember.PARTICIPANT
        if entry.role != role:
            entry.role = role
            entry.save(update_fields=["role"])


@transaction.atomic
def ask_to_join(user, competition):
    """Join an open competition, or ask for one "on request". Returns "joined" or "requested"."""
    if competition.archived:
        raise JoinError("Dieser Wettbewerb ist archiviert.")
    if not is_member(user, competition.organization):
        raise JoinError("Nur Mitglieder der Organisation können teilnehmen.")
    if entry_of(user, competition) is not None:
        raise JoinError("Du nimmst schon teil.")
    if competition.join_policy == Competition.JOIN_OPEN:
        _add(competition, user)
        log(competition.organization, user, "competition.joined",
            f"{name(user)} nimmt jetzt an „{competition}“ teil")
        return "joined"
    if competition.join_policy == Competition.JOIN_REQUEST:
        if JoinRequest.objects.filter(competition=competition, user=user, decided_at=None).exists():
            raise JoinError("Deine Anfrage liegt schon vor.")
        JoinRequest.objects.create(organization=competition.organization, competition=competition, user=user)
        log(competition.organization, user, "competition.requested",
            f"{name(user)} möchte an „{competition}“ teilnehmen")
        return "requested"
    raise JoinError("An diesem Wettbewerb nimmt teil, wen die Leitung einträgt.")


def leave(user, competition):
    entry = entry_of(user, competition)
    if entry is None:
        raise JoinError("Du nimmst nicht teil.")
    entry.left_at = timezone.now()
    entry.save(update_fields=["left_at"])
    log(competition.organization, user, "competition.left", f"{name(user)} nimmt nicht mehr an „{competition}“ teil")


def _add(competition, user):
    entry, created = CompetitionMember.objects.get_or_create(competition=competition, user=user)
    if not created and entry.left_at is not None:
        entry.left_at = None
        entry.joined_at = timezone.now()
        entry.role = CompetitionMember.PARTICIPANT
        entry.save(update_fields=["left_at", "joined_at", "role"])


def can_decide(user, join_request):
    if join_request.competition_id:
        return can_lead(user, join_request.competition)
    return can_manage(user, join_request.organization)


def open_requests(org, user):
    """Undecided requests ``user`` may decide: all of the organisation for its admins, those of the
    competitions they lead otherwise."""
    qs = JoinRequest.objects.filter(organization=org, decided_at=None).select_related("user", "competition")
    if can_manage(user, org):
        return qs
    return qs.filter(competition__in=led_competitions(user, org))


@transaction.atomic
def decide(join_request, by, approve):
    from .invitations import join

    if not join_request.is_open:
        raise JoinError("Diese Anfrage ist schon entschieden.")
    if not can_decide(by, join_request):
        raise JoinError("Darüber entscheidest du nicht.")
    join_request.decided_at = timezone.now()
    join_request.decided_by = by
    join_request.approved = approve
    join_request.save(update_fields=["decided_at", "decided_by", "approved"])
    target = join_request.competition or join_request.organization
    if approve:
        if join_request.competition_id:
            if not is_member(join_request.user, join_request.organization):
                raise JoinError("Die Person ist nicht mehr Mitglied der Organisation.")
            _add(join_request.competition, join_request.user)
        else:
            join(join_request.organization, join_request.user)
    log(join_request.organization, by, "request.approved" if approve else "request.declined",
        f"{name(by)} hat die Anfrage von {name(join_request.user)} für „{target}“ "
        f"{'angenommen' if approve else 'abgelehnt'}")
    return join_request
