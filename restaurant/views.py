from datetime import datetime

from django.db import models
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import InventoryItem, MenuItem, Order, Reservation, Table
from .serializers import (
    InventoryItemSerializer,
    InventoryUpdateSerializer,
    MenuItemDetailSerializer,
    MenuItemListSerializer,
    OrderCreateSerializer,
    OrderSerializer,
    OrderStatusUpdateSerializer,
    ReservationCreateSerializer,
    ReservationSerializer,
    TableAvailabilityQuerySerializer,
    TableSerializer,
    UserRegistrationSerializer,
)
from .services import OrderService, ReportingService, TableAvailabilityService


class RegisterUserView(generics.CreateAPIView):
    serializer_class = UserRegistrationSerializer
    permission_classes = [permissions.AllowAny]


class MenuListView(generics.ListAPIView):
    queryset = MenuItem.objects.filter(is_available=True).select_related("category")
    serializer_class = MenuItemListSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        qs = super().get_queryset()
        category = self.request.query_params.get("category")
        if category:
            qs = qs.filter(category__name__iexact=category)
        return qs


class MenuDetailView(generics.RetrieveAPIView):
    queryset = MenuItem.objects.select_related("category").prefetch_related(
        "ingredients__inventory_item"
    )
    serializer_class = MenuItemDetailSerializer
    permission_classes = [permissions.AllowAny]


class TableListView(generics.ListAPIView):
    queryset = Table.objects.all()
    serializer_class = TableSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        qs = super().get_queryset()
        status_filter = self.request.query_params.get("status")
        min_capacity = self.request.query_params.get("min_capacity")
        if status_filter:
            qs = qs.filter(status=status_filter)
        if min_capacity:
            qs = qs.filter(capacity__gte=int(min_capacity))
        return qs


class TableDetailView(generics.RetrieveAPIView):
    queryset = Table.objects.all()
    serializer_class = TableSerializer
    permission_classes = [permissions.AllowAny]


class TableAvailabilityView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        serializer = TableAvailabilityQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        tables = TableAvailabilityService.find_available_tables(
            data["reservation_time"],
            data["duration_minutes"],
            data["party_size"],
        )
        return Response(TableSerializer(tables, many=True).data)


class ReservationListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        qs = Reservation.objects.select_related("table").order_by("reservation_time")
        date_str = self.request.query_params.get("date")
        if date_str:
            try:
                date = datetime.strptime(date_str, "%Y-%m-%d").date()
                qs = qs.filter(reservation_time__date=date)
            except ValueError:
                pass
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ReservationCreateSerializer
        return ReservationSerializer


class ReservationDetailView(generics.RetrieveUpdateAPIView):
    queryset = Reservation.objects.select_related("table")
    serializer_class = ReservationSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


class ReservationCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        reservation = get_object_or_404(Reservation, pk=pk)
        if reservation.status == Reservation.Status.CANCELLED:
            return Response(
                {"detail": "Reservation is already cancelled."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reservation.status = Reservation.Status.CANCELLED
        reservation.save(update_fields=["status", "updated_at"])

        if not reservation.table.reservations.filter(
            status__in=[
                Reservation.Status.PENDING,
                Reservation.Status.CONFIRMED,
                Reservation.Status.SEATED,
            ]
        ).exists():
            reservation.table.status = Table.Status.AVAILABLE
            reservation.table.save(update_fields=["status"])

        return Response(ReservationSerializer(reservation).data)


class InventoryListView(generics.ListAPIView):
    queryset = InventoryItem.objects.all()
    serializer_class = InventoryItemSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("low_stock") == "true":
            qs = qs.filter(quantity__lte=models.F("reorder_level"))
        return qs


class InventoryDetailView(generics.RetrieveUpdateAPIView):
    queryset = InventoryItem.objects.all()
    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return InventoryUpdateSerializer
        return InventoryItemSerializer


class OrderListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        qs = Order.objects.select_related("table").prefetch_related("items__menu_item")
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs

    def get_serializer_class(self):
        if self.request.method == "POST":
            return OrderCreateSerializer
        return OrderSerializer


class OrderDetailView(generics.RetrieveAPIView):
    queryset = Order.objects.select_related("table").prefetch_related("items__menu_item")
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


class OrderStatusUpdateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, pk):
        order = get_object_or_404(Order, pk=pk)
        serializer = OrderStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            order = OrderService.update_status(order, serializer.validated_data["status"])
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(OrderSerializer(order).data)


class DailySalesReportView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        date_str = request.query_params.get("date")
        date = None
        if date_str:
            try:
                date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except ValueError:
                return Response(
                    {"detail": "Invalid date format. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return Response(ReportingService.daily_sales(date))


class StockAlertsReportView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        alerts = ReportingService.stock_alerts()
        return Response({"count": len(alerts), "alerts": alerts})
