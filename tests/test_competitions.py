from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from organizations import access
from organizations.current import current_competition, switch_competition
from organizations.hooks import admin_links, register_admin_link
from organizations.models import BUZZINGA, KICKER, Competition, CompetitionMember, Membership, Organization, OrgApp


class Fixtures:
    @classmethod
    def setUpTestData(cls):
        cls.noxt = Organization.objects.get(slug="noxt")
        cls.family = Organization.objects.create(name="Familie", slug="familie")
        OrgApp.objects.create(organization=cls.family, app=BUZZINGA)
        cls.boss = User.objects.create_user("boss", password="pw")
        cls.anna = User.objects.create_user("anna", password="pw")
        cls.ben = User.objects.create_user("ben", password="pw")
        cls.ilka = User.objects.create_user("ilka", password="pw")
        Membership.objects.create(user=cls.boss, organization=cls.noxt, role=Membership.ADMIN)
        Membership.objects.create(user=cls.anna, organization=cls.noxt)
        Membership.objects.create(user=cls.ben, organization=cls.noxt)
        Membership.objects.create(user=cls.ilka, organization=cls.family)
        cls.league = Competition.objects.create(organization=cls.noxt, app=KICKER, name="Liga")
        cls.cup = Competition.objects.create(organization=cls.noxt, app=KICKER, name="Pokal")
        cls.quiz = Competition.objects.create(organization=cls.noxt, app=BUZZINGA, name="Mittagsquiz")
        access.set_participants(cls.league, [cls.anna, cls.ben])
        access.set_participants(cls.cup, [cls.ben])


class AccessTests(Fixtures, TestCase):
    def test_participants(self):
        self.assertEqual(set(access.participants_of(self.league)), {self.anna, self.ben})
        self.assertTrue(access.is_participant(self.anna, self.league))
        self.assertFalse(access.is_participant(self.anna, self.cup))
        self.assertEqual(list(access.competitions_of(self.anna, self.noxt, KICKER)), [self.league])

    def test_former_members_drop_out(self):
        Membership.objects.filter(user=self.anna).update(left_at=timezone.now())
        self.assertEqual(set(access.participants_of(self.league)), {self.ben})

    def test_set_participants_keeps_history(self):
        access.set_participants(self.league, [self.ben])
        entry = CompetitionMember.objects.get(competition=self.league, user=self.anna)
        self.assertIsNotNone(entry.left_at)
        access.set_participants(self.league, [self.anna, self.ben])
        entry.refresh_from_db()
        self.assertIsNone(entry.left_at)
        self.assertEqual(CompetitionMember.objects.filter(competition=self.league).count(), 2)

    def test_entering_results(self):
        self.assertTrue(access.can_enter_results(self.anna, self.league))
        self.assertFalse(access.can_enter_results(self.anna, self.cup))
        self.assertTrue(access.can_enter_results(self.boss, self.cup))  # org admin
        self.cup.archived = True
        self.assertFalse(access.can_enter_results(self.boss, self.cup))

    def test_archived_not_listed(self):
        Competition.objects.filter(pk=self.cup.pk).update(archived=True)
        self.assertEqual(list(access.competitions(self.noxt, KICKER)), [self.league])
        self.assertEqual(len(access.competitions(self.noxt, KICKER, include_archived=True)), 2)


class CurrentCompetitionTests(Fixtures, TestCase):
    def request(self, user, session=None):
        request = RequestFactory().get("/")
        request.user = user
        request.session = dict(session or {})
        return request

    def test_default_is_own_competition(self):
        self.assertEqual(current_competition(self.request(self.anna), KICKER), self.league)
        self.assertEqual(current_competition(self.request(self.boss), KICKER), self.league)  # first one
        self.assertIsNone(current_competition(self.request(self.ilka), KICKER))

    def test_switch(self):
        request = self.request(self.anna)
        self.assertTrue(switch_competition(request, self.cup))
        self.assertEqual(current_competition(self.request(self.anna, request.session), KICKER), self.cup)
        foreign = Competition.objects.create(organization=self.family, app=BUZZINGA, name="Familienquiz")
        self.assertFalse(switch_competition(self.request(self.anna), foreign))

    def test_switch_view(self):
        self.client.force_login(self.anna)
        response = self.client.post(reverse("organizations:switch-competition"),
                                    {"competition": self.cup.pk, "next": "/kicker/"})
        self.assertRedirects(response, "/kicker/", fetch_redirect_response=False)
        foreign = Competition.objects.create(organization=self.family, app=BUZZINGA, name="Familienquiz")
        self.assertEqual(self.client.post(reverse("organizations:switch-competition"),
                                          {"competition": foreign.pk}).status_code, 404)


