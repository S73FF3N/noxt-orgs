import datetime

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from organizations import access, invitations
from organizations.current import SESSION_KEY as ORG_KEY
from organizations.models import BUZZINGA, KICKER, Competition, Invitation, Membership, Organization


class Fixtures:
    @classmethod
    def setUpTestData(cls):
        cls.noxt = Organization.objects.get(slug="noxt")
        cls.family = Organization.objects.create(name="Familie", slug="familie")
        cls.boss = User.objects.create_user("boss", email="boss@noxt.de", password="pw", first_name="Steffen")
        cls.anna = User.objects.create_user("anna", email="anna@noxt.de", password="pw")
        cls.ilka = User.objects.create_user("ilka", email="ilka@example.org", password="pw")
        Membership.objects.create(user=cls.boss, organization=cls.noxt, role=Membership.ADMIN)
        Membership.objects.create(user=cls.anna, organization=cls.noxt)
        Membership.objects.create(user=cls.ilka, organization=cls.family)
        cls.league = Competition.objects.create(organization=cls.noxt, app=KICKER, name="Liga")
        cls.quiz = Competition.objects.create(organization=cls.noxt, app=BUZZINGA, name="Mittagsquiz")


class ServiceTests(Fixtures, TestCase):
    def test_token_only_hashed_and_single_use(self):
        invitation, token = invitations.invite(self.noxt, " Ilka@Example.org ", self.boss, [self.league])
        self.assertEqual(invitation.email, "ilka@example.org")
        self.assertNotIn(token, invitation.token_hash)
        self.assertEqual(invitations.find(token), invitation)
        invitations.accept(invitation, self.ilka)
        self.assertTrue(access.is_member(self.ilka, self.noxt))
        self.assertTrue(access.is_participant(self.ilka, self.league))
        self.assertFalse(access.is_participant(self.ilka, self.quiz))
        self.assertFalse(access.is_org_admin(self.ilka, self.noxt))
        with self.assertRaises(invitations.InvitationError):
            invitations.accept(invitation, self.ilka)

    def test_new_invitation_replaces_the_open_one(self):
        first, first_token = invitations.invite(self.noxt, "neu@example.org", self.boss)
        second, _ = invitations.invite(self.noxt, "neu@example.org", self.boss)
        first.refresh_from_db()
        self.assertEqual(first.status, Invitation.REVOKED)
        self.assertEqual(second.status, Invitation.OPEN)

    def test_expiry_and_renew(self):
        invitation, token = invitations.invite(self.noxt, "neu@example.org", self.boss)
        Invitation.objects.filter(pk=invitation.pk).update(expires_at=timezone.now() - datetime.timedelta(minutes=1))
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, Invitation.EXPIRED)
        new_token = invitations.renew(invitation)
        self.assertIsNone(invitations.find(token))
        self.assertEqual(invitations.find(new_token).status, Invitation.OPEN)

    def test_rejoining_reactivates(self):
        invitations.remove_member(self.noxt, self.anna, self.boss)
        self.assertFalse(access.is_member(self.anna, self.noxt))
        invitation, _ = invitations.invite(self.noxt, "anna@noxt.de", self.boss)
        invitations.accept(invitation, self.anna)
        self.assertTrue(access.is_member(self.anna, self.noxt))
        self.assertEqual(Membership.objects.filter(user=self.anna, organization=self.noxt).count(), 1)

    def test_remove_rules(self):
        with self.assertRaises(invitations.InvitationError):
            invitations.remove_member(self.noxt, self.boss, self.boss)  # oneself
        other_admin = User.objects.create_user("chef")
        Membership.objects.create(user=other_admin, organization=self.noxt, role=Membership.ADMIN)
        with self.assertRaises(invitations.InvitationError):
            invitations.remove_member(self.noxt, other_admin, self.boss)  # admins: site admin only

    def test_existing_account(self):
        self.assertEqual(invitations.existing_account("ANNA@noxt.de"), self.anna)
        self.assertIsNone(invitations.existing_account("neu@example.org"))


