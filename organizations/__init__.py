"""Organisations: the level above the apps (Kickerliga, Buzzinga).

People belong to one or more organisations; each organisation has the apps it may use switched on.
Only the site admin (superuser) creates organisations and names their admins.

Phase 1 (buzzinga-website: docs/ORGANISATIONEN_PLAN.md): the models, the active organisation of a request and the
helpers in ``organizations.access``. The apps do not check them yet.

Installed as the package ``noxt-orgs``, used by buzzinga-website and the Kickerliga.
"""