class ManagePageTests(Fixtures, TestCase):
    def test_only_org_admins(self):
        self.client.force_login(self.anna)
        self.assertEqual(self.client.get(reverse("organizations:manage")).status_code, 404)
        self.client.force_login(self.boss)
        response = self.client.get(reverse("organizations:manage"))
        self.assertContains(response, "Liga")
        self.assertContains(response, "Mittagsquiz")
        self.assertNotContains(response, "ilka")

    def test_create_and_edit(self):
        self.client.force_login(self.boss)
        response = self.client.post(reverse("organizations:competition-new"), {
            "name": "Feierabendliga", "app": KICKER, "kind": "league", "join_policy": "admin", "description": "",
            "participants": [self.anna.pk, self.boss.pk]})
        self.assertRedirects(response, reverse("organizations:manage"))
        competition = Competition.objects.get(name="Feierabendliga")
        self.assertEqual(competition.organization, self.noxt)
        self.assertEqual(set(access.participants_of(competition)), {self.anna, self.boss})
        self.client.post(reverse("organizations:competition-edit", args=[competition.pk]), {
            "name": "Feierabendliga", "description": "dienstags", "archived": "on", "join_policy": "open",
            "participants": [self.ben.pk]})
        competition.refresh_from_db()
        self.assertTrue(competition.archived)
        self.assertEqual(competition.app, KICKER)  # cannot change
        self.assertEqual(set(access.participants_of(competition)), {self.ben})

    def test_rejects_foreign_people_and_duplicates(self):
        self.client.force_login(self.boss)
        response = self.client.post(reverse("organizations:competition-new"), {
            "name": "Liga", "app": KICKER, "participants": [self.ilka.pk]})
        self.assertEqual(response.status_code, 200)
        self.assertIn("participants", response.context["form"].errors)
        self.assertIn("name", response.context["form"].errors)

    def test_only_enabled_apps(self):
        self.client.force_login(self.boss)
        OrgApp.objects.filter(organization=self.noxt, app=KICKER).update(enabled=False)
        form = self.client.get(reverse("organizations:competition-new")).context["form"]
        self.assertEqual([key for key, _ in form.fields["app"].choices], [BUZZINGA])

    def test_competition_of_other_org_is_404(self):
        foreign = Competition.objects.create(organization=self.family, app=BUZZINGA, name="Familienquiz")
        self.client.force_login(self.boss)
        self.assertEqual(self.client.get(reverse("organizations:competition-edit", args=[foreign.pk])).status_code,
                         404)


class HookTests(TestCase):
    def test_links_skip_unknown_urls(self):
        register_admin_link("kicker", "Saisons", "organizations:manage")
        register_admin_link("kicker", "Gibt es nicht", "nope:nope")
        self.assertEqual(admin_links("kicker"), [("Saisons", reverse("organizations:manage"))])


class LayoutTests(Fixtures, TestCase):
    """The organisation pages bring their own neutral layout (no app's navigation)."""

    def test_neutral_header(self):
        self.client.force_login(self.boss)
        page = self.client.get(reverse("organizations:manage"))
        self.assertContains(page, 'class="org-header"')
        self.assertContains(page, "organizations/organizations.css")
        self.assertContains(page, 'id="nav-manage"')
        self.assertContains(page, 'href="/"')  # back to the start page
        self.client.force_login(self.anna)
        page = self.client.get(reverse("organizations:home"))
        self.assertContains(page, 'id="nav-competitions"')
        self.assertNotContains(page, 'id="nav-manage"')

    def test_organisation_colour(self):
        Organization.objects.filter(pk=self.noxt.pk).update(primary_color="#1d4ed8")
        self.client.force_login(self.anna)
        self.assertContains(self.client.get(reverse("organizations:home")), "--org-color: #1d4ed8")
