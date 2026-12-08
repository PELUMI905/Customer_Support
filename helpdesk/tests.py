from datetime import timedelta
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from .models import User, Category, Ticket, Comment, SLAConfiguration, AuditLog

class HelpDeskAPITests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user("customer1", password="StrongPass123!", role="CUSTOMER")
        self.agent = User.objects.create_user("agent1", password="StrongPass123!", role="AGENT")
        self.admin = User.objects.create_user("admin1", password="StrongPass123!", role="ADMIN")
        self.category = Category.objects.create(name="Technical Support")
        for p, response, resolution in [("LOW",24,72),("MEDIUM",12,48),("HIGH",4,24),("URGENT",1,8)]:
            SLAConfiguration.objects.get_or_create(priority=p, defaults={"first_response_hours": response, "resolution_hours": resolution})
        self.client.force_authenticate(self.customer)

    def test_customer_can_create_ticket_and_is_owner(self):
        response = self.client.post("/api/tickets/", {
            "subject": "Login problem", "description": "Cannot log in",
            "category": self.category.id, "priority": "HIGH"
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        ticket = Ticket.objects.get()
        self.assertEqual(ticket.customer, self.customer)
        self.assertTrue(ticket.ticket_reference.startswith("TKT-"))

    def test_customer_cannot_view_other_customer_ticket(self):
        other = User.objects.create_user("other", password="StrongPass123!")
        ticket = Ticket.objects.create(customer=other, category=self.category, subject="Private", description="Private")
        response = self.client.get(f"/api/tickets/{ticket.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_customer_cannot_create_internal_note(self):
        ticket = Ticket.objects.create(customer=self.customer, category=self.category, subject="Test", description="Test")
        response = self.client.post(f"/api/tickets/{ticket.id}/internal-notes/", {"message":"Private note"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_customer_cannot_access_internal_comment(self):
        ticket = Ticket.objects.create(customer=self.customer, category=self.category, subject="Test", description="Test")
        Comment.objects.create(ticket=ticket, author=self.agent, message="Internal", is_internal=True)
        response = self.client.get(f"/api/tickets/{ticket.id}/comments/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    def test_empty_comment_rejected(self):
        ticket = Ticket.objects.create(customer=self.customer, category=self.category, subject="Test", description="Test")
        response = self.client.post(f"/api/tickets/{ticket.id}/comments/", {"message":"   "}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_agent_first_response_recorded_once(self):
        ticket = Ticket.objects.create(customer=self.customer, assigned_agent=self.agent, category=self.category,
                                       subject="Test", description="Test", status="IN_PROGRESS")
        self.client.force_authenticate(self.agent)
        self.client.post(f"/api/tickets/{ticket.id}/comments/", {"message":"First reply"}, format="json")
        ticket.refresh_from_db()
        first = ticket.first_response_at
        self.client.post(f"/api/tickets/{ticket.id}/comments/", {"message":"Second reply"}, format="json")
        ticket.refresh_from_db()
        self.assertEqual(ticket.first_response_at, first)

    def test_assignment_creates_audit_log(self):
        ticket = Ticket.objects.create(customer=self.customer, category=self.category, subject="Test", description="Test")
        self.client.force_authenticate(self.admin)
        response = self.client.post(f"/api/tickets/{ticket.id}/assign/", {"agent_id": self.agent.id}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(AuditLog.objects.filter(ticket=ticket, action="ASSIGNED").exists())
        self.assertTrue(AuditLog.objects.filter(ticket=ticket, action="STATUS_CHANGED", old_value="OPEN", new_value="ASSIGNED").exists())

    def test_invalid_transition_rejected(self):
        ticket = Ticket.objects.create(customer=self.customer, category=self.category, subject="Test", description="Test")
        self.client.force_authenticate(self.agent)
        response = self.client.post(f"/api/tickets/{ticket.id}/change-status/", {"status":"CLOSED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

class ExtendedHelpDeskTests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user("cust2", password="StrongPass123!", role="CUSTOMER")
        self.other_customer = User.objects.create_user("cust3", password="StrongPass123!", role="CUSTOMER")
        self.agent = User.objects.create_user("agent2", password="StrongPass123!", role="AGENT")
        self.inactive_agent = User.objects.create_user("agent3", password="StrongPass123!", role="AGENT", is_active=False)
        self.admin = User.objects.create_user("admin2", password="StrongPass123!", role="ADMIN", is_staff=True)
        self.category = Category.objects.create(name="Billing")
        for p, response, resolution in [("LOW",24,72),("MEDIUM",12,48),("HIGH",4,24),("URGENT",1,8)]:
            SLAConfiguration.objects.get_or_create(priority=p, defaults={"first_response_hours":response,"resolution_hours":resolution})

    def make_ticket(self, **kwargs):
        values = dict(customer=self.customer, category=self.category, subject="Test ticket", description="Details")
        values.update(kwargs)
        return Ticket.objects.create(**values)

    def test_profile_can_be_updated_without_changing_role(self):
        self.client.force_authenticate(self.customer)
        response = self.client.patch("/api/auth/profile/", {"first_name":"Pelumi", "role":"ADMIN"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.first_name, "Pelumi")
        self.assertEqual(self.customer.role, "CUSTOMER")

    def test_admin_can_list_and_update_users(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get("/api/users/").status_code, 200)
        response = self.client.patch(f"/api/users/{self.customer.id}/", {"first_name":"Updated"}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_customer_cannot_list_users(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get("/api/users/").status_code, 403)

    def test_customer_cannot_change_ticket_priority_or_category(self):
        ticket = self.make_ticket()
        self.client.force_authenticate(self.customer)
        response = self.client.patch(f"/api/tickets/{ticket.id}/", {"priority":"URGENT"}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_agent_can_change_priority_on_assigned_ticket_and_sla_recalculates(self):
        ticket = self.make_ticket(assigned_agent=self.agent, status="IN_PROGRESS")
        self.client.force_authenticate(self.agent)
        response = self.client.patch(f"/api/tickets/{ticket.id}/", {"priority":"URGENT"}, format="json")
        self.assertEqual(response.status_code, 200)
        ticket.refresh_from_db()
        self.assertEqual(ticket.priority, "URGENT")
        self.assertAlmostEqual((ticket.resolution_deadline - ticket.created_at).total_seconds(), timedelta(hours=8).total_seconds(), delta=1)

    def test_inactive_agent_cannot_be_assigned(self):
        ticket = self.make_ticket()
        self.client.force_authenticate(self.admin)
        response = self.client.post(f"/api/tickets/{ticket.id}/assign/", {"agent_id":self.inactive_agent.id}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_customer_reopen_is_request_not_direct_status_change(self):
        ticket = self.make_ticket(status="RESOLVED", resolved_at=timezone.now())
        self.client.force_authenticate(self.customer)
        response = self.client.post(f"/api/tickets/{ticket.id}/reopen/")
        self.assertEqual(response.status_code, 202)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "RESOLVED")
        self.assertTrue(AuditLog.objects.filter(ticket=ticket, action="REOPEN_REQUESTED").exists())

    def test_agent_cannot_access_other_agents_ticket(self):
        other_agent = User.objects.create_user("agent4", password="StrongPass123!", role="AGENT")
        ticket = self.make_ticket(assigned_agent=other_agent)
        self.client.force_authenticate(self.agent)
        self.assertEqual(self.client.get(f"/api/tickets/{ticket.id}/").status_code, 404)

    def test_category_cannot_be_deleted_when_in_use(self):
        self.make_ticket()
        self.client.force_authenticate(self.admin)
        response = self.client.delete(f"/api/categories/{self.category.id}/")
        self.assertEqual(response.status_code, 400)

    def test_page_size_query_parameter_is_supported(self):
        for n in range(3):
            self.make_ticket(subject=f"Ticket {n}")
        self.client.force_authenticate(self.customer)
        response = self.client.get("/api/tickets/?page_size=2")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 2)
    def test_sla_post_updates_existing_priority_configuration(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post("/api/sla/", {"priority":"LOW", "first_response_hours":18, "resolution_hours":54}, format="json")
        self.assertEqual(response.status_code, 200)
        config = SLAConfiguration.objects.get(priority="LOW")
        self.assertEqual(config.first_response_hours, 18)
        self.assertEqual(config.resolution_hours, 54)

    def test_customer_cannot_update_another_users_ticket(self):
        ticket = self.make_ticket(customer=self.other_customer)
        self.client.force_authenticate(self.customer)
        response = self.client.patch(f"/api/tickets/{ticket.id}/", {"subject":"Hijack"}, format="json")
        self.assertEqual(response.status_code, 404)
    def test_customer_reply_does_not_count_as_agent_first_response(self):
        ticket = self.make_ticket(assigned_agent=self.agent)
        self.client.force_authenticate(self.customer)
        self.client.post(f"/api/tickets/{ticket.id}/comments/", {"message":"Any update?"}, format="json")
        ticket.refresh_from_db()
        self.assertIsNone(ticket.first_response_at)

    def test_internal_note_does_not_count_as_first_response(self):
        ticket = self.make_ticket(assigned_agent=self.agent)
        self.client.force_authenticate(self.agent)
        self.client.post(f"/api/tickets/{ticket.id}/internal-notes/", {"message":"Investigate account"}, format="json")
        ticket.refresh_from_db()
        self.assertIsNone(ticket.first_response_at)

    def test_agent_cannot_create_customer_ticket(self):
        self.client.force_authenticate(self.agent)
        response = self.client.post("/api/tickets/", {"subject":"Test", "description":"Test", "category":self.category.id}, format="json")
        self.assertEqual(response.status_code, 403)
    def test_ticket_delete_is_not_exposed(self):
        ticket = self.make_ticket()
        self.client.force_authenticate(self.admin)
        response = self.client.delete(f"/api/tickets/{ticket.id}/")
        self.assertEqual(response.status_code, 405)
    def test_admin_can_create_and_update_category(self):
        self.client.force_authenticate(self.admin)
        created = self.client.post("/api/categories/", {"name":"Product Enquiries", "description":"Questions"}, format="json")
        self.assertEqual(created.status_code, 201)
        category_id = created.data["id"]
        updated = self.client.patch(f"/api/categories/{category_id}/", {"description":"Product questions"}, format="json")
        self.assertEqual(updated.status_code, 200)

    def test_duplicate_category_name_is_rejected(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post("/api/categories/", {"name":"Billing"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_inactive_category_cannot_be_used_for_new_ticket(self):
        self.category.is_active = False
        self.category.save(update_fields=["is_active"])
        self.client.force_authenticate(self.customer)
        response = self.client.post("/api/tickets/", {"subject":"Test", "description":"Test", "category":self.category.id}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_customer_cannot_change_ticket_status_directly(self):
        ticket = self.make_ticket()
        self.client.force_authenticate(self.customer)
        response = self.client.patch(f"/api/tickets/{ticket.id}/", {"status":"RESOLVED"}, format="json")
        self.assertEqual(response.status_code, 403)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, "OPEN")

    def test_valid_status_transition_is_audited(self):
        ticket = self.make_ticket(assigned_agent=self.agent, status="ASSIGNED")
        self.client.force_authenticate(self.agent)
        response = self.client.post(f"/api/tickets/{ticket.id}/change-status/", {"status":"IN_PROGRESS"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(ticket=ticket, action="STATUS_CHANGED", old_value="ASSIGNED", new_value="IN_PROGRESS").exists())

    def test_closed_ticket_rejects_comments(self):
        ticket = self.make_ticket(status="CLOSED", closed_at=timezone.now())
        self.client.force_authenticate(self.customer)
        response = self.client.post(f"/api/tickets/{ticket.id}/comments/", {"message":"New reply"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_sla_deadlines_use_priority_targets(self):
        ticket = self.make_ticket(priority="URGENT")
        self.assertAlmostEqual((ticket.first_response_deadline-ticket.created_at).total_seconds(), timedelta(hours=1).total_seconds(), delta=1)
        self.assertAlmostEqual((ticket.resolution_deadline-ticket.created_at).total_seconds(), timedelta(hours=8).total_seconds(), delta=1)

    def test_admin_dashboard_returns_database_statistics(self):
        self.make_ticket()
        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/admin/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_tickets"], 1)
        self.assertEqual(response.data["open"], 1)

    def test_agent_dashboard_returns_assigned_ticket_statistics(self):
        self.make_ticket(assigned_agent=self.agent, status="IN_PROGRESS")
        self.client.force_authenticate(self.agent)
        response = self.client.get("/api/agents/my-dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_assigned_tickets"], 1)
        self.assertEqual(response.data["in_progress"], 1)

    def test_only_admin_can_create_support_agents(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post("/api/users/agents/", {"username":"newagent", "password":"Agent#Secure2026Pass!"}, format="json")
        self.assertEqual(response.status_code, 403)

