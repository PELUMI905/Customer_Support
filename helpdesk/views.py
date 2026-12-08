from datetime import timedelta
from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError
from .models import Category, Ticket, Comment, AuditLog, SLAConfiguration, TicketAssignment
from .serializers import (RegisterSerializer, UserSerializer, AdminUserSerializer, AgentCreateSerializer,
    ChangePasswordSerializer, CategorySerializer, TicketSerializer, CommentSerializer,
    AuditLogSerializer, SLASerializer, AssignmentSerializer)
from .permissions import IsAdmin, is_admin
from .filters import TicketFilter

User = get_user_model()


def audit(ticket, user, action, old="", new="", description=""):
    AuditLog.objects.create(ticket=ticket, performed_by=user, action=action,
                            old_value=str(old), new_value=str(new), description=description)

class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]

class LoginView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):
        user = authenticate(username=request.data.get("username"), password=request.data.get("password"))
        if not user:
            return Response({"detail": "Invalid username or password."}, status=400)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "user": UserSerializer(user).data})

class LogoutView(APIView):
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response({"detail": "Logged out successfully."})

class ProfileView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)
    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
    def put(self, request):
        return self.patch(request)

class ChangePasswordView(APIView):
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["old_password"]):
            return Response({"old_password": "Incorrect password."}, status=400)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        Token.objects.filter(user=request.user).delete()
        return Response({"detail": "Password changed. Please log in again."})

class UserListView(generics.ListAPIView):
    queryset = User.objects.all().order_by("id")
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]

class AgentCreateView(generics.CreateAPIView):
    serializer_class = AgentCreateSerializer
    permission_classes = [IsAdmin]

class UserDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = User.objects.all()
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdmin]
    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active"])

class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.annotate(ticket_count=Count("tickets")).order_by("name")
    serializer_class = CategorySerializer
    def get_permissions(self):
        return [IsAdmin()] if self.action in ["create", "update", "partial_update", "destroy"] else [IsAuthenticated()]
    def perform_destroy(self, instance):
        if instance.tickets.exists():
            raise ValidationError("A category used by tickets cannot be deleted.")
        instance.delete()

