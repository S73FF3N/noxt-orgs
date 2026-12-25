# noxt-orgs

Organisationen für die noxt!-Apps (Buzzinga Quizliga, Kickerliga), als Django-App `organizations`.

- **Organisation** mit Mitgliedern (Rolle Admin oder Mitglied) und den Apps, die für sie freigeschaltet sind.
- Eine Person kann mehreren Organisationen angehören; `organizations.current.current_org(request)` liefert die aktive (aus der Session, sonst die zuerst beigetretene).
- `organizations.access`: `organizations_of`, `members_of`, `is_member`, `is_org_admin`, `can_manage`, `app_enabled`, `enabled_apps`, `can_use_app`.
- Organisationen legt nur der Seiten-Admin (Superuser) an: im Django-Admin oder mit `manage.py org_create`; Mitglieder mit `manage.py org_members`.

Plan und Hintergrund: `docs/ORGANISATIONEN_PLAN.md` in buzzinga-website.

## Wettbewerbe

- **Wettbewerb** (`Competition`): gehört zu einer Organisation und einer App, hat Teilnehmer (`CompetitionMember`, eine Teilmenge der Mitglieder), eigene Ranglisten und Saisons. Ratings, XP und Badges gelten in der ganzen Organisation.
- `organizations.access`: `competitions`, `participants_of`, `is_participant`, `competitions_of`, `can_enter_results`, `set_participants`.
- `organizations.current.current_competition(request, app)`: der Wettbewerb, den die Person gerade ansieht (Session, sonst der erste, an dem sie teilnimmt). Auswahl mit `{% include "organizations/_competition_switcher.html" %}` (Kontext: `competitions`, `competition`).
- **Verwaltung** unter `/organisation/verwaltung/` für Admins der Organisation: Wettbewerbe anlegen, bearbeiten, archivieren und ihre Teilnehmer wählen. Apps hängen eigene Links an (z. B. „Saisons verwalten“) mit `organizations.hooks.register_admin_link`. Das Layout kommt aus `organizations/base.html`: neutral, ohne Navigation einer App, mit Logo, Name und Farbe der Organisation, Wechsler, „Start“, „Wettbewerbe“, „Verwaltung“ und Abmelden (Blöcke `title`, `head`, `content`; eigenes Stylesheet `organizations/organizations.css`, Kacheln für Startseiten: `org-app-grid`/`org-app-card`). Links: `ORGANIZATIONS_HOME_URL` (Standard `/`), `ORGANIZATIONS_LOGOUT_URL` (Standard `account_logout` bzw. `logout`), `ORGANIZATIONS_PRIVACY_URL` (Standard `privacy`, falls vorhanden).

## Mitglieder und Einladungen

- Admins der Organisation laden unter „Verwaltung“ per E-Mail ein (optional gleich in Wettbewerbe) und entfernen Mitglieder (die Historie bleibt; Admins entfernt nur der Seiten-Admin). Die Ergebnisseite zeigt jeden Link einmal, falls eine Mail nicht ankommt; offene Einladungen lassen sich neu verschicken oder widerrufen.
- Der Link (`/organisation/einladung/<token>/`) ist 7 Tage gültig und nur einmal nutzbar; gespeichert wird nur ein Hash. Wer ihn öffnet, meldet sich an (`ORGANIZATIONS_LOGIN_URL`, Standard `LOGIN_URL`) oder legt ein Konto an (`ORGANIZATIONS_SIGNUP_URL`, Standard `account_signup`) und nimmt danach ausdrücklich an.
- `organizations.invitations.pending(request)`: die Einladung, die in dieser Session geöffnet wurde. Damit öffnet ein Projekt seine sonst geschlossene Registrierung nur für Eingeladene.
- Mails gehen über `send_mail` (Absender `DEFAULT_FROM_EMAIL`); `ORGANIZATIONS_SITE_NAME` erscheint im Betreff.

## Ergänzungen (0.5)

- **Einladungslink zum Teilen** (`/organisation/beitreten/<token>/`): mehrfach nutzbar, mit Ablaufdatum und optionaler Höchstzahl, widerrufbar; öffnet wie eine Einladung die Registrierung (`pending`).
- **Beitritt per E-Mail-Domain:** `join_domains` und `domain_join` (Seiten-Admin, Django-Admin). Bei jeder Anmeldung mit einer *bestätigten* Adresse der Domain (allauth, z. B. Google): sofort Mitglied oder Beitrittsanfrage an die Admins. Wer ausgetreten ist, kommt so nicht zurück.
- **Teilnahme an Wettbewerben** (`join_policy`): nur durch die Leitung, auf Anfrage oder offen. Mitglieder treten unter `/organisation/` bei, fragen an oder treten aus.
- **Wettbewerbsleitung** (`CompetitionMember.role`): verwaltet Teilnehmer und Anfragen ihres Wettbewerbs (`/organisation/wettbewerb/<id>/leitung/`) und, in den Apps, dessen Saisons. `joining.can_lead`, `led_competitions`.
- **Darstellung:** Kurzname, Logo, Haupt- und Akzentfarbe (`/organisation/verwaltung/darstellung/`).
- **Protokoll** (`AuditEntry`, `organizations.audit.log`): Einladungen, Links, Mitglieder, Wettbewerbe, Anfragen, Rollen (aus dem Django-Admin), Darstellung, und was die Apps eintragen.
- **Wettbewerbsart** (`kind`): Liga oder Turnier (Turniere nur in der Kickerliga).

## Einbinden

```
noxt-orgs @ git+https://github.com/S73FF3N/noxt-orgs.git@main
```

In `settings.py` nach `TEMPLATES`:

```python
from organizations.conf import configure as configure_orgs
configure_orgs(globals())
```

Das fügt die App und den Context-Processor (`current_org`, `my_orgs`, `org_apps`) hinzu. Den Umschalter für die Navigationsleiste bindet man mit `{% if my_orgs %}{% include "organizations/_switcher.html" %}{% endif %}` ein, die URLs mit `path("organisation/", include("organizations.urls"))`. Nach dem Wechseln geht es zurück zur Seite, von der man kam, sonst zu `ORGANIZATIONS_SWITCH_REDIRECT` (Standard `/`).

## Tests

```
python runtests.py
```
