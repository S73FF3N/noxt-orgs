"""Organisations in the Django admin: only for the site admin (superuser).

Org admins get their own pages in a later phase; here they would see every organisation.
"""

from django.contrib import admin

from .models import (AuditEntry, Competition, CompetitionMember, Invitation, InviteLink, JoinRequest, Membership,
                     Organization, OrgApp)


def _log_role(request, membership, old_role):
    from .audit import log, name

    if membership.pk and old_role != membership.role:
        log(membership.organization_id, request.user, "member.role",
            f"{name(request.user)} (Seiten-Admin) hat {name(membership.user)} zu „{membership.get_role_display()}“ gemacht")


class SiteAdminOnly:
    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    has_add_permission = has_change_permission = has_delete_permission = has_view_permission


class MembershipInline(SiteAdminOnly, admin.TabularInline):
    model = Membership
    extra = 1
    autocomplete_fields = ["user"]
    fields = ["user", "role", "joined_at", "left_at"]


class OrgAppInline(SiteAdminOnly, admin.TabularInline):
    model = OrgApp
    extra = 0
    fields = ["app", "enabled", "enabled_at"]


@admin.register(Organization)
class OrganizationAdmin(SiteAdminOnly, admin.ModelAdmin):
    list_display = ["name", "slug", "active", "member_count", "app_list", "admin_list"]
    list_filter = ["active"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [OrgAppInline, MembershipInline]
    fieldsets = [
        (None, {"fields": ["name", "slug", "active"]}),
        ("Beitritt per E-Mail-Domain", {"fields": ["join_domains", "domain_join"]}),
        ("Darstellung", {"fields": ["short_name", "logo", "primary_color", "accent_color"]}),
    ]

    def save_formset(self, request, form, formset, change):
        if formset.model is Membership:
            old = {m.pk: m.role for m in Membership.objects.filter(pk__in=[f.instance.pk for f in formset.forms
                                                                            if f.instance.pk])}
            instances = formset.save()
            for membership in instances:
                _log_role(request, membership, old.get(membership.pk, Membership.MEMBER))
            return
        formset.save()

    @admin.display(description="Mitglieder")
    def member_count(self, obj):
        return obj.memberships.filter(left_at__isnull=True).count()

    @admin.display(description="Apps")
    def app_list(self, obj):
        return ", ".join(a.get_app_display() for a in obj.apps.filter(enabled=True)) or "–"

    @admin.display(description="Admins")
    def admin_list(self, obj):
        admins = obj.memberships.filter(left_at__isnull=True, role=Membership.ADMIN).select_related("user")
        return ", ".join(m.user.username for m in admins) or "–"


@admin.register(Membership)
class MembershipAdmin(SiteAdminOnly, admin.ModelAdmin):
    list_display = ["user", "organization", "role", "joined_at", "left_at"]
    list_filter = ["organization", "role", ("left_at", admin.EmptyFieldListFilter)]
    search_fields = ["user__username", "user__first_name", "user__last_name", "user__email"]
    autocomplete_fields = ["user"]
    list_select_related = ["user", "organization"]

    def save_model(self, request, obj, form, change):
        old = Membership.objects.filter(pk=obj.pk).values_list("role", flat=True).first() if obj.pk else Membership.MEMBER
        super().save_model(request, obj, form, change)
        _log_role(request, obj, old)


class CompetitionMemberInline(SiteAdminOnly, admin.TabularInline):
    model = CompetitionMember
    extra = 1
    autocomplete_fields = ["user"]
    fields = ["user", "role", "joined_at", "left_at"]


@admin.register(Competition)
class CompetitionAdmin(SiteAdminOnly, admin.ModelAdmin):
    list_display = ["name", "organization", "app", "kind", "join_policy", "archived"]
    list_filter = ["organization", "app", "kind", "archived"]
    search_fields = ["name"]
    inlines = [CompetitionMemberInline]


@admin.register(Invitation)
class InvitationAdmin(SiteAdminOnly, admin.ModelAdmin):
    list_display = ["email", "organization", "status_label", "invited_by", "created_at", "expires_at", "accepted_by"]
    list_filter = ["organization"]
    search_fields = ["email"]
    readonly_fields = ["token_hash", "accepted_by", "accepted_at"]


@admin.register(InviteLink)
class InviteLinkAdmin(SiteAdminOnly, admin.ModelAdmin):
    list_display = ["organization", "status_label", "uses", "max_uses", "expires_at", "created_by"]
    list_filter = ["organization"]
    readonly_fields = ["token", "uses"]


@admin.register(JoinRequest)
class JoinRequestAdmin(SiteAdminOnly, admin.ModelAdmin):
    list_display = ["user", "organization", "competition", "created_at", "approved", "decided_by"]
    list_filter = ["organization", "approved"]


@admin.register(AuditEntry)
class AuditEntryAdmin(SiteAdminOnly, admin.ModelAdmin):
    list_display = ["created_at", "organization", "actor", "text"]
    list_filter = ["organization", "action"]
    search_fields = ["text"]

    def has_change_permission(self, request, obj=None):
        return False

    has_add_permission = has_delete_permission = has_change_permission
