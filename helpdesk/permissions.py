from rest_framework.permissions import BasePermission, SAFE_METHODS

def is_admin(user):
    return bool(user and user.is_authenticated and (user.is_superuser or user.role == "ADMIN"))

def can_access_ticket(user, ticket):
    if not user or not user.is_authenticated:
        return False
    if is_admin(user):
        return True
    if user.role == "CUSTOMER":
        return ticket.customer_id == user.id
    if user.role == "AGENT":
        return ticket.assigned_agent_id == user.id
    return False

class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return is_admin(request.user)

class IsAdminOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or is_admin(request.user)
