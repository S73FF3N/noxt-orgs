"""The first organisation, noxt!, with both apps. Members are added with ``manage.py org_members``
(see docs/ORGANISATIONEN_PLAN.md), since the migration cannot know who belongs where."""

from django.db import migrations


def create_noxt(apps, schema_editor):
    Organization = apps.get_model("organizations", "Organization")
    OrgApp = apps.get_model("organizations", "OrgApp")
    org, _ = Organization.objects.get_or_create(slug="noxt", defaults={"name": "noxt!"})
    for app in ("kicker", "buzzinga"):
        OrgApp.objects.get_or_create(organization=org, app=app)


class Migration(migrations.Migration):
    dependencies = [("organizations", "0001_initial")]

    operations = [migrations.RunPython(create_noxt, migrations.RunPython.noop)]
