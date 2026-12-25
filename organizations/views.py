from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.urls import NoReverseMatch
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .access import can_manage, competitions, enabled_apps, members_of, participants_of
from .current import current_org, switch_competition, switch_org
from . import invitations
from .forms import CompetitionForm, InviteForm
from .hooks import admin_links
from .models import APP_CHOICES, Competition, Invitation, Membership, Organization


def _back(request, fallback):
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        target = fallback
    return redirect(target)


@login_required
@require_POST
def switch(request):
    org = get_object_or_404(Organization, slug=request.POST.get("organization", ""), active=True)
    if switch_org(request, org):
        messages.success(request, f"Du bist jetzt in „{org.name}“ unterwegs.")
    else:
        messages.error(request, "Du bist kein Mitglied dieser Organisation.")
    return _back(request, getattr(settings, "ORGANIZATIONS_SWITCH_REDIRECT", "/"))


@login_required
@require_POST
def switch_competition_view(request):
    competition = Competition.objects.filter(pk=request.POST.get("competition") or 0).first()
    if competition is None or not switch_competition(request, competition):
        raise Http404
    return _back(request, getattr(settings, "ORGANIZATIONS_SWITCH_REDIRECT", "/"))


def org_admin_required(view):
    """Admin of the current organisation (or site admin who is a member of it)."""
    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        org = current_org(request)
        if org is None or not can_manage(request.user, org):
            raise Http404
        request.managed_org = org
        return view(request, *args, **kwargs)

    return wrapper


@org_admin_required
def manage(request):
    org = request.managed_org
    apps = enabled_apps(org)
    sections = []
    for key, label in APP_CHOICES:
        if key not in apps:
            continue
        rows = [{"competition": c, "participants": participants_of(c).count()}
                for c in competitions(org, key, include_archived=True)]
        sections.append({"app": key, "label": label, "rows": rows, "links": admin_links(key)})
    memberships = (Membership.objects.current().filter(organization=org).select_related("user")
                   .order_by("user__username"))
    return render(request, "organizations/manage.html", {
        "org": org, "sections": sections, "memberships": memberships,
        "invitations": [i for i in Invitation.objects.filter(organization=org).select_related("invited_by")[:50]
                        if i.status in (Invitation.OPEN, Invitation.EXPIRED)],
    })


@org_admin_required
def competition_edit(request, pk=None):
    org = request.managed_org
    competition = get_object_or_404(Competition, pk=pk, organization=org) if pk else None
    initial = {"app": request.GET.get("app")} if competition is None else None
    form = CompetitionForm(request.POST or None, instance=competition, org=org, initial=initial)
    if request.method == "POST" and form.is_valid():
        competition = form.save()
        messages.success(request, f"Wettbewerb „{competition.name}“ gespeichert.")
        return redirect("organizations:manage")
    return render(request, "organizations/competition_form.html", {"form": form, "competition": competition,
                                                                   "org": org})


# ------------------------------------------------------------------------------------ members
@org_admin_required
def invite(request):
    """Invite people; the result page shows every link once (only its hash is stored)."""
    org = request.managed_org
    form = InviteForm(request.POST or None, org=org)
    if request.method == "POST" and form.is_valid():
        rows = []
        current = set(members_of(org).values_list("email", flat=True))
        for email in form.cleaned_data["emails"]:
            account = invitations.existing_account(email)
            if (account is not None and members_of(org).filter(pk=account.pk).exists()) or email in current:
                rows.append({"email": email, "skipped": "ist schon Mitglied"})
                continue
            invitation, token = invitations.invite(org, email, request.user, form.cleaned_data["competitions"])
            rows.append({"email": email, "link": invitations.link(request, token),
                         "sent": invitations.send(request, invitation, token), "has_account": account is not None})
        return render(request, "organizations/invite_done.html", {"org": org, "rows": rows})
    return render(request, "organizations/invite.html", {"org": org, "form": form})


@org_admin_required
@require_POST
def invitation_action(request, pk):
    org = request.managed_org
    invitation = get_object_or_404(Invitation, pk=pk, organization=org)
    if request.POST.get("action") == "revoke":
        invitations.revoke(invitation)
        messages.success(request, f"Einladung an {invitation.email} widerrufen.")
        return redirect("organizations:manage")
    try:
        token = invitations.renew(invitation)
    except invitations.InvitationError as exc:
        messages.error(request, str(exc))
        return redirect("organizations:manage")
    row = {"email": invitation.email, "link": invitations.link(request, token),
           "sent": invitations.send(request, invitation, token),
           "has_account": invitations.existing_account(invitation.email) is not None}
    return render(request, "organizations/invite_done.html", {"org": org, "rows": [row]})


@org_admin_required
@require_POST
def member_remove(request, user_id):
    org = request.managed_org
    user = get_object_or_404(members_of(org), pk=user_id)
    try:
        invitations.remove_member(org, user, request.user)
        messages.success(request, f"{user.get_full_name() or user.username} ist nicht mehr Mitglied.")
    except invitations.InvitationError as exc:
        messages.error(request, str(exc))
    return redirect("organizations:manage")


# ------------------------------------------------------------------------------------ the invited person
def _url(setting, default):
    try:
        return resolve_url(getattr(settings, setting, default))
    except NoReverseMatch:
        return ""


def invitation(request, token):
    """The page behind the link: sign in or sign up, then accept (or decline)."""
    found = invitations.find(token)
    if found is None:
        raise Http404
    if request.method == "POST" and request.user.is_authenticated:
        if request.POST.get("action") == "decline":
            invitations.forget(request)
            messages.info(request, "Einladung abgelehnt.")
            return redirect(getattr(settings, "ORGANIZATIONS_SWITCH_REDIRECT", "/"))
        try:
            invitations.accept(found, request.user)
        except invitations.InvitationError as exc:
            messages.error(request, str(exc))
            return redirect(request.path)
        invitations.forget(request)
        switch_org(request, found.organization)
        messages.success(request, f"Willkommen bei „{found.organization.name}“!")
        return redirect(getattr(settings, "ORGANIZATIONS_SWITCH_REDIRECT", "/"))
    if found.is_open and not request.user.is_authenticated:
        invitations.remember(request, token)  # opens the sign-up for this person
    from urllib.parse import urlencode

    back = urlencode({"next": request.path})
    login_url, signup_url = _url("ORGANIZATIONS_LOGIN_URL", settings.LOGIN_URL), _url(
        "ORGANIZATIONS_SIGNUP_URL", "account_signup")
    member = request.user.is_authenticated and members_of(found.organization).filter(pk=request.user.pk).exists()
    return render(request, "organizations/invitation.html", {
        "invitation": found, "org": found.organization, "competitions": list(found.competitions.all()),
        "login_url": f"{login_url}?{back}" if login_url else "",
        "signup_url": f"{signup_url}?{back}" if signup_url else "",
        "member": member,
        "other_address": (request.user.is_authenticated and request.user.email
                          and request.user.email.lower() != found.email.lower()),
    })