class AdminPageTests(Fixtures, TestCase):
    def setUp(self):
        self.client.force_login(self.boss)

    def test_invite_sends_mail_and_shows_links(self):
        response = self.client.post(reverse("organizations:invite"), {
            "emails": "neu@example.org, ilka@example.org\nanna@noxt.de", "competitions": [self.league.pk]})
        self.assertEqual(response.status_code, 200)
        rows = {row["email"]: row for row in response.context["rows"]}
        self.assertEqual(rows["anna@noxt.de"]["skipped"], "ist schon Mitglied")
        self.assertTrue(rows["neu@example.org"]["sent"])
        self.assertTrue(rows["ilka@example.org"]["has_account"])
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["ilka@example.org", "neu@example.org"])
        self.assertIn(rows["neu@example.org"]["link"], mail.outbox[-1].body + mail.outbox[0].body)
        self.assertIn("„noxt!“", mail.outbox[0].subject)

    def test_invalid_address(self):
        response = self.client.post(reverse("organizations:invite"), {"emails": "keine-adresse"})
        self.assertIn("emails", response.context["form"].errors)
        self.assertFalse(Invitation.objects.exists())

    def test_only_admins(self):
        self.client.force_login(self.anna)
        self.assertEqual(self.client.get(reverse("organizations:invite")).status_code, 404)

    def test_manage_lists_members_and_open_invitations(self):
        invitations.invite(self.noxt, "neu@example.org", self.boss)
        response = self.client.get(reverse("organizations:manage"))
        self.assertContains(response, "neu@example.org")
        self.assertContains(response, reverse("organizations:member-remove", args=[self.anna.pk]))
        self.assertNotContains(response, reverse("organizations:member-remove", args=[self.boss.pk]))
        self.assertNotContains(response, "ilka")

    def test_revoke_and_renew(self):
        invitation, _ = invitations.invite(self.noxt, "neu@example.org", self.boss)
        response = self.client.post(reverse("organizations:invitation-action", args=[invitation.pk]),
                                    {"action": "renew"})
        self.assertEqual(len(response.context["rows"]), 1)
        self.client.post(reverse("organizations:invitation-action", args=[invitation.pk]), {"action": "revoke"})
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, Invitation.REVOKED)

    def test_invitation_of_other_org_is_404(self):
        foreign, _ = invitations.invite(self.family, "x@example.org", self.ilka)
        response = self.client.post(reverse("organizations:invitation-action", args=[foreign.pk]),
                                    {"action": "revoke"})
        self.assertEqual(response.status_code, 404)

    def test_remove_member(self):
        self.client.post(reverse("organizations:member-remove", args=[self.anna.pk]))
        self.assertFalse(access.is_member(self.anna, self.noxt))
        self.assertEqual(self.client.post(reverse("organizations:member-remove", args=[self.ilka.pk])).status_code,
                         404)


class InvitationPageTests(Fixtures, TestCase):
    def test_anonymous_sees_login_and_is_remembered(self):
        invitation, token = invitations.invite(self.noxt, "neu@example.org", self.boss, [self.quiz])
        url = reverse("organizations:invitation", args=[token])
        response = self.client.get(url)
        self.assertContains(response, "„noxt!“")
        self.assertContains(response, "Mittagsquiz")
        self.assertContains(response, f"next={url}".replace("/", "%2F"))
        self.assertEqual(self.client.session[invitations.SESSION_KEY], token)

    def test_accept_after_sign_in(self):
        invitation, token = invitations.invite(self.noxt, "ilka@example.org", self.boss, [self.league])
        self.client.force_login(self.ilka)
        response = self.client.post(reverse("organizations:invitation", args=[token]), {"action": "accept"})
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertTrue(access.is_participant(self.ilka, self.league))
        self.assertEqual(self.client.session[ORG_KEY], "noxt")  # now working in the new organisation
        invitation.refresh_from_db()
        self.assertEqual(invitation.accepted_by, self.ilka)
        self.assertContains(self.client.get(reverse("organizations:invitation", args=[token])), "angenommen")

    def test_decline(self):
        invitation, token = invitations.invite(self.noxt, "ilka@example.org", self.boss)
        self.client.force_login(self.ilka)
        self.client.post(reverse("organizations:invitation", args=[token]), {"action": "decline"})
        self.assertFalse(access.is_member(self.ilka, self.noxt))

    def test_unknown_or_revoked(self):
        self.assertEqual(self.client.get(reverse("organizations:invitation", args=["quatsch"])).status_code, 404)
        invitation, token = invitations.invite(self.noxt, "neu@example.org", self.boss)
        invitations.revoke(invitation)
        response = self.client.get(reverse("organizations:invitation", args=[token]))
        self.assertContains(response, "widerrufen")
        self.assertNotIn(invitations.SESSION_KEY, self.client.session)
        self.assertIsNone(invitations.pending(self.client))  # (any object with .session works)
