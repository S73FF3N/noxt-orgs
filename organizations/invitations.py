"""Inviting people into an organisation, and members leaving it.

- An organisation admin invites by e-mail, optionally into competitions. The link carries a random
  token; only its SHA-256 is stored. It is valid for :data:`VALID_DAYS` days and used once. A new
  invitation for the same address replaces the open one; "send again" gives a new link.
- Opening the link remembers it in the session (:func:`remember`): the project's sign-up may then
  open for this person (see :func:`pending`), who signs in or signs up and accepts explicitly.
- Accepting makes the person a member (again) and a participant of the competitions. Who becomes
  an organisation admin is decided by the site admin, never by an invitation.
"""

import datetime
import hashlib
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import CompetitionMember, Invitation, InviteLink, Membership

VALID_DAYS = 7
SESSION_KEY = "organization_invitation"
LINK_SESSION_KEY = "organization_invite_link"


class InvitationError(Exception):
    pass


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token():
    return secrets.token_urlsafe(32)


@transaction.atomic
def invite(org, email, invited_by, competitions=()):
    """Create an invitation; returns ``(invitation, token)``. Open invitations to the same address
    are revoked (only the newest link works)."""
    email = email.strip().lower()
    now = timezone.now()
    Invitation.objects.filter(organization=org, email__iexact=email, accepted_at__isnull=True,
                              revoked_at__isnull=True).update(revoked_at=now)
    token = _new_token()
    invitation = Invitation.objects.create(organization=org, email=email, token_hash=_hash(token),
                                           invited_by=invited_by, created_at=now,
                                           expires_at=now + datetime.timedelta(days=VALID_DAYS))
    invitation.competitions.set([c for c in competitions if c.organization_id == org.pk])
    return invitation, token


def renew(invitation):
    """A new link (and validity) for an open or expired invitation; returns the token."""
    if invitation.accepted_at or invitation.revoked_at:
        raise InvitationError("Diese Einladung ist schon angenommen oder widerrufen.")
    token = _new_token()
    now = timezone.now()
    invitation.token_hash = _hash(token)
    invitation.created_at = now
    invitation.expires_at = now + datetime.timedelta(days=VALID_DAYS)
    invitation.save(update_fields=["token_hash", "created_at", "expires_at"])
    return token


def revoke(invitation):
    if invitation.accepted_at is None and invitation.revoked_at is None:
        invitation.revoked_at = timezone.now()
        invitation.save(update_fields=["revoked_at"])


def find(token):
    """The invitation of a link (in any state), or ``None``."""
    if not token:
        return None
    return Invitation.objects.select_related("organization", "invited_by").filter(token_hash=_hash(token)).first()


def link(request, token):
    return request.build_absolute_uri(reverse("organizations:invitation", args=[token]))


def existing_account(email):
    """The account that already uses ``email`` (its own address or a confirmed sign-in address)."""
    from django.apps import apps
    from django.contrib.auth import get_user_model

    users = get_user_model().objects.filter(email__iexact=email)
    if apps.is_installed("allauth.account"):
        from allauth.account.models import EmailAddress

        users = users | get_user_model().objects.filter(
            pk__in=EmailAddress.objects.filter(email__iexact=email, verified=True).values("user"))
    users = list(users.distinct()[:2])
    return users[0] if len(users) == 1 else None


def send(request, invitation, token):
    """E-mail the link. Returns False if sending failed (the admin can pass the link on)."""
    site = getattr(settings, "ORGANIZATIONS_SITE_NAME", "") or request.get_host()
    context = {"invitation": invitation, "org": invitation.organization, "link": link(request, token),
               "site": site, "inviter": invitation.invited_by, "days": VALID_DAYS,
               "competitions": list(invitation.competitions.all()),
               "has_account": existing_account(invitation.email) is not None}
    subject = f"Einladung zu „{invitation.organization.name}“ ({site})"
    body = render_to_string("organizations/invitation_email.txt", context)
    try:
        send_mail(subject, body, None, [invitation.email])
    except Exception:  # noqa: BLE001  (any mail problem: the link is shown to the admin instead)
        return False
    return True


# ------------------------------------------------------------------------------------ the session
def remember(request, token):
    request.session[SESSION_KEY] = token


