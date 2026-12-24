"""Settings for the organisations, applied from settings.py (which is not in the repository)::

    from organizations.conf import configure as configure_orgs
    configure_orgs(globals())

Adds the app and the context processor (``current_org``, ``my_orgs``) if they are missing.
"""

APP = "organizations"
CONTEXT_PROCESSOR = "organizations.context_processors.organizations"


def configure(settings):
    apps = list(settings.get("INSTALLED_APPS", []))
    if APP not in apps:
        apps.append(APP)
    settings["INSTALLED_APPS"] = apps
    templates = settings.get("TEMPLATES") or []
    if templates:
        options = templates[0].setdefault("OPTIONS", {})
        processors = list(options.get("context_processors", []))
        if CONTEXT_PROCESSOR not in processors:
            processors.append(CONTEXT_PROCESSOR)
        options["context_processors"] = processors
