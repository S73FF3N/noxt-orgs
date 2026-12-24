from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .access import can_manage, competitions, enabled_apps, members_of, participants_of
from .current import current_org, switch_competition, switch_org
from .forms import CompetitionForm
from .hooks import admin_links
from .models import APP_CHOICES, Competition, Organization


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
    return render(request, "organizations/manage.html", {
        "org": org, "sections": sections, "members": members_of(org).order_by("username"),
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