def forget(request):
    request.session.pop(SESSION_KEY, None)
    request.session.pop(LINK_SESSION_KEY, None)


def pending(request):
    """The open invitation or share link the person opened in this session, or ``None``. Projects
    use it to open their sign-up for invited people only."""
    invitation = find(request.session.get(SESSION_KEY))
    if invitation is not None and invitation.is_open:
        return invitation
    link_ = find_link(request.session.get(LINK_SESSION_KEY))
    return link_ if link_ is not None and link_.is_open else None


# ------------------------------------------------------------------------------------ accepting
def join(org, user, competitions=()):
    """``user`` becomes a member of ``org`` (again) and a participant of ``competitions``.
    Returns True if they were not a member before."""
    membership, created = Membership.objects.get_or_create(user=user, organization=org)
    new = created
    if not created and membership.left_at is not None:
        membership.left_at = None
        membership.joined_at = timezone.now()
        membership.save(update_fields=["left_at", "joined_at"])
        new = True
    for competition in competitions:
        if competition.organization_id != org.pk:
            continue
        entry, created = CompetitionMember.objects.get_or_create(competition=competition, user=user)
        if not created and entry.left_at is not None:
            entry.left_at = None
            entry.joined_at = timezone.now()
            entry.save(update_fields=["left_at", "joined_at"])
    return new


@transaction.atomic
def accept(invitation, user):
    """``user`` joins the organisation (again) and the invitation's competitions."""
    from .audit import log, name

    invitation = Invitation.objects.select_for_update().get(pk=invitation.pk)
    if not invitation.is_open:
        raise InvitationError(f"Diese Einladung ist {invitation.status_label}.")
    org = invitation.organization
    join(org, user, invitation.competitions.all())
    membership = Membership.objects.get(user=user, organization=org)
    log(org, user, "invitation.accepted", f"{name(user)} hat die Einladung an {invitation.email} angenommen")
    invitation.accepted_by = user
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_by", "accepted_at"])
    return membership


# ------------------------------------------------------------------------------------ leaving
def remove_member(org, user, by):
    """End ``user``'s membership (their history stays). Admins are only removed by the site admin."""
    membership = Membership.objects.current().filter(organization=org, user=user).first()
    if membership is None:
        raise InvitationError("Diese Person ist kein Mitglied.")
    if user == by:
        raise InvitationError("Dich selbst kannst du hier nicht entfernen.")
    if membership.is_admin and not by.is_superuser:
        raise InvitationError("Admins der Organisation entfernt nur der Seiten-Admin.")
    membership.left_at = timezone.now()
    membership.save(update_fields=["left_at"])
    return membership


# ------------------------------------------------------------------------------------ share links
LINK_DAYS = 14


def create_link(org, created_by, days=LINK_DAYS, max_uses=None, competitions=()):
    link_ = InviteLink.objects.create(organization=org, token=secrets.token_urlsafe(24), created_by=created_by,
                                      expires_at=timezone.now() + datetime.timedelta(days=days),
                                      max_uses=max_uses or None)
    link_.competitions.set([c for c in competitions if c.organization_id == org.pk])
    return link_


def find_link(token):
    if not token:
        return None
    return InviteLink.objects.select_related("organization").filter(token=token).first()


def share_url(request, link_):
    return request.build_absolute_uri(reverse("organizations:join-link", args=[link_.token]))


def revoke_link(link_):
    if link_.revoked_at is None:
        link_.revoked_at = timezone.now()
        link_.save(update_fields=["revoked_at"])


def remember_link(request, token):
    request.session[LINK_SESSION_KEY] = token


@transaction.atomic
def join_with_link(link_, user):
    """``user`` joins through a share link; only new members count towards its limit."""
    from .audit import log, name

    link_ = InviteLink.objects.select_for_update().get(pk=link_.pk)
    if not link_.is_open:
        raise InvitationError(f"Dieser Link ist {link_.status_label}.")
    if join(link_.organization, user, link_.competitions.all()):
        link_.uses += 1
        link_.save(update_fields=["uses"])
        log(link_.organization, user, "link.joined", f"{name(user)} ist über den Einladungslink beigetreten")
    return link_
