"""The organisation the signed-in person is working in.

Stored in the session; without a valid choice it is the organisation the person joined first.
Cached on the request, so asking again costs nothing. ``None`` for anonymous people and for people
without an organisation (e.g. right after signing up with Google).
"""

from .access import is_member, organizations_of

SESSION_KEY = "organization"
_CACHE = "_current_organization"


def current_org(request):
    if not hasattr(request, _CACHE):
        setattr(request, _CACHE, _resolve(request))
    return getattr(request, _CACHE)


def _resolve(request):
    orgs = list(organizations_of(request.user))
    if not orgs:
        return None
    wanted = request.session.get(SESSION_KEY)
    for org in orgs:
        if org.slug == wanted:
            return org
    request.session[SESSION_KEY] = orgs[0].slug
    return orgs[0]


def switch_org(request, org):
    """Make ``org`` the current organisation. Returns False if the person is not a member."""
    if not is_member(request.user, org) or not org.active:
        return False
    request.session[SESSION_KEY] = org.slug
    setattr(request, _CACHE, org)
    return True
