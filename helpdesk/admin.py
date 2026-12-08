from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, Category, Ticket, Comment, AuditLog, SLAConfiguration, TicketAssignment

@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("Help Desk Role", {"fields": ("role",)}),)
    list_display = ("username", "email", "role", "is_active", "is_staff")

admin.site.register(Category)
admin.site.register(Ticket)
admin.site.register(Comment)
admin.site.register(SLAConfiguration)

@admin.register(AuditLog)
class ReadOnlyAuditLogAdmin(admin.ModelAdmin):
    list_display = ("ticket", "action", "performed_by", "timestamp")
    readonly_fields = ("ticket", "performed_by", "action", "old_value", "new_value", "description", "timestamp")
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TicketAssignment)
class ReadOnlyTicketAssignmentAdmin(admin.ModelAdmin):
    list_display = ("ticket", "agent", "assigned_by", "assigned_at")
    readonly_fields = ("ticket", "agent", "assigned_by", "assigned_at")
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False