class TicketViewSet(viewsets.ModelViewSet):
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    serializer_class = TicketSerializer
    filterset_class = TicketFilter
    search_fields = ["ticket_reference", "subject"]
    ordering_fields = ["created_at", "updated_at", "priority"]
    ordering = ["-created_at"]

    def get_queryset(self):
        user = self.request.user
        qs = Ticket.objects.select_related("customer", "assigned_agent", "category")
        if is_admin(user):
            return qs
        if user.role == User.Role.AGENT:
            return qs.filter(assigned_agent=user)
        return qs.filter(customer=user)

    def create(self, request, *args, **kwargs):
        if request.user.role != User.Role.CUSTOMER:
            return Response({"detail": "Only customers can create support tickets."}, status=403)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        ticket = serializer.save(customer=self.request.user)
        audit(ticket, self.request.user, "CREATED", new=ticket.ticket_reference, description="Ticket created.")

    def update(self, request, *args, **kwargs):
        ticket = self.get_object()
        role = request.user.role
        if is_admin(request.user):
            pass
        elif role == User.Role.CUSTOMER:
            if ticket.customer_id != request.user.id or ticket.status != Ticket.Status.OPEN:
                return Response({"detail": "You can only edit your own open tickets."}, status=403)
            forbidden = set(request.data.keys()) - {"subject", "description"}
            if forbidden:
                return Response({"detail": "Customers may only update subject and description."}, status=403)
        elif role == User.Role.AGENT:
            if ticket.assigned_agent_id != request.user.id:
                return Response({"detail": "Only the assigned agent can update this ticket."}, status=403)
            forbidden = set(request.data.keys()) - {"priority"}
            if forbidden:
                return Response({"detail": "Agents may only change ticket priority here. Use workflow actions for status changes."}, status=403)
        else:
            return Response({"detail": "Not permitted."}, status=403)

        old_category, old_priority = ticket.category_id, ticket.priority
        partial = kwargs.pop("partial", False) or not is_admin(request.user)
        serializer = self.get_serializer(ticket, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            updated = serializer.save()
            if old_category != updated.category_id:
                audit(updated, request.user, "CATEGORY_CHANGED", old_category, updated.category_id)
            if old_priority != updated.priority:
                # Recalculate both targets from the original ticket creation time.
                sla = SLAConfiguration.objects.filter(priority=updated.priority).first()
                if sla:
                    updated.first_response_deadline = updated.created_at + timedelta(hours=sla.first_response_hours)
                    updated.resolution_deadline = updated.created_at + timedelta(hours=sla.resolution_hours)
                    updated.save(update_fields=["first_response_deadline", "resolution_deadline", "updated_at"])
                audit(updated, request.user, "PRIORITY_CHANGED", old_priority, updated.priority)
        return Response(self.get_serializer(updated).data)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        return self._assign(request, self.get_object())

    @action(detail=True, methods=["post"])
    def reassign(self, request, pk=None):
        return self._assign(request, self.get_object())

    def _assign(self, request, ticket):
        if not is_admin(request.user):
            return Response({"detail": "Administrator access required."}, status=403)
        ser = AssignmentSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        agent = User.objects.filter(pk=ser.validated_data["agent_id"], role=User.Role.AGENT, is_active=True).first()
        if not agent:
            return Response({"agent_id": "An active support agent is required."}, status=400)
        if ticket.status == Ticket.Status.CLOSED:
            return Response({"detail": "Closed tickets cannot be assigned or reassigned."}, status=400)
        old = ticket.assigned_agent_id
        if old == agent.id:
            return Response({"detail": "Ticket is already assigned to this agent."}, status=400)
        old_status = ticket.status
        with transaction.atomic():
            ticket.assigned_agent = agent
            if ticket.status == Ticket.Status.OPEN:
                ticket.status = Ticket.Status.ASSIGNED
            ticket.save()
            TicketAssignment.objects.create(ticket=ticket, agent=agent, assigned_by=request.user)
            audit(ticket, request.user, "REASSIGNED" if old else "ASSIGNED", old or "", agent.id)
            if old_status != ticket.status:
                audit(ticket, request.user, "STATUS_CHANGED", old_status, ticket.status, "Status changed as part of ticket assignment.")
        return Response(TicketSerializer(ticket).data)

    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        ticket = self.get_object()
        if not (is_admin(request.user) or ticket.assigned_agent_id == request.user.id):
            return Response({"detail": "Only the assigned agent or an administrator can resolve this ticket."}, status=403)
        if ticket.status != Ticket.Status.IN_PROGRESS:
            return Response({"detail": "Only in-progress tickets can be resolved."}, status=400)
        old = ticket.status
        ticket.status = Ticket.Status.RESOLVED
        ticket.resolved_at = timezone.now()
        ticket.save()
        note = str(request.data.get("resolution_note") or "").strip()
        if note:
            Comment.objects.create(ticket=ticket, author=request.user, message=note, is_internal=False)
            if request.user.role == User.Role.AGENT and ticket.first_response_at is None:
                ticket.first_response_at = timezone.now()
                ticket.save(update_fields=["first_response_at", "updated_at"])
                audit(ticket, request.user, "FIRST_RESPONSE", new=ticket.first_response_at.isoformat())
        audit(ticket, request.user, "RESOLVED", old, ticket.status)
        return Response(TicketSerializer(ticket).data)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        ticket = self.get_object()
        if not (is_admin(request.user) or ticket.customer_id == request.user.id):
            return Response({"detail": "Not permitted."}, status=403)
        if ticket.status != Ticket.Status.RESOLVED:
            return Response({"detail": "Only resolved tickets can be closed."}, status=400)
        old = ticket.status
        ticket.status = Ticket.Status.CLOSED
        ticket.closed_at = timezone.now()
        ticket.save()
        audit(ticket, request.user, "CLOSED", old, ticket.status)
        return Response(TicketSerializer(ticket).data)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        ticket = self.get_object()
        if ticket.status == Ticket.Status.RESOLVED and ticket.customer_id == request.user.id:
            audit(ticket, request.user, "REOPEN_REQUESTED", ticket.status, ticket.status,
                  "Customer requested reopening; an agent or administrator must process the request.")
            return Response({"detail": "Reopening request recorded. A support agent or administrator must reopen the ticket.",
                             "status": ticket.status}, status=202)
        if not is_admin(request.user) and ticket.assigned_agent_id != request.user.id:
            return Response({"detail": "Only the assigned agent or administrator can reopen this ticket."}, status=403)
        if ticket.status != Ticket.Status.RESOLVED:
            if not (ticket.status == Ticket.Status.CLOSED and is_admin(request.user)):
                return Response({"detail": "Only resolved tickets can be reopened; closed tickets require an administrator."}, status=400)
        old = ticket.status
        ticket.status = Ticket.Status.OPEN if old == Ticket.Status.CLOSED else Ticket.Status.IN_PROGRESS
        ticket.resolved_at = None
        ticket.closed_at = None
        ticket.save()
        audit(ticket, request.user, "REOPENED", old, ticket.status)
        return Response(TicketSerializer(ticket).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        ticket = self.get_object()
        logs = ticket.audit_logs.select_related("performed_by")
        if not is_admin(request.user):
            logs = logs.exclude(action__in=["ASSIGNED", "REASSIGNED", "PRIORITY_CHANGED", "CATEGORY_CHANGED"])
        return Response({"ticket_reference": ticket.ticket_reference, "history": AuditLogSerializer(logs, many=True).data})

    @action(detail=True, methods=["get", "post"])
    def comments(self, request, pk=None):
        ticket = self.get_object()
        if request.method == "GET":
            qs = ticket.comments.select_related("author").all()
            if not is_admin(request.user) and request.user.role != User.Role.AGENT:
                qs = qs.filter(is_internal=False)
            return Response(CommentSerializer(qs, many=True).data)
        return self._create_comment(request, ticket, internal=False)

    @action(detail=True, methods=["post"], url_path="internal-notes")
    def internal_notes(self, request, pk=None):
        ticket = self.get_object()
        if not (is_admin(request.user) or ticket.assigned_agent_id == request.user.id):
            return Response({"detail": "Only the assigned agent or an administrator can add internal notes."}, status=403)
        return self._create_comment(request, ticket, internal=True)

    def _create_comment(self, request, ticket, internal):
        if ticket.status == Ticket.Status.CLOSED:
            return Response({"detail": "Closed tickets cannot receive comments."}, status=400)
        if internal and not (is_admin(request.user) or ticket.assigned_agent_id == request.user.id):
            return Response({"detail": "Only the assigned agent or an administrator can create internal notes."}, status=403)
        if request.user.role == User.Role.AGENT and ticket.assigned_agent_id != request.user.id and not is_admin(request.user):
            return Response({"detail": "Not permitted."}, status=403)
        serializer = CommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = serializer.save(ticket=ticket, author=request.user, is_internal=internal)
        if not internal and request.user.role == User.Role.AGENT and ticket.first_response_at is None:
            ticket.first_response_at = timezone.now()
            ticket.save(update_fields=["first_response_at", "updated_at"])
            audit(ticket, request.user, "FIRST_RESPONSE", new=ticket.first_response_at.isoformat())
        return Response(CommentSerializer(comment).data, status=201)

    @action(detail=True, methods=["get"])
    def sla(self, request, pk=None):
        ticket = self.get_object()
        if ticket.first_response_at and ticket.first_response_deadline:
            response_met = ticket.first_response_at <= ticket.first_response_deadline
        else:
            response_met = False if ticket.response_overdue else None
        if ticket.resolved_at and ticket.resolution_deadline:
            resolution_met = ticket.resolved_at <= ticket.resolution_deadline
        else:
            resolution_met = False if ticket.resolution_overdue else None
        return Response({"first_response_deadline": ticket.first_response_deadline,
            "first_response_at": ticket.first_response_at, "resolution_deadline": ticket.resolution_deadline,
            "response_overdue": ticket.response_overdue, "resolution_overdue": ticket.resolution_overdue,
            "response_sla_met": response_met, "resolution_sla_met": resolution_met})

    @action(detail=True, methods=["post"], url_path="change-status")
    def change_status(self, request, pk=None):
        ticket = self.get_object()
        new = request.data.get("status")
        allowed = {"OPEN": ["ASSIGNED", "IN_PROGRESS"], "ASSIGNED": ["IN_PROGRESS"],
            "IN_PROGRESS": ["WAITING_FOR_CUSTOMER", "RESOLVED"],
            "WAITING_FOR_CUSTOMER": ["IN_PROGRESS"], "RESOLVED": ["CLOSED", "IN_PROGRESS"]}
        if not (is_admin(request.user) or ticket.assigned_agent_id == request.user.id):
            return Response({"detail": "Only the assigned agent or administrator can change operational status."}, status=403)
        if new not in allowed.get(ticket.status, []):
            return Response({"detail": f"Invalid status transition from {ticket.status} to {new}."}, status=400)
        if new == Ticket.Status.ASSIGNED and ticket.assigned_agent_id is None:
            return Response({"detail": "Assign the ticket to an agent before setting ASSIGNED status."}, status=400)
        old = ticket.status
        ticket.status = new
        if new == Ticket.Status.RESOLVED:
            ticket.resolved_at = timezone.now()
        elif new == Ticket.Status.IN_PROGRESS:
            ticket.resolved_at = None
        if new == Ticket.Status.CLOSED:
            ticket.closed_at = timezone.now()
        ticket.save()
        audit(ticket, request.user, "STATUS_CHANGED", old, new)
        return Response(TicketSerializer(ticket).data)

class AgentListView(generics.ListAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    queryset = User.objects.filter(role=User.Role.AGENT, is_active=True).order_by("id")

class AgentTicketsView(generics.ListAPIView):
    serializer_class = TicketSerializer
    permission_classes = [IsAuthenticated]
    def get_queryset(self):
        agent_id = self.kwargs["pk"]
        if not is_admin(self.request.user) and (self.request.user.role != User.Role.AGENT or self.request.user.id != int(agent_id)):
            return Ticket.objects.none()
        return Ticket.objects.filter(assigned_agent_id=agent_id).select_related("customer", "assigned_agent", "category")

class AgentWorkloadView(APIView):
    def get(self, request, pk):
        if not is_admin(request.user) and (request.user.role != User.Role.AGENT or request.user.id != int(pk)):
            return Response({"detail": "Not permitted."}, status=403)
        if not User.objects.filter(pk=pk, role=User.Role.AGENT).exists():
            return Response({"detail": "Support agent not found."}, status=404)
        qs = Ticket.objects.filter(assigned_agent_id=pk)
        return Response({"agent_id": int(pk), "assigned_tickets": qs.count(),
                         "active_tickets": qs.exclude(status__in=["RESOLVED", "CLOSED"]).count()})

class SLAViewSet(viewsets.ModelViewSet):
    queryset = SLAConfiguration.objects.all().order_by("priority")
    serializer_class = SLASerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    def get_permissions(self):
        return [IsAdmin()] if self.action in ["create", "partial_update"] else [IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        # Priority is unique, so POST acts as create-or-update for the four fixed priority levels.
        existing = SLAConfiguration.objects.filter(priority=request.data.get("priority")).first()
        serializer = self.get_serializer(existing, data=request.data, partial=existing is not None)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return Response(self.get_serializer(instance).data, status=status.HTTP_200_OK if existing else status.HTTP_201_CREATED)

class AdminDashboardView(APIView):
    permission_classes = [IsAdmin]
    def get(self, request):
        qs = Ticket.objects.all()
        counts = {key.lower(): qs.filter(status=key).count() for key, _ in Ticket.Status.choices}
        total = qs.count()
        overdue = sum(1 for ticket in qs if ticket.overdue)
        resolved = qs.filter(resolved_at__isnull=False)
        durations = [ticket.resolved_at - ticket.created_at for ticket in resolved]
        avg_seconds = sum(d.total_seconds() for d in durations) / len(durations) if durations else None
        response_evaluated = qs.filter(first_response_deadline__isnull=False).filter(
            Q(first_response_at__isnull=False) | Q(first_response_deadline__lt=timezone.now()))
        response_met = response_evaluated.filter(first_response_at__isnull=False,
            first_response_at__lte=F("first_response_deadline")).count()
        resolution_evaluated = qs.filter(resolution_deadline__isnull=False).filter(
            Q(resolved_at__isnull=False) | Q(resolution_deadline__lt=timezone.now()))
        resolution_met = resolution_evaluated.filter(resolved_at__isnull=False,
            resolved_at__lte=F("resolution_deadline")).count()
        sla_total = response_evaluated.count() + resolution_evaluated.count()
        sla_met = response_met + resolution_met
        return Response({"total_tickets": total, **counts, "overdue_tickets": overdue,
            "tickets_by_priority": list(qs.values("priority").annotate(count=Count("id"))),
            "tickets_by_category": list(qs.values("category__name").annotate(count=Count("id"))),
            "tickets_by_agent": list(qs.values("assigned_agent__id", "assigned_agent__username").annotate(count=Count("id"))),
            "average_resolution_seconds": avg_seconds, "sla_response_targets_evaluated": response_evaluated.count(),
            "sla_resolution_targets_evaluated": resolution_evaluated.count(),
            "sla_compliance_percentage": round(sla_met * 100 / sla_total, 2) if sla_total else None})

class AgentDashboardView(APIView):
    def get(self, request):
        if request.user.role != User.Role.AGENT and not is_admin(request.user):
            return Response({"detail": "Support agent access required."}, status=403)
        agent = request.user
        qs = Ticket.objects.filter(assigned_agent=agent)
        result = {"total_assigned_tickets": qs.count()}
        for key in Ticket.Status.values:
            result[key.lower()] = qs.filter(status=key).count()
        result["overdue_assigned_tickets"] = sum(1 for ticket in qs if ticket.overdue)
        resolved = qs.filter(resolved_at__isnull=False)
        durations = [ticket.resolved_at - ticket.created_at for ticket in resolved]
        result["average_resolution_seconds"] = sum(d.total_seconds() for d in durations) / len(durations) if durations else None
        return Response(result)
