"""Share links, joining by e-mail domain, competition join policies, leads, branding, audit log."""

import io
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from organizations import access, invitations, joining
from organizations.models import (BUZZINGA, KICKER, AuditEntry, Competition, CompetitionMember, JoinRequest,
                                  Membership, Organization)


class Fixtures:
    @classmethod
    def setUpTestData(cls):
        cls.noxt = Organization.objects.get(slug="noxt")
        cls.boss = User.objects.create_user("boss", password="pw", first_name="Steffen")
        cls.anna = User.objects.create_user("anna", password="pw")
        cls.ben = User.objects.create_user("ben", password="pw")
        cls.outsider = User.objects.create_user("lena", email="lena@noxt.de", password="pw")
        Membership.objects.create(user=cls.boss, organization=cls.noxt, role=Membership.ADMIN)
        Membership.objects.create(user=cls.anna, organization=cls.noxt)
        Membership.objects.create(user=cls.ben, organization=cls.noxt)
        cls.open_quiz = Competition.objects.create(organization=cls.noxt, app=BUZZINGA, name="Offen",
                                                   join_policy=Competition.JOIN_OPEN)
        cls.asked = Competition.objects.create(organization=cls.noxt, app=KICKER, name="Liga",
                                               join_policy=Competition.JOIN_REQUEST)
        cls.closed = Competition.objects.create(organization=cls.noxt, app=KICKER, name="Pokal")


class ShareLinkTests(Fixtures, TestCase):
    def test_join_counts_new_members_until_the_limit(self):
        link = invitations.create_link(self.noxt, self.boss, days=3, max_uses=1, competitions=[self.open_quiz])
        self.client.force_login(self.outsider)
        url = reverse("organizations:join-link", args=[link.token])
        self.assertContains(self.client.get(url), "beitreten")
        self.client.post(url)
        self.assertTrue(access.is_member(self.outsider, self.noxt))
        self.assertTrue(access.is_participant(self.outsider, self.open_quiz))
        link.refresh_from_db()
        self.assertEqual((link.uses, link.status_label), (1, "ausgeschöpft"))
        newcomer = User.objects.create_user("neu", password="pw")
        self.client.force_login(newcomer)
        self.client.post(url)
        self.assertFalse(access.is_member(newcomer, self.noxt))
        self.assertTrue(AuditEntry.objects.filter(action="link.joined").exists())

    def test_anonymous_is_remembered_for_sign_up(self):
        link = invitations.create_link(self.noxt, self.boss)
        response = self.client.get(reverse("organizations:join-link", args=[link.token]))
        self.assertContains(response, "Anmelden")
        request = mock.Mock(session=self.client.session)
        self.assertEqual(invitations.pending(request), link)

    def test_admin_creates_and_revokes(self):
        self.client.force_login(self.boss)
        self.client.post(reverse("organizations:link-create"), {"days": 7, "max_uses": "", "competitions": []})
        link = self.noxt.invite_links.get()
        self.assertIsNone(link.max_uses)
        self.assertContains(self.client.get(reverse("organizations:manage")), link.token)
        self.client.post(reverse("organizations:link-revoke", args=[link.pk]))
        link.refresh_from_db()
        self.assertEqual(link.status_label, "widerrufen")
        self.client.force_login(self.anna)
        self.assertEqual(self.client.post(reverse("organizations:link-create"), {"days": 7}).status_code, 404)


class DomainJoinTests(Fixtures, TestCase):
    def sign_in(self, user, emails):
        with mock.patch.object(joining, "verified_emails", lambda u: set(emails)):
            self.client.force_login(user)

    def test_auto_join(self):
        Organization.objects.filter(pk=self.noxt.pk).update(join_domains="noxt.de, noxt.com",
                                                            domain_join=Organization.DOMAIN_AUTO)
        self.sign_in(self.outsider, ["lena@noxt.de"])
        self.assertTrue(access.is_member(self.outsider, self.noxt))

    def test_request_then_admin_decides(self):
        Organization.objects.filter(pk=self.noxt.pk).update(join_domains="noxt.de",
                                                            domain_join=Organization.DOMAIN_REQUEST)
        self.sign_in(self.outsider, ["lena@noxt.de"])
        self.assertFalse(access.is_member(self.outsider, self.noxt))
        request = JoinRequest.objects.get(user=self.outsider)
        self.assertContains(self.client.get(reverse("organizations:home"), follow=True), "liegt bei den Admins",
                            status_code=403)
        self.client.force_login(self.boss)
        self.assertContains(self.client.get(reverse("organizations:manage")), "E-Mail-Domain")
        self.client.post(reverse("organizations:decide-request", args=[request.pk]), {"action": "approve"})
        self.assertTrue(access.is_member(self.outsider, self.noxt))

    def test_unconfirmed_other_domain_or_former_member(self):
        Organization.objects.filter(pk=self.noxt.pk).update(join_domains="noxt.de",
                                                            domain_join=Organization.DOMAIN_AUTO)
        self.sign_in(self.outsider, ["lena@example.org"])
        self.assertFalse(access.is_member(self.outsider, self.noxt))
        Membership.objects.filter(user=self.anna).update(left_at="2026-01-01T00:00:00Z")
        self.sign_in(self.anna, ["anna@noxt.de"])
        self.assertFalse(access.is_member(self.anna, self.noxt))  # left: only an invitation brings her back


