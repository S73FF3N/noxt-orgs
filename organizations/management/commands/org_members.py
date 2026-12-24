"""Members of an organisation (site admin).

    python manage.py org_members noxt                                # list
    python manage.py org_members noxt --add anna ben --dry-run       # check the names first
    python manage.py org_members noxt --add anna --admin             # as org admin
    python manage.py org_members noxt --remove ben                   # ends the membership
    python manage.py org_members noxt --rest                         # everyone without an organisation

Names are usernames, else a unique first name, else "first last". Unknown or ambiguous names stop
the whole command before anything is saved.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from organizations.members import find_user, without_organization
from organizations.models import Membership, Organization


class Command(BaseCommand):
    help = "Mitglieder einer Organisation anzeigen, hinzufügen und entfernen."

    def add_arguments(self, parser):
        parser.add_argument("organization", help="Kürzel der Organisation, z. B. noxt")
        parser.add_argument("--add", nargs="+", default=[], metavar="NAME")
        parser.add_argument("--remove", nargs="+", default=[], metavar="NAME")
        parser.add_argument("--admin", action="store_true", help="Mit --add: als Admin der Organisation.")
        parser.add_argument("--rest", action="store_true",
                            help="Alle Konten aufnehmen, die zu keiner Organisation gehören.")
        parser.add_argument("--dry-run", action="store_true", help="Nur anzeigen, nichts speichern.")

    def handle(self, *args, organization, add, remove, admin, rest, dry_run, **options):
        org = Organization.objects.filter(slug=organization).first()
        if org is None:
            known = ", ".join(Organization.objects.values_list("slug", flat=True)) or "keine"
            raise CommandError(f"Keine Organisation „{organization}“ (vorhanden: {known}).")
        if not (add or remove or rest):
            return self._list(org)
        if admin and not add:
            raise CommandError("--admin gilt nur zusammen mit --add.")

        to_add, to_remove = self._resolve(add), self._resolve(remove)
        if rest:
            to_add += [u for u in without_organization().order_by("username") if u not in to_add]
        role = Membership.ADMIN if admin else Membership.MEMBER

        with transaction.atomic():
            for user in to_add:
                self.stdout.write(f"  + {user.username}{' (Admin)' if admin else ''}: {self._add(org, user, role)}")
            for user in to_remove:
                self.stdout.write(f"  - {user.username}: {self._remove(org, user)}")
            if dry_run:
                transaction.set_rollback(True)
        self.stdout.write(self.style.WARNING("Probelauf, nichts gespeichert.") if dry_run
                          else self.style.SUCCESS("Gespeichert."))

    def _resolve(self, names):
        users, problems = [], []
        for name in names:
            user, reason = find_user(name)
            if user is None:
                problems.append(f"„{name}“: {reason}")
            elif user not in users:
                users.append(user)
        if problems:
            raise CommandError("Nichts gespeichert. " + "; ".join(problems))
        return users

    @staticmethod
    def _add(org, user, role):
        member = Membership.objects.filter(organization=org, user=user).first()
        if member is None:
            Membership.objects.create(organization=org, user=user, role=role)
            return "aufgenommen"
        changes = []
        if member.left_at is not None:
            member.left_at = None
            changes.append("wieder aufgenommen")
        if role == Membership.ADMIN and member.role != role:
            member.role = role
            changes.append("jetzt Admin")
        if not changes:
            return "war schon Mitglied"
        member.save()
        return ", ".join(changes)

    @staticmethod
    def _remove(org, user):
        updated = Membership.objects.filter(organization=org, user=user, left_at__isnull=True).update(
            left_at=timezone.now())
        return "ausgetreten" if updated else "war kein Mitglied"

    def _list(self, org):
        apps = ", ".join(a.get_app_display() for a in org.apps.filter(enabled=True)) or "keine"
        self.stdout.write(f"{org.name} ({org.slug}), Apps: {apps}")
        members = org.memberships.filter(left_at__isnull=True).select_related("user").order_by("user__username")
        for member in members:
            self.stdout.write(f"  {member.user.username}{' (Admin)' if member.is_admin else ''}")
        self.stdout.write(f"{len(members)} Mitglieder")
        without = without_organization().count()
        if without:
            self.stdout.write(f"{without} Konten gehören zu keiner Organisation.")
