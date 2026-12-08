import django_filters
from .models import Ticket

class TicketFilter(django_filters.FilterSet):
    start_date = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    end_date = django_filters.DateFilter(field_name="created_at", lookup_expr="date__lte")
    overdue = django_filters.BooleanFilter(method="filter_overdue")
    class Meta:
        model = Ticket
        fields = ["status", "priority", "category", "assigned_agent"]
    def filter_overdue(self, queryset, name, value):
        from django.utils import timezone
        if not value:
            return queryset
        now = timezone.now()
        return queryset.filter(
            resolution_deadline__lt=now
        ).exclude(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]) | queryset.filter(
            first_response_deadline__lt=now, first_response_at__isnull=True
        )

from rest_framework.pagination import PageNumberPagination

class TicketPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