class CompetitionJoinTests(Fixtures, TestCase):
    def test_open_request_and_closed(self):
        self.client.force_login(self.anna)
        page = self.client.get(reverse("organizations:home"))
        self.assertContains(page, "Teilnehmen")
        self.assertContains(page, "Anfragen")
        self.client.post(reverse("organizations:competition-membership", args=[self.open_quiz.pk]), {"action": "join"})
        self.assertTrue(access.is_participant(self.anna, self.open_quiz))
        self.client.post(reverse("organizations:competition-membership", args=[self.asked.pk]), {"action": "join"})
        self.assertFalse(access.is_participant(self.anna, self.asked))
        self.assertTrue(JoinRequest.objects.filter(competition=self.asked, user=self.anna).exists())
        with self.assertRaises(joining.JoinError):
            joining.ask_to_join(self.anna, self.closed)
        self.client.post(reverse("organizations:competition-membership", args=[self.open_quiz.pk]), {"action": "leave"})
        self.assertFalse(access.is_participant(self.anna, self.open_quiz))


class LeadTests(Fixtures, TestCase):
    def setUp(self):
        access.set_participants(self.asked, [self.anna, self.ben])
        joining.set_leads(self.asked, [self.anna])

    def test_lead_rights(self):
        self.assertTrue(joining.can_lead(self.anna, self.asked))
        self.assertFalse(joining.can_lead(self.ben, self.asked))
        self.assertFalse(joining.can_lead(self.anna, self.closed))
        self.assertTrue(joining.can_lead(self.boss, self.closed))  # org admin
        self.assertEqual(list(joining.led_competitions(self.anna, self.noxt)), [self.asked])

    def test_lead_decides_requests_and_participants(self):
        dirk = User.objects.create_user("dirk", password="pw")
        Membership.objects.create(user=dirk, organization=self.noxt)
        request = JoinRequest.objects.create(organization=self.noxt, competition=self.asked, user=dirk)
        self.client.force_login(self.anna)
        page = self.client.get(reverse("organizations:lead", args=[self.asked.pk]))
        self.assertContains(page, "dirk")
        self.client.post(reverse("organizations:decide-request", args=[request.pk]), {"action": "approve"})
        self.assertTrue(access.is_participant(dirk, self.asked))
        response = self.client.post(reverse("organizations:lead", args=[self.asked.pk]), {"participants": [self.ben.pk]})
        self.assertContains(response, "Die Leitung bleibt Teilnehmer")
        self.client.post(reverse("organizations:lead", args=[self.asked.pk]),
                         {"participants": [self.anna.pk, self.ben.pk]})
        self.assertFalse(access.is_participant(dirk, self.asked))
        self.client.force_login(self.ben)
        self.assertEqual(self.client.get(reverse("organizations:lead", args=[self.asked.pk])).status_code, 404)

    def test_admin_sets_leads_who_take_part(self):
        self.client.force_login(self.boss)
        response = self.client.post(reverse("organizations:competition-edit", args=[self.asked.pk]), {
            "name": "Liga", "description": "", "join_policy": "request",
            "participants": [self.anna.pk], "leads": [self.ben.pk]})
        self.assertIn("leads", response.context["form"].errors)
        self.client.post(reverse("organizations:competition-edit", args=[self.asked.pk]), {
            "name": "Liga", "description": "", "join_policy": "request",
            "participants": [self.anna.pk, self.ben.pk], "leads": [self.ben.pk]})
        self.assertEqual(list(joining.leads_of(self.asked)), [self.ben])
        self.assertEqual(CompetitionMember.objects.get(competition=self.asked, user=self.anna).role,
                         CompetitionMember.PARTICIPANT)

    def test_tournaments_only_in_the_kickerliga(self):
        self.client.force_login(self.boss)
        response = self.client.post(reverse("organizations:competition-new"), {
            "name": "Quizturnier", "app": BUZZINGA, "kind": "tournament", "join_policy": "admin"})
        self.assertIn("kind", response.context["form"].errors)
        self.client.post(reverse("organizations:competition-new"), {
            "name": "Sommerturnier", "app": KICKER, "kind": "tournament", "join_policy": "open"})
        self.assertEqual(Competition.objects.get(name="Sommerturnier").kind, Competition.TOURNAMENT)


class BrandingAndAuditTests(Fixtures, TestCase):
    def test_branding(self):
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (4, 4), "#22c55e").save(buffer, "PNG")
        self.client.force_login(self.boss)
        response = self.client.post(reverse("organizations:branding"), {
            "short_name": "noxt!", "primary_color": "#22c55e", "accent_color": "",
            "logo": SimpleUploadedFile("logo.png", buffer.getvalue(), content_type="image/png")})
        self.assertRedirects(response, reverse("organizations:manage"))
        org = Organization.objects.get(pk=self.noxt.pk)
        self.assertEqual((org.short_name, org.primary_color), ("noxt!", "#22c55e"))
        self.assertTrue(org.logo.name.startswith("organizations/"))
        response = self.client.post(reverse("organizations:branding"), {"short_name": "x", "primary_color": "grün"})
        self.assertIn("primary_color", response.context["form"].errors)

    def test_audit_log(self):
        self.client.force_login(self.boss)
        self.client.post(reverse("organizations:invite"), {"emails": "neu@example.org"})
        self.client.post(reverse("organizations:member-remove", args=[self.ben.pk]))
        texts = list(AuditEntry.objects.values_list("text", flat=True))
        self.assertTrue(any("neu@example.org eingeladen" in t for t in texts))
        self.assertTrue(any("ben entfernt" in t for t in texts))
        self.assertContains(self.client.get(reverse("organizations:audit")), "eingeladen")
        self.client.force_login(self.anna)
        self.assertEqual(self.client.get(reverse("organizations:audit")).status_code, 404)
