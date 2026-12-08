# Help Desk & Customer Support Ticketing System

Backend-only REST API built with Python, Django, Django REST Framework and SQLite.

## Included functionality
- Customer, support-agent and administrator roles.
- Token authentication, profile management and password changes.
- Category and ticket management.
- Ticket assignment and reassignment with assignment history.
- Customer/agent conversations and private internal notes.
- Controlled status changes, resolution, closure and reopening.
- Priority-based calendar-hour SLA deadlines and first agent response tracking.
- Immutable-by-API audit history.
- Admin and agent dashboards.
- Search, filtering, ordering and pagination.
- Automated API tests and an importable Postman collection.

## 1. Requirements
- Python 3.10 or newer
- pip
- Postman
- Git

## 2. Installation (Windows PowerShell)
```powershell
cd helpdesk_ticketing_system
py -m venv venv
.\venv\Scripts\Activate.ps1
py -m pip install --upgrade pip
py -m pip install -r requirements.txt
py manage.py migrate
py manage.py createsuperuser
py manage.py runserver
```
The API base URL is `http://127.0.0.1:8000/api/`.

When creating the initial superuser, set the role to `ADMIN` after creation using Django shell:
```powershell
py manage.py shell
```
```python
from helpdesk.models import User
u = User.objects.get(username="YOUR_SUPERUSER")
u.role = "ADMIN"
u.save()
```

## 3. Configure default SLA targets
Run:
```powershell
py manage.py shell
```
```python
from helpdesk.models import SLAConfiguration
targets = {
    "LOW": (24, 72), "MEDIUM": (12, 48),
    "HIGH": (4, 24), "URGENT": (1, 8),
}
for priority, (response, resolution) in targets.items():
    SLAConfiguration.objects.update_or_create(
        priority=priority,
        defaults={"first_response_hours": response, "resolution_hours": resolution}
    )
```

## 4. Authentication
Register a customer:
`POST /api/auth/register/`
```json
{"username":"customer1","email":"customer@example.com","first_name":"Jane","last_name":"Doe","password":"StrongPass123!"}
```
Login:
`POST /api/auth/login/`
```json
{"username":"customer1","password":"StrongPass123!"}
```
Copy the returned token into Postman:
`Authorization: Token YOUR_TOKEN`

## 5. Main endpoints
| Method | Endpoint | Access / purpose |
|---|---|---|
| POST | `/api/auth/register/` | Public customer registration |
| POST | `/api/auth/login/` | Login and obtain token |
| POST | `/api/auth/logout/` | Invalidate current token |
| GET/PATCH/PUT | `/api/auth/profile/` | Current profile |
| POST | `/api/auth/change-password/` | Change password |
| GET | `/api/users/` | Admin: list users |
| POST | `/api/users/agents/` | Admin: create agent |
| GET/PUT/PATCH/DELETE | `/api/users/{id}/` | Admin: retrieve/update/deactivate |
| GET/POST | `/api/categories/` | List; admin creates |
| GET/PUT/PATCH/DELETE | `/api/categories/{id}/` | Retrieve; admin modifies |
| GET/POST | `/api/tickets/` | Accessible tickets; customers create |
| GET/PUT/PATCH | `/api/tickets/{id}/` | Retrieve/update permitted fields; ticket deletion is disabled |
| POST | `/api/tickets/{id}/assign/` | Admin assignment |
| POST | `/api/tickets/{id}/reassign/` | Admin reassignment |
| POST | `/api/tickets/{id}/resolve/` | Assigned agent/admin |
| POST | `/api/tickets/{id}/close/` | Customer owner/admin after resolution |
| POST | `/api/tickets/{id}/reopen/` | Eligible customer/admin |
| POST | `/api/tickets/{id}/change-status/` | Assigned agent/admin |
| GET | `/api/tickets/{id}/history/` | Permission-filtered history |
| GET/POST | `/api/tickets/{id}/comments/` | Visible conversation |
| POST | `/api/tickets/{id}/internal-notes/` | Assigned agent/admin only |
| GET | `/api/tickets/{id}/sla/` | SLA details |
| GET | `/api/agents/` | List active agents |
| GET | `/api/agents/{id}/tickets/` | Agent tickets |
| GET | `/api/agents/{id}/workload/` | Agent workload |
| GET | `/api/agents/my-dashboard/` | Agent dashboard |
| GET | `/api/sla/` | View SLA settings |
| POST/PATCH | `/api/sla/`, `/api/sla/{id}/` | Admin SLA configuration |
| GET | `/api/admin/dashboard/` | Admin dashboard |

