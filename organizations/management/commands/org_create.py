"""Create an organisation (site admin) and switch apps on for it.

    python manage.py org_create "Familie Muster" --apps buzzinga
    python manage.py org_create "Familie Muster" --slug familie-muster --apps buzzinga kicker
"""

from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify

from organizations.models import APP_CHOICES, Organization, OrgApp

UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


class Command(BaseCommand):
    help = "Organisation anlegen und Apps freischalten."

    def add_arguments(self, parser):
        parser.add_argument("name")
        parser.add_argument("--slug", help="Kürzel für Adressen; ohne Angabe aus dem Namen gebildet.")
        parser.add_argument("--apps", nargs="*", default=[], choices=[key for key, _ in APP_CHOICES])

    def handle(self, *args, name, slug=None, apps=(), **options):
        slug = slug or slugify(name.translate(UMLAUTS))
        if not slug:
            raise CommandError("Aus dem Namen lässt sich kein Kürzel bilden, bitte --slug angeben.")
        org, created = Organization.objects.get_or_create(name=name, defaults={"slug": slug})
        if not created and org.slug != slug and options.get("slug"):
            raise CommandError(f"„{name}“ gibt es schon, mit dem Kürzel „{org.slug}“.")
        for app in apps:
            OrgApp.objects.update_or_create(organization=org, app=app, defaults={"enabled": True})
        state = "angelegt" if created else "gab es schon"
        enabled = ", ".join(a.get_app_display() for a in org.apps.filter(enabled=True)) or "keine"
        self.stdout.write(self.style.SUCCESS(f"„{org.name}“ ({org.slug}) {state}. Apps: {enabled}."))
