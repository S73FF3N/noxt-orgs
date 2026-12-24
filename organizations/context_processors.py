from .access import enabled_apps, organizations_of
from .current import current_org


def organizations(request):
    """``current_org``, ``my_orgs`` (only filled if there is more than one to choose from) and
    ``org_apps`` (keys of the apps switched on for the current organisation)."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {"current_org": None, "my_orgs": [], "org_apps": set()}
    orgs = list(organizations_of(request.user))
    org = current_org(request)
    return {"current_org": org, "my_orgs": orgs if len(orgs) > 1 else [], "org_apps": enabled_apps(org)}
