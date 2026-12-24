from io import StringIO

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.db import IntegrityError
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from organizations import access
from organizations.context_processors import organizations as org_context
from organizations.current import SESSION_KEY, current_org
from organizations.members import find_user, without_organization
from organizations.models import BUZZINGA, KICKER, Membership, Organization, OrgApp


class Fixtures:
    @classmethod
    def setUpTestData(cls):
        cls.noxt = Organization.objects.get(slug="noxt")  # from the data migration
        cls.family = Organization.objects.create(name="Familie", slug="familie")
        OrgApp.objects.create(organization=cls.family, app=BUZZINGA)
        cls.anna = User.objects.create_user("anna", first_name="Anna", last_name="Albers", password="pw")
        cls.ben = User.objects.create_user("ben", first_name="Ben", password="pw")
        cls.both = User.objects.create_user("steffen", first_name="Steffen", password="pw")
        cls.loner = User.objects.create_user("loner", password="pw")
        Membership.objects.create(user=cls.anna, organization=cls.noxt, role=Membership.ADMIN)
        Membership.objects.create(user=cls.ben, organization=cls.family)
        Membership.objects.create(user=cls.both, organization=cls.noxt,
                                  joined_at=timezone.now() - timezone.timedelta(days=10))
        Membership.objects.create(user=cls.both, organization=cls.family)


class MigrationTests(TestCase):
    def test_noxt_exists_with_both_apps(self):
        noxt = Organization.objects.get(slug="noxt")
        self.assertEqual(noxt.name, "noxt!")
        self.assertTrue(noxt.has_app(KICKER))
        self.assertTrue(noxt.has_app(BUZZINGA))


class ModelTests(Fixtures, TestCase):
    def test_one_membership_per_person_and_org(self):
        with self.assertRaises(IntegrityError):
            Membership.objects.create(user=self.anna, organization=self.noxt)

    def test_one_entry_per_app(self):
        with self.assertRaises(IntegrityError):
            OrgApp.objects.create(organization=self.noxt, app=KICKER)

    def test_members_relation(self):
        self.assertEqual(set(self.family.members.all()), {self.ben, self.both})
        self.assertEqual(set(self.both.organizations.all()), {self.noxt, self.family})


class AccessTests(Fixtures, TestCase):
    def test_organizations_of(self):
        self.assertEqual(list(access.organizations_of(self.both)), [self.noxt, self.family])
        self.assertEqual(list(access.organizations_of(self.loner)), [])

    def test_left_and_inactive_do_not_count(self):
        Membership.objects.filter(user=self.both, organization=self.noxt).update(left_at=timezone.now())
        self.assertEqual(list(access.organizations_of(self.both)), [self.family])
        Organization.objects.filter(pk=self.family.pk).update(active=False)
        self.assertEqual(list(access.organizations_of(self.both)), [])
        self.assertFalse(access.is_member(self.ben, self.family))

    def test_roles(self):
        self.assertTrue(access.is_org_admin(self.anna, self.noxt))
        self.assertFalse(access.is_org_admin(self.both, self.noxt))
        self.assertTrue(access.can_manage(self.anna, self.noxt))
        self.assertFalse(access.can_manage(self.anna, self.family))
        site_admin = User.objects.create_superuser("root", password="pw")
        self.assertTrue(access.can_manage(site_admin, self.family))
        self.assertFalse(access.can_use_app(site_admin, self.family, BUZZINGA))  # not a member

    def test_members_of(self):
        self.assertEqual(set(access.members_of(self.family)), {self.ben, self.both})
        Membership.objects.filter(user=self.ben).update(left_at=timezone.now())
        self.assertEqual(set(access.members_of(self.family)), {self.both})
        self.assertEqual(list(access.members_of(None)), [])

    def test_enabled_apps(self):
        self.assertEqual(access.enabled_apps(self.noxt), {KICKER, BUZZINGA})
        self.assertEqual(access.enabled_apps(self.family), {BUZZINGA})
        self.assertEqual(access.enabled_apps(None), set())

    def test_apps(self):
        self.assertTrue(access.can_use_app(self.both, self.noxt, KICKER))
        self.assertFalse(access.can_use_app(self.both, self.family, KICKER))  # not switched on
        self.assertTrue(access.can_use_app(self.ben, self.family, BUZZINGA))
        self.assertFalse(access.can_use_app(self.ben, self.noxt, BUZZINGA))  # not a member
        OrgApp.objects.filter(organization=self.family).update(enabled=False)
        self.assertFalse(access.can_use_app(self.ben, self.family, BUZZINGA))


class CurrentOrgTests(Fixtures, TestCase):
    def request(self, user, session=None):
        request = RequestFactory().get("/")
        request.user = user
        request.session = dict(session or {})
        return request

    def test_first_joined_by_default(self):
        request = self.request(self.both)
        self.assertEqual(current_org(request), self.noxt)
        self.assertEqual(request.session[SESSION_KEY], "noxt")

    def test_session_choice(self):
        self.assertEqual(current_org(self.request(self.both, {SESSION_KEY: "familie"})), self.family)

    def test_foreign_choice_ignored(self):
        self.assertEqual(current_org(self.request(self.ben, {SESSION_KEY: "noxt"})), self.family)

    def test_none_without_org(self):
        self.assertIsNone(current_org(self.request(self.loner)))

    def test_switcher_only_with_several(self):
        self.assertEqual(org_context(self.request(self.both))["my_orgs"], [self.noxt, self.family])
        self.assertEqual(org_context(self.request(self.ben))["my_orgs"], [])

    def test_apps_of_current_org(self):
        self.assertEqual(org_context(self.request(self.ben))["org_apps"], {BUZZINGA})
        self.assertEqual(org_context(self.request(self.loner))["org_apps"], set())


