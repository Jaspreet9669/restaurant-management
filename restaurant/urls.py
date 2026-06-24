from django.urls import path
from rest_framework.authtoken.views import obtain_auth_token

from . import views

urlpatterns = [
    path("auth/register/", views.RegisterUserView.as_view(), name="auth-register"),
    path("auth/login/", obtain_auth_token, name="auth-login"),
    path("menu/", views.MenuListView.as_view(), name="menu-list"),
    path("menu/<int:pk>/", views.MenuDetailView.as_view(), name="menu-detail"),
    path("tables/", views.TableListView.as_view(), name="table-list"),
    path("tables/<int:pk>/", views.TableDetailView.as_view(), name="table-detail"),
    path("tables/availability/", views.TableAvailabilityView.as_view(), name="table-availability"),
    path("reservations/", views.ReservationListCreateView.as_view(), name="reservation-list"),
    path("reservations/<int:pk>/", views.ReservationDetailView.as_view(), name="reservation-detail"),
    path("reservations/<int:pk>/cancel/", views.ReservationCancelView.as_view(), name="reservation-cancel"),
    path("inventory/", views.InventoryListView.as_view(), name="inventory-list"),
    path("inventory/<int:pk>/", views.InventoryDetailView.as_view(), name="inventory-detail"),
    path("orders/", views.OrderListCreateView.as_view(), name="order-list"),
    path("orders/<int:pk>/", views.OrderDetailView.as_view(), name="order-detail"),
    path("orders/<int:pk>/status/", views.OrderStatusUpdateView.as_view(), name="order-status"),
    path("reports/daily-sales/", views.DailySalesReportView.as_view(), name="report-daily-sales"),
    path("reports/stock-alerts/", views.StockAlertsReportView.as_view(), name="report-stock-alerts"),
]
