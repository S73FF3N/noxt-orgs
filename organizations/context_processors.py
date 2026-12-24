from .access import organizations_of
from .current import current_org


def organizations(request):
    """``current_org`` and ``my_orgs`` (only filled if there is more than one to choose from)."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {"current_org": None, "my_orgs": []}
    orgs = list(organizations_of(request.user))
    return {"current_org": current_org(request), "my_orgs": orgs if len(orgs) > 1 else []}