class SwitchViewTests(Fixtures, TestCase):
    url = reverse("organizations:switch")

    def test_switch(self):
        self.client.force_login(self.both)
        response = self.client.post(self.url, {"organization": "familie", "next": "/quizliga/"})
        self.assertRedirects(response, "/quizliga/", fetch_redirect_response=False)
        self.assertEqual(self.client.session[SESSION_KEY], "familie")

    def test_not_a_member(self):
        self.client.force_login(self.ben)
        self.client.post(self.url, {"organization": "noxt"})
        self.assertNotEqual(self.client.session.get(SESSION_KEY), "noxt")

    def test_no_foreign_redirect(self):
        self.client.force_login(self.both)
        response = self.client.post(self.url, {"organization": "familie", "next": "https://evil.example/"})
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_post_only(self):
        self.client.force_login(self.both)
        self.assertEqual(self.client.get(self.url).status_code, 405)



class AdminTests(Fixtures, TestCase):
    def test_site_admin_only(self):
        url = reverse("admin:organizations_organization_changelist")
        staff = User.objects.create_user("staff", password="pw", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(User.objects.create_superuser("root", password="pw"))
        response = self.client.get(url)
        self.assertContains(response, "Familie")
        self.assertEqual(self.client.get(reverse("admin:organizations_organization_change",
                                                 args=[self.noxt.pk])).status_code, 200)


class FindUserTests(Fixtures, TestCase):
    def test_lookup(self):
        self.assertEqual(find_user("ANNA"), (self.anna, None))  # username
        self.assertEqual(find_user("Anna Albers"), (self.anna, None))  # full name
        self.assertEqual(find_user("nobody"), (None, "nicht gefunden"))
        User.objects.create_user("ben2", first_name="Ben")
        self.assertEqual(find_user("ben"), (self.ben, None))  # username wins
        User.objects.create_user("anna2", first_name="Hanna")
        User.objects.create_user("hanna3", first_name="Hanna")
        user, reason = find_user("Hanna")
        self.assertIsNone(user)
        self.assertIn("mehrdeutig", reason)

    def test_without_organization(self):
        self.assertEqual(list(without_organization()), [self.loner])
        Membership.objects.filter(user=self.ben).update(left_at=timezone.now())
        self.assertEqual(set(without_organization()), {self.loner, self.ben})


class CommandTests(Fixtures, TestCase):
    def run_command(self, *args):
        out = StringIO()
        call_command(*args, stdout=out)
        return out.getvalue()

    def test_create(self):
        out = self.run_command("org_create", "Familie Groß-Müller", "--apps", "buzzinga")
        org = Organization.objects.get(name="Familie Groß-Müller")
        self.assertEqual(org.slug, "familie-gross-mueller")
        self.assertTrue(org.has_app(BUZZINGA))
        self.assertFalse(org.has_app(KICKER))
        self.assertIn("angelegt", out)
        self.assertIn("gab es schon", self.run_command("org_create", "Familie Groß-Müller"))

    def test_add_as_admin_and_remove(self):
        self.run_command("org_members", "familie", "--add", "Anna", "--admin")
        self.assertTrue(access.is_org_admin(self.anna, self.family))
        self.run_command("org_members", "familie", "--remove", "anna")
        self.assertFalse(access.is_member(self.anna, self.family))
        self.assertIn("wieder aufgenommen", self.run_command("org_members", "familie", "--add", "anna"))

    def test_unknown_name_saves_nothing(self):
        with self.assertRaisesMessage(CommandError, "„nobody“: nicht gefunden"):
            self.run_command("org_members", "familie", "--add", "anna", "nobody")
        self.assertFalse(access.is_member(self.anna, self.family))

    def test_dry_run(self):
        out = self.run_command("org_members", "familie", "--add", "anna", "--dry-run")
        self.assertIn("Probelauf", out)
        self.assertFalse(access.is_member(self.anna, self.family))

    def test_rest(self):
        out = self.run_command("org_members", "noxt", "--rest")
        self.assertIn("loner", out)
        self.assertTrue(access.is_member(self.loner, self.noxt))
        self.assertFalse(access.is_member(self.ben, self.noxt))  # already in the family

    def test_list(self):
        out = self.run_command("org_members", "noxt")
        self.assertIn("anna (Admin)", out)
        self.assertIn("2 Mitglieder", out)
        self.assertIn("1 Konten gehören zu keiner Organisation", out)

    def test_unknown_org(self):
        with self.assertRaisesMessage(CommandError, "Keine Organisation „gibtsnicht“"):
            self.run_command("org_members", "gibtsnicht")
