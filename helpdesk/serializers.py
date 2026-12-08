from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from .models import Category, Ticket, Comment, AuditLog, SLAConfiguration

User = get_user_model()

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "role", "is_active"]
        read_only_fields = ["id", "username", "role", "is_active"]

class AdminUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "role", "is_active"]
        read_only_fields = ["id", "username"]

    def validate_role(self, value):
        if value not in User.Role.values:
            raise serializers.ValidationError("Invalid user role.")
        return value

class RegisterSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(read_only=True)
    password = serializers.CharField(write_only=True, validators=[validate_password])
    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "password"]
        read_only_fields = ["id"]
    def create(self, validated_data):
        return User.objects.create_user(**validated_data, role=User.Role.CUSTOMER)

class AgentCreateSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(read_only=True)
    password = serializers.CharField(write_only=True, validators=[validate_password])
    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "password"]
        read_only_fields = ["id"]
    def create(self, validated_data):
        return User.objects.create_user(**validated_data, role=User.Role.AGENT)

class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, validators=[validate_password])

class CategorySerializer(serializers.ModelSerializer):
    ticket_count = serializers.IntegerField(read_only=True)
    class Meta:
        model = Category
        fields = ["id", "name", "description", "is_active", "date_created", "ticket_count"]
        read_only_fields = ["id", "date_created", "ticket_count"]

class TicketSerializer(serializers.ModelSerializer):
    customer = UserSerializer(read_only=True)
    assigned_agent = UserSerializer(read_only=True)
    overdue = serializers.BooleanField(read_only=True)
    class Meta:
        model = Ticket
        fields = ["id", "ticket_reference", "customer", "assigned_agent", "category", "subject",
                  "description", "priority", "status", "created_at", "updated_at", "resolved_at",
                  "closed_at", "first_response_at", "first_response_deadline", "resolution_deadline", "overdue"]
        read_only_fields = ["id", "ticket_reference", "customer", "assigned_agent", "status", "created_at",
                            "updated_at", "resolved_at", "closed_at", "first_response_at",
                            "first_response_deadline", "resolution_deadline"]
    def validate_category(self, value):
        if not value.is_active and (self.instance is None or self.instance.category_id != value.id):
            raise serializers.ValidationError("Inactive categories cannot be used for new or changed tickets.")
        return value

class CommentSerializer(serializers.ModelSerializer):
    author = UserSerializer(read_only=True)
    class Meta:
        model = Comment
        fields = ["id", "ticket", "author", "message", "is_internal", "created_at", "updated_at"]
        read_only_fields = ["id", "ticket", "author", "is_internal", "created_at", "updated_at"]
    def validate_message(self, value):
        if not value.strip():
            raise serializers.ValidationError("Comment cannot be empty.")
        return value.strip()

class AuditLogSerializer(serializers.ModelSerializer):
    performed_by = serializers.StringRelatedField()
    class Meta:
        model = AuditLog
        fields = ["id", "action", "performed_by", "old_value", "new_value", "description", "timestamp"]

class SLASerializer(serializers.ModelSerializer):
    class Meta:
        model = SLAConfiguration
        fields = ["id", "priority", "first_response_hours", "resolution_hours"]

    def validate_first_response_hours(self, value):
        if value <= 0:
            raise serializers.ValidationError("Must be greater than zero.")
        return value

    def validate_resolution_hours(self, value):
        if value <= 0:
            raise serializers.ValidationError("Must be greater than zero.")
        return value

class AssignmentSerializer(serializers.Serializer):
    agent_id = serializers.IntegerField(min_value=1)

