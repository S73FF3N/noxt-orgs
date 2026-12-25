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


# ------------------------------------------------------------------------------------ competitions
def _competition_key(org, app):
    return f"competition:{org.pk}:{app}"


def current_competition(request, app):
    """The competition of ``app`` the person is looking at in the current organisation.

    From the session; else the first one they take part in; else the first one (``None`` if the
    organisation has none). Archived competitions stay selectable once chosen (to read them).
    """
    from .access import competitions, competitions_of
    from .models import Competition

    org = current_org(request)
    if org is None:
        return None
    cache = f"_current_competition_{app}"
    if hasattr(request, cache):
        return getattr(request, cache)
    wanted = request.session.get(_competition_key(org, app))
    competition = (Competition.objects.filter(pk=wanted, organization=org, app=app).first() if wanted else None)
    if competition is None:
        competition = competitions_of(request.user, org, app).first() or competitions(org, app).first()
    setattr(request, cache, competition)
    return competition


def switch_competition(request, competition):
    """Look at ``competition`` from now on. False if it is not one of the current organisation."""
    org = current_org(request)
    if org is None or competition.organization_id != org.pk:
        return False
    request.session[_competition_key(org, competition.app)] = competition.pk
    setattr(request, f"_current_competition_{competition.app}", competition)
    return True
