from .access import can_manage, enabled_apps, organizations_of
from .current import current_org


def organizations(request):
    """``current_org``, ``my_orgs`` (only filled if there is more than one to choose from) and
    ``org_apps`` (keys of the apps switched on for the current organisation) and ``can_manage_org``
    (the person administers it: link to the management page) and ``org_member`` (link to the own
    competitions page)."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {"current_org": None, "my_orgs": [], "org_apps": set(), "can_manage_org": False, "org_member": False}
    orgs = list(organizations_of(request.user))
    org = current_org(request)
    return {"current_org": org, "my_orgs": orgs if len(orgs) > 1 else [], "org_apps": enabled_apps(org),
            "can_manage_org": org is not None and can_manage(request.user, org), "org_member": org is not None}
