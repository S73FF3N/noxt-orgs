from django.conf import settings
from django.shortcuts import resolve_url
from django.urls import NoReverseMatch

from .access import can_manage, enabled_apps, organizations_of
from .current import current_org


def _url(setting, *defaults):
    """The setting's URL (a URL name or a path), else the first default URL name that exists."""
    for value in ([getattr(settings, setting)] if hasattr(settings, setting) else list(defaults)):
        if not value:
            continue
        try:
            return resolve_url(value)
        except NoReverseMatch:
            continue
    return ""


def layout_urls():
    """Links of the neutral layout (``organizations/base.html``)."""
    return {"home_url": _url("ORGANIZATIONS_HOME_URL", "/"),
            "logout_url": _url("ORGANIZATIONS_LOGOUT_URL", "account_logout", "logout"),
            "login_url": _url("LOGIN_URL", "account_login", "login"),
            "privacy_url": _url("ORGANIZATIONS_PRIVACY_URL", "privacy")}


def organizations(request):
    """``current_org``, ``my_orgs`` (only filled if there is more than one to choose from) and
    ``org_apps`` (keys of the apps switched on for the current organisation) and ``can_manage_org``
    (the person administers it: link to the management page) and ``org_member`` (link to the own
    competitions page)."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {"current_org": None, "my_orgs": [], "org_apps": set(), "can_manage_org": False, "org_member": False,
                "org_layout": layout_urls()}
    orgs = list(organizations_of(request.user))
    org = current_org(request)
    return {"current_org": org, "my_orgs": orgs if len(orgs) > 1 else [], "org_apps": enabled_apps(org),
            "can_manage_org": org is not None and can_manage(request.user, org), "org_member": org is not None,
            "org_layout": layout_urls()}
