from django.conf import settings
from django.db import models
from django.utils import timezone

KICKER, BUZZINGA = "kicker", "buzzinga"
APP_CHOICES = [(KICKER, "Kickerliga"), (BUZZINGA, "Buzzinga")]


class Organization(models.Model):
    name = models.CharField("Name", max_length=80, unique=True)
    slug = models.SlugField("Kürzel", max_length=80, unique=True, help_text="Für Adressen, z. B. „noxt“.")
    active = models.BooleanField("Aktiv", default=True,
                                 help_text="Inaktive Organisationen sind für ihre Mitglieder nicht mehr wählbar.")
    created_at = models.DateTimeField("Angelegt", auto_now_add=True)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, through="Membership",
                                     through_fields=("organization", "user"), related_name="organizations")

    class Meta:
        ordering = ["name"]
        verbose_name = "Organisation"
        verbose_name_plural = "Organisationen"

    def __str__(self):
        return self.name

    def has_app(self, app):
        return self.apps.filter(app=app, enabled=True).exists()


class MembershipQuerySet(models.QuerySet):
    def current(self):
        """Memberships that have not ended, in organisations that are active."""
        return self.filter(left_at__isnull=True, organization__active=True)


class Membership(models.Model):
    ADMIN, MEMBER = "admin", "member"
    ROLE_CHOICES = [(ADMIN, "Admin der Organisation"), (MEMBER, "Mitglied")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships",
                             verbose_name="Benutzer")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships",
                                     verbose_name="Organisation")
    role = models.CharField("Rolle", max_length=10, choices=ROLE_CHOICES, default=MEMBER)
    joined_at = models.DateTimeField("Beigetreten", default=timezone.now)
    left_at = models.DateTimeField(
        "Ausgetreten", null=True, blank=True,
        help_text="Gesetzt: nicht mehr Mitglied. Die Mitgliedschaft bleibt für die Historie erhalten.")

    objects = MembershipQuerySet.as_manager()

    class Meta:
        ordering = ["organization__name", "user__username"]
        constraints = [models.UniqueConstraint(fields=["user", "organization"], name="organizations_one_membership")]
        verbose_name = "Mitgliedschaft"
        verbose_name_plural = "Mitgliedschaften"

    def __str__(self):
        return f"{self.user} in {self.organization}"

    @property
    def is_current(self):
        return self.left_at is None

    @property
    def is_admin(self):
        return self.role == self.ADMIN


class OrgApp(models.Model):
    """An app switched on for an organisation."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="apps",
                                     verbose_name="Organisation")
    app = models.CharField("App", max_length=20, choices=APP_CHOICES)
    enabled = models.BooleanField("Freigeschaltet", default=True)
    enabled_at = models.DateTimeField("Freigeschaltet seit", default=timezone.now)

    class Meta:
        ordering = ["organization__name", "app"]
        constraints = [models.UniqueConstraint(fields=["organization", "app"], name="organizations_one_app_entry")]
        verbose_name = "App-Freischaltung"
        verbose_name_plural = "App-Freischaltungen"

    def __str__(self):
        return f"{self.get_app_display()} für {self.organization}"


class Competition(models.Model):
    """A competition of an organisation in one app (e.g. a quiz round, a table football league).

    Only its participants (a subset of the organisation's members) take part; it has its own
    rankings and seasons. Ratings, XP and badges belong to the organisation, not the competition.
    """

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="competitions",
                                     verbose_name="Organisation")
    app = models.CharField("App", max_length=20, choices=APP_CHOICES)
    name = models.CharField("Name", max_length=80)
    description = models.CharField("Beschreibung", max_length=200, blank=True)
    archived = models.BooleanField("Archiviert", default=False,
                                   help_text="Archivierte Wettbewerbe bleiben lesbar, nehmen aber keine Ergebnisse mehr an.")
    created_at = models.DateTimeField("Angelegt", auto_now_add=True)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, through="CompetitionMember",
                                     through_fields=("competition", "user"), related_name="competitions")

    class Meta:
        ordering = ["organization__name", "app", "archived", "name"]
        constraints = [models.UniqueConstraint(fields=["organization", "app", "name"],
                                               name="organizations_competition_name")]
        verbose_name = "Wettbewerb"
        verbose_name_plural = "Wettbewerbe"

    def __str__(self):
        return self.name


class CompetitionMemberQuerySet(models.QuerySet):
    def current(self):
        return self.filter(left_at__isnull=True)


class CompetitionMember(models.Model):
    competition = models.ForeignKey(Competition, on_delete=models.CASCADE, related_name="memberships",
                                    verbose_name="Wettbewerb")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="competition_memberships",
                             verbose_name="Benutzer")
    joined_at = models.DateTimeField("Dabei seit", default=timezone.now)
    left_at = models.DateTimeField("Ausgeschieden", null=True, blank=True)

    objects = CompetitionMemberQuerySet.as_manager()

    class Meta:
        ordering = ["competition", "user__username"]
        constraints = [models.UniqueConstraint(fields=["competition", "user"], name="organizations_one_entry")]
        verbose_name = "Teilnahme"
        verbose_name_plural = "Teilnahmen"

    def __str__(self):
        return f"{self.user} in {self.competition}"