## 6. Ticket filters
Examples:
- `/api/tickets/?search=TKT-2026`
- `/api/tickets/?status=IN_PROGRESS`
- `/api/tickets/?priority=URGENT`
- `/api/tickets/?category=1`
- `/api/tickets/?assigned_agent=2`
- `/api/tickets/?start_date=2026-11-01&end_date=2026-11-30`
- `/api/tickets/?overdue=true`
- `/api/tickets/?ordering=-created_at`
- `/api/tickets/?page=2`

## 7. Database relationships
- User has customer tickets, assigned tickets, comments, and audit activity.
- Category has many tickets; a category referenced by a ticket is protected from deletion.
- Ticket belongs to one customer and one category, and can optionally be assigned to one agent.
- Ticket has many comments, audit records and assignment-history records.
- SLA configuration defines response and resolution targets by priority.

## 8. Run tests
```powershell
py manage.py test helpdesk
```

## 9. GitHub
```powershell
git init
git add .
git commit -m "Build Help Desk Ticketing REST API"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/helpdesk-ticketing-system.git
git push -u origin main
```

## Important implementation notes
- Role assignment is not exposed in customer registration or profile update.
- The API does not expose create/update/delete operations for audit records.
- Customer querysets are restricted to their own tickets; agent querysets are restricted to assigned tickets.
- Internal notes are excluded from customer conversation responses.
- SLA targets use calendar hours and are applied when a ticket is created. If an SLA row is missing at ticket creation, the corresponding deadlines remain empty; configure all four priorities first.
- This is an educational development baseline. Before production deployment, move secrets to environment variables, set `DEBUG=False`, configure allowed hosts, add throttling and logging, and review deployment security.

## Development workflow
The source is organized to cover the assignment's Day 1–10 work in a single project package. The initial migration and default SLA records are included. Run migrations, create an administrator and support agents, then test endpoints with the supplied Postman collection.

## 10. Complete Postman collection
Import both `postman/Help_Desk_Ticketing_API.postman_collection.json` and `postman/Help_Desk_Ticketing_Environment.postman_environment.json` into Postman, then select **Help Desk Local Environment**. Update the admin username/password to match the superuser you created. Set or confirm these variables:

| Variable | Example |
|---|---|
| `base_url` | `http://127.0.0.1:8000/api` |
| `customer_username` / `customer_password` | Credentials of a registered customer |
| `admin_username` / `admin_password` | Credentials of an administrator |
| `agent_username` / `agent_password` | Credentials of a support agent |

The collection includes requests for registration, customer/admin/agent login, profile retrieval and update, password change, logout, listing/updating/deactivating users, agent creation, category list/create/retrieve/update/delete, ticket list/create/retrieve/update, search and all filters, assignment/reassignment, workflow actions, comments, internal notes, ticket history, agent workload, SLA configuration, ticket SLA, and dashboards. The login requests save the matching customer/admin/agent token and also set the generic `token` variable.

The login requests save the returned role-specific token and update the generic token. IDs such as `category_id`, `ticket_id`, `agent_id`, `user_id`, `sla_id`, and `unused_category_id` can be filled from API responses or saved by collection scripts. The optional security and cleanup folder should be run manually after the main API tests.

## 11. Database setup
The repository now includes the initial migration and seeds the four default priority SLA configurations. `POST /api/sla/` creates a missing priority configuration or updates the existing configuration for that priority (because the four priority values are unique). For a fresh database run:

```powershell
py manage.py migrate
py manage.py createsuperuser
py manage.py runserver
```

The Django superuser is treated as an administrator by the API even if its `role` field remains `CUSTOMER`. For the admin user list and role display, you can set its role to `ADMIN` from Django shell.

## 12. Important update permissions
- Customers can update only the subject and description of their own OPEN tickets.
- Customers cannot change priority, category, assigned agent, or status.
- Assigned agents can update priority for their own assigned tickets; priority changes recalculate SLA deadlines and are audited.
- Administrators can update ticket content, category, and priority. Assignment and status changes use their dedicated endpoints.
- A customer reopening a RESOLVED ticket creates a `REOPEN_REQUESTED` audit event. An assigned agent or administrator must perform the actual reopening. Only administrators can reopen CLOSED tickets.
- Ticket list pagination supports `page` and `page_size` (maximum 100).
#   C u s t o m e r _ S u p p o r t  
 