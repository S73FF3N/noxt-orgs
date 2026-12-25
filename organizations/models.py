from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

hex_colour = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Bitte eine Farbe wie #22c55e angeben.")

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

    # Joining by e-mail domain (site admin only: the domain must belong to the organisation)
    DOMAIN_OFF, DOMAIN_REQUEST, DOMAIN_AUTO = "off", "request", "auto"
    DOMAIN_CHOICES = [(DOMAIN_OFF, "Aus"), (DOMAIN_REQUEST, "Beitrittsanfrage an die Admins"),
                      (DOMAIN_AUTO, "Sofort Mitglied")]
    # db_default: older data migrations (in the apps) create rows without these columns
    join_domains = models.CharField(
        "E-Mail-Domains", max_length=200, blank=True, db_default="",
        help_text="Z. B. „noxt.de“; mehrere durch Komma getrennt. Zählt nur für bestätigte Adressen "
                  "(z. B. die Google-Anmeldung).")
    domain_join = models.CharField("Beitritt per Domain", max_length=10, choices=DOMAIN_CHOICES, default=DOMAIN_OFF,
                                   db_default=DOMAIN_OFF)

    # Branding (organisation admins)
    short_name = models.CharField("Kurzname", max_length=12, blank=True, db_default="",
                                  help_text="Für kleine Flächen, z. B. den Aufdruck auf dem Standard-Shirt.")
    logo = models.ImageField("Logo", upload_to="organizations/", blank=True, db_default="")
    primary_color = models.CharField("Hauptfarbe", max_length=7, blank=True, validators=[hex_colour], db_default="",
                                     help_text="Auch die Farbe des Standard-Shirts der Avatare.")
    accent_color = models.CharField("Akzentfarbe", max_length=7, blank=True, validators=[hex_colour], db_default="")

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

    JOIN_ADMIN, JOIN_REQUEST, JOIN_OPEN = "admin", "request", "open"
    JOIN_CHOICES = [(JOIN_ADMIN, "Nur durch die Leitung"), (JOIN_REQUEST, "Auf Anfrage"),
                    (JOIN_OPEN, "Offen für alle Mitglieder")]
    join_policy = models.CharField("Teilnahme", max_length=10, choices=JOIN_CHOICES, default=JOIN_ADMIN,
                                   db_default=JOIN_ADMIN)
    LEAGUE, TOURNAMENT = "league", "tournament"
    KIND_CHOICES = [(LEAGUE, "Liga mit Saisons"), (TOURNAMENT, "Turnier")]
    kind = models.CharField("Art", max_length=12, choices=KIND_CHOICES, default=LEAGUE, db_default=LEAGUE,
                            help_text="Turniere gibt es nur in der Kickerliga.")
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
    PARTICIPANT, LEAD = "participant", "lead"
    ROLE_CHOICES = [(PARTICIPANT, "Teilnehmer"), (LEAD, "Wettbewerbsleitung")]
    role = models.CharField("Rolle", max_length=12, choices=ROLE_CHOICES, default=PARTICIPANT,
                            db_default=PARTICIPANT)

    objects = CompetitionMemberQuerySet.as_manager()

    class Meta:
        ordering = ["competition", "user__username"]
        constraints = [models.UniqueConstraint(fields=["competition", "user"], name="organizations_one_entry")]
        verbose_name = "Teilnahme"
        verbose_name_plural = "Teilnahmen"

    def __str__(self):
        return f"{self.user} in {self.competition}"


