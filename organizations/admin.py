"""Organisations in the Django admin: only for the site admin (superuser).

Org admins get their own pages in a later phase; here they would see every organisation.
"""

from django.contrib import admin

from .models import Competition, CompetitionMember, Invitation, Membership, Organization, OrgApp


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


class CompetitionMemberInline(SiteAdminOnly, admin.TabularInline):
    model = CompetitionMember
    extra = 1
    autocomplete_fields = ["user"]
    fields = ["user", "joined_at", "left_at"]


@admin.register(Competition)
class CompetitionAdmin(SiteAdminOnly, admin.ModelAdmin):
    list_display = ["name", "organization", "app", "archived"]
    list_filter = ["organization", "app", "archived"]
    search_fields = ["name"]
    inlines = [CompetitionMemberInline]


@admin.register(Invitation)
class InvitationAdmin(SiteAdminOnly, admin.ModelAdmin):
    list_display = ["email", "organization", "status_label", "invited_by", "created_at", "expires_at", "accepted_by"]
    list_filter = ["organization"]
    search_fields = ["email"]
    readonly_fields = ["token_hash", "accepted_by", "accepted_at"]
