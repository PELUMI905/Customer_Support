import django.contrib.auth.models
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def create_default_slas(apps, schema_editor):
    SLA = apps.get_model("helpdesk", "SLAConfiguration")
    defaults = {"LOW": (24, 72), "MEDIUM": (12, 48), "HIGH": (4, 24), "URGENT": (1, 8)}
    for priority, (response, resolution) in defaults.items():
        SLA.objects.get_or_create(priority=priority, defaults={"first_response_hours": response, "resolution_hours": resolution})


class Migration(migrations.Migration):
    initial = True
    dependencies = [("auth", "0012_alter_user_first_name_max_length")]
    operations = [
        migrations.CreateModel(name="User", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("password", models.CharField(max_length=128, verbose_name="password")),
            ("last_login", models.DateTimeField(blank=True, null=True, verbose_name="last login")),
            ("is_superuser", models.BooleanField(default=False, help_text="Designates that this user has all permissions without explicitly assigning them.", verbose_name="superuser status")),
            ("username", models.CharField(error_messages={"unique": "A user with that username already exists."}, help_text="Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only.", max_length=150, unique=True, validators=[django.contrib.auth.validators.UnicodeUsernameValidator()], verbose_name="username")),
            ("first_name", models.CharField(blank=True, max_length=150, verbose_name="first name")),
            ("last_name", models.CharField(blank=True, max_length=150, verbose_name="last name")),
            ("email", models.EmailField(blank=True, max_length=254, verbose_name="email address")),
            ("is_staff", models.BooleanField(default=False, help_text="Designates whether the user can log into this admin site.", verbose_name="staff status")),
            ("is_active", models.BooleanField(default=True, help_text="Designates whether this user should be treated as active. Unselect this instead of deleting accounts.", verbose_name="active")),
            ("date_joined", models.DateTimeField(default=django.utils.timezone.now, verbose_name="date joined")),
            ("role", models.CharField(choices=[("ADMIN", "Administrator"), ("AGENT", "Support Agent"), ("CUSTOMER", "Customer")], default="CUSTOMER", max_length=12)),
            ("groups", models.ManyToManyField(blank=True, help_text="The groups this user belongs to. A user will get all permissions granted to each of their groups.", related_name="user_set", related_query_name="user", to="auth.group", verbose_name="groups")),
            ("user_permissions", models.ManyToManyField(blank=True, help_text="Specific permissions for this user.", related_name="user_set", related_query_name="user", to="auth.permission", verbose_name="user permissions")),
        ], options={"abstract": False}, managers=[("objects", django.contrib.auth.models.UserManager())]),
        migrations.CreateModel(name="Category", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=100, unique=True)), ("description", models.TextField(blank=True)),
            ("is_active", models.BooleanField(default=True)), ("date_created", models.DateTimeField(auto_now_add=True)),
        ]),
        migrations.CreateModel(name="SLAConfiguration", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("priority", models.CharField(choices=[("LOW", "Low"), ("MEDIUM", "Medium"), ("HIGH", "High"), ("URGENT", "Urgent")], max_length=10, unique=True)),
            ("first_response_hours", models.PositiveIntegerField()), ("resolution_hours", models.PositiveIntegerField()),
        ]),
        migrations.CreateModel(name="Ticket", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("ticket_reference", models.CharField(editable=False, max_length=32, unique=True)),
            ("subject", models.CharField(max_length=200)), ("description", models.TextField()),
            ("priority", models.CharField(choices=[("LOW", "Low"), ("MEDIUM", "Medium"), ("HIGH", "High"), ("URGENT", "Urgent")], default="MEDIUM", max_length=10)),
            ("status", models.CharField(choices=[("OPEN", "Open"), ("ASSIGNED", "Assigned"), ("IN_PROGRESS", "In Progress"), ("WAITING_FOR_CUSTOMER", "Waiting for Customer"), ("RESOLVED", "Resolved"), ("CLOSED", "Closed")], default="OPEN", max_length=24)),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("resolved_at", models.DateTimeField(blank=True, null=True)), ("closed_at", models.DateTimeField(blank=True, null=True)),
            ("first_response_at", models.DateTimeField(blank=True, null=True)), ("first_response_deadline", models.DateTimeField(blank=True, null=True)),
            ("resolution_deadline", models.DateTimeField(blank=True, null=True)),
            ("assigned_agent", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="assigned_tickets", to=settings.AUTH_USER_MODEL)),
            ("category", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="tickets", to="helpdesk.category")),
            ("customer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="customer_tickets", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="Comment", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("message", models.TextField()), ("is_internal", models.BooleanField(default=False)),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("author", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="ticket_comments", to=settings.AUTH_USER_MODEL)),
            ("ticket", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="comments", to="helpdesk.ticket")),
        ], options={"ordering": ["created_at"]}),
        migrations.CreateModel(name="AuditLog", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("action", models.CharField(max_length=50)), ("old_value", models.TextField(blank=True)), ("new_value", models.TextField(blank=True)),
            ("description", models.TextField(blank=True)), ("timestamp", models.DateTimeField(auto_now_add=True)),
            ("performed_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ("ticket", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="audit_logs", to="helpdesk.ticket")),
        ], options={"ordering": ["timestamp"]}),
        migrations.CreateModel(name="TicketAssignment", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("assigned_at", models.DateTimeField(auto_now_add=True)),
            ("agent", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="ticket_assignments", to=settings.AUTH_USER_MODEL)),
            ("assigned_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assignments_made", to=settings.AUTH_USER_MODEL)),
            ("ticket", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="assignments", to="helpdesk.ticket")),
        ]),
        migrations.RunPython(create_default_slas, migrations.RunPython.noop),
    ]
