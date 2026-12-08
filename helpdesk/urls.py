from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    RegisterView, LoginView, LogoutView, ProfileView, ChangePasswordView,
    UserListView, UserDetailView, AgentCreateView, CategoryViewSet, TicketViewSet,
    AgentListView, AgentTicketsView, AgentWorkloadView, SLAViewSet,
    AdminDashboardView, AgentDashboardView
)

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("tickets", TicketViewSet, basename="ticket")
router.register("sla", SLAViewSet, basename="sla")

urlpatterns = [
    path("auth/register/", RegisterView.as_view()),
    path("auth/login/", LoginView.as_view()),
    path("auth/logout/", LogoutView.as_view()),
    path("auth/profile/", ProfileView.as_view()),
    path("auth/change-password/", ChangePasswordView.as_view()),
    path("users/", UserListView.as_view()),
    path("users/agents/", AgentCreateView.as_view()),
    path("users/<int:pk>/", UserDetailView.as_view()),
    path("agents/", AgentListView.as_view()),
    path("agents/my-dashboard/", AgentDashboardView.as_view()),
    path("agents/<int:pk>/tickets/", AgentTicketsView.as_view()),
    path("agents/<int:pk>/workload/", AgentWorkloadView.as_view()),
    path("admin/dashboard/", AdminDashboardView.as_view()),
    path("", include(router.urls)),
]