class Invitation(models.Model):
    """An organisation admin invites someone by e-mail (an existing account or a new one).

    The link carries a secret token; only its hash is stored. Valid for a few days, used once,
    revocable. Whoever opens it signs in (or signs up) and accepts it explicitly.
    """

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invitations",
                                     verbose_name="Organisation")
    email = models.EmailField("E-Mail")
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    competitions = models.ManyToManyField(Competition, blank=True, related_name="+", verbose_name="Wettbewerbe",
                                          help_text="Beim Annehmen nimmt die Person an diesen Wettbewerben teil.")
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+", verbose_name="Eingeladen von")
    created_at = models.DateTimeField("Verschickt", default=timezone.now)
    expires_at = models.DateTimeField("Gültig bis")
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+", verbose_name="Angenommen von")
    accepted_at = models.DateTimeField("Angenommen", null=True, blank=True)
    revoked_at = models.DateTimeField("Widerrufen", null=True, blank=True)

    OPEN, ACCEPTED, REVOKED, EXPIRED = "open", "accepted", "revoked", "expired"

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Einladung"
        verbose_name_plural = "Einladungen"

    def __str__(self):
        return f"{self.email} → {self.organization}"

    @property
    def status(self):
        if self.accepted_at:
            return self.ACCEPTED
        if self.revoked_at:
            return self.REVOKED
        if self.expires_at <= timezone.now():
            return self.EXPIRED
        return self.OPEN

    @property
    def is_open(self):
        return self.status == self.OPEN

    @property
    def status_label(self):
        return {self.OPEN: "offen", self.ACCEPTED: "angenommen", self.REVOKED: "widerrufen",
                self.EXPIRED: "abgelaufen"}[self.status]


class InviteLink(models.Model):
    """A link to share (e.g. in a team chat): whoever opens it can join, until it expires, reaches
    its limit or is revoked. Unlike :class:`Invitation` it is meant to be passed on, so the admins
    can copy it again later (the token is stored)."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invite_links",
                                     verbose_name="Organisation")
    token = models.CharField(max_length=64, unique=True, editable=False)
    competitions = models.ManyToManyField(Competition, blank=True, related_name="+", verbose_name="Wettbewerbe")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+", verbose_name="Angelegt von")
    created_at = models.DateTimeField("Angelegt", default=timezone.now)
    expires_at = models.DateTimeField("Gültig bis")
    max_uses = models.PositiveIntegerField("Höchstens", null=True, blank=True, help_text="Leer: unbegrenzt.")
    uses = models.PositiveIntegerField("Genutzt", default=0)
    revoked_at = models.DateTimeField("Widerrufen", null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Einladungslink zum Teilen"
        verbose_name_plural = "Einladungslinks zum Teilen"

    def __str__(self):
        return f"Link für {self.organization} ({self.uses}/{self.max_uses or '∞'})"

    @property
    def is_open(self):
        return (self.revoked_at is None and self.expires_at > timezone.now()
                and (self.max_uses is None or self.uses < self.max_uses))

    @property
    def status_label(self):
        if self.revoked_at:
            return "widerrufen"
        if self.expires_at <= timezone.now():
            return "abgelaufen"
        if self.max_uses is not None and self.uses >= self.max_uses:
            return "ausgeschöpft"
        return "aktiv"


class JoinRequest(models.Model):
    """Someone asks to join an organisation (``competition`` empty: via their e-mail domain) or a
    member asks to take part in a competition. Admins (or the competition's leads) decide."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="join_requests",
                                     verbose_name="Organisation")
    competition = models.ForeignKey(Competition, on_delete=models.CASCADE, null=True, blank=True,
                                    related_name="join_requests", verbose_name="Wettbewerb")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="join_requests",
                             verbose_name="Benutzer")
    created_at = models.DateTimeField("Angefragt", default=timezone.now)
    decided_at = models.DateTimeField("Entschieden", null=True, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+", verbose_name="Entschieden von")
    approved = models.BooleanField("Angenommen", null=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "Beitrittsanfrage"
        verbose_name_plural = "Beitrittsanfragen"

    def __str__(self):
        return f"{self.user} → {self.competition or self.organization}"

    @property
    def is_open(self):
        return self.decided_at is None


class AuditEntry(models.Model):
    """What admins and competition leads did, for everyone who administers the organisation."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="audit_entries",
                                     verbose_name="Organisation")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="+", verbose_name="Von")
    action = models.CharField("Aktion", max_length=40)
    text = models.CharField("Beschreibung", max_length=300)
    created_at = models.DateTimeField("Zeitpunkt", default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Protokolleintrag"
        verbose_name_plural = "Protokoll"

    def __str__(self):
        return f"{self.created_at:%d.%m.%Y %H:%M} {self.text}"
