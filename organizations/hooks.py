"""Links the apps add to the organisation's management page, e.g. to manage their seasons.

In ``AppConfig.ready``::

    from organizations.hooks import register_admin_link
    register_admin_link("kicker", "Saisons verwalten", "kicker:season_admin")
"""

ADMIN_LINKS = {}


def register_admin_link(app, label, url_name):
    links = ADMIN_LINKS.setdefault(app, [])
    if (label, url_name) not in links:
        links.append((label, url_name))


def admin_links(app):
    """``[(label, url)]`` of the app; links whose URL is not installed are left out."""
    from django.urls import NoReverseMatch, reverse

    out = []
    for label, url_name in ADMIN_LINKS.get(app, []):
        try:
            out.append((label, reverse(url_name)))
        except NoReverseMatch:
            pass
    return out
