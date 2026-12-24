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
- **Verwaltung** unter `/organisation/verwaltung/` für Admins der Organisation: Wettbewerbe anlegen, bearbeiten, archivieren und ihre Teilnehmer wählen. Apps hängen eigene Links an (z. B. „Saisons verwalten“) mit `organizations.hooks.register_admin_link`. Das Layout kommt aus `organizations/base.html` (Blöcke `title` und `content`); Projekte überschreiben dieses Template.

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
