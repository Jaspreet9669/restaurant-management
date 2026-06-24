from datetime import datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Count, F, Sum
from django.utils import timezone

from .models import InventoryItem, Order, OrderItem, Reservation, Table


class TableAvailabilityService:
    ACTIVE_RESERVATION_STATUSES = [
        Reservation.Status.PENDING,
        Reservation.Status.CONFIRMED,
        Reservation.Status.SEATED,
    ]

    @classmethod
    def reservations_overlap(cls, start_a, end_a, start_b, end_b):
        return start_a < end_b and start_b < end_a

    @classmethod
    def get_table_reservations_in_window(cls, table, start_time, end_time, exclude_pk=None):
        qs = Reservation.objects.filter(
            table=table,
            status__in=cls.ACTIVE_RESERVATION_STATUSES,
        )
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)

        overlapping = []
        for reservation in qs:
            res_end = reservation.reservation_time + timedelta(minutes=reservation.duration_minutes)
            if cls.reservations_overlap(start_time, end_time, reservation.reservation_time, res_end):
                overlapping.append(reservation)
        return overlapping

    @classmethod
    def is_table_available(cls, table, start_time, duration_minutes, party_size, exclude_reservation_pk=None):
        if table.status == Table.Status.MAINTENANCE:
            return False, "Table is under maintenance."

        if party_size > table.capacity:
            return False, f"Party size exceeds table capacity of {table.capacity}."

        end_time = start_time + timedelta(minutes=duration_minutes)
        conflicts = cls.get_table_reservations_in_window(
            table, start_time, end_time, exclude_pk=exclude_reservation_pk
        )
        if conflicts:
            return False, "Table has a conflicting reservation in this time slot."

        if table.status == Table.Status.OCCUPIED:
            active_orders = Order.objects.filter(
                table=table,
                status__in=[
                    Order.Status.PENDING,
                    Order.Status.PREPARING,
                    Order.Status.READY,
                    Order.Status.SERVED,
                ],
            )
            if active_orders.exists():
                return False, "Table is currently occupied by an active order."

        return True, None

    @classmethod
    def find_available_tables(cls, start_time, duration_minutes, party_size):
        candidates = Table.objects.filter(
            capacity__gte=party_size,
        ).exclude(status=Table.Status.MAINTENANCE)

        available = []
        for table in candidates:
            ok, _ = cls.is_table_available(table, start_time, duration_minutes, party_size)
            if ok:
                available.append(table)
        return available


class InventoryService:
    @classmethod
    def check_stock_for_order_items(cls, order_items_data):
        shortages = []
        required = {}

        for item_data in order_items_data:
            menu_item = item_data["menu_item"]
            qty = item_data["quantity"]
            for ingredient in menu_item.ingredients.select_related("inventory_item"):
                inv = ingredient.inventory_item
                needed = ingredient.quantity_required * qty
                required[inv.pk] = required.get(inv.pk, Decimal("0")) + needed

        for inv_pk, needed in required.items():
            inv = InventoryItem.objects.get(pk=inv_pk)
            if inv.quantity < needed:
                shortages.append(
                    {
                        "item": inv.name,
                        "available": str(inv.quantity),
                        "required": str(needed),
                        "unit": inv.unit,
                    }
                )
        return shortages

    @classmethod
    @transaction.atomic
    def deduct_for_order(cls, order):
        for order_item in order.items.select_related("menu_item").prefetch_related(
            "menu_item__ingredients__inventory_item"
        ):
            for ingredient in order_item.menu_item.ingredients.all():
                inv = ingredient.inventory_item
                deduct = ingredient.quantity_required * order_item.quantity
                inv.quantity = max(Decimal("0"), inv.quantity - deduct)
                inv.save(update_fields=["quantity", "updated_at"])

    @classmethod
    def get_low_stock_items(cls):
        return InventoryItem.objects.filter(quantity__lte=F("reorder_level"))


class OrderService:
    TAX_RATE = Decimal(str(getattr(settings, "TAX_RATE", 0.08)))

    VALID_STATUS_TRANSITIONS = {
        Order.Status.PENDING: [Order.Status.PREPARING, Order.Status.CANCELLED],
        Order.Status.PREPARING: [Order.Status.READY, Order.Status.CANCELLED],
        Order.Status.READY: [Order.Status.SERVED, Order.Status.CANCELLED],
        Order.Status.SERVED: [Order.Status.COMPLETED, Order.Status.CANCELLED],
        Order.Status.COMPLETED: [],
        Order.Status.CANCELLED: [],
    }

    @classmethod
    def calculate_totals(cls, subtotal):
        subtotal = Decimal(subtotal)
        tax = (subtotal * cls.TAX_RATE).quantize(Decimal("0.01"))
        total = subtotal + tax
        return subtotal, tax, total

    @classmethod
    @transaction.atomic
    def create_order(
        cls,
        order_items_data,
        table=None,
        order_type=Order.OrderType.DINE_IN,
        customer_name="",
        notes="",
        created_by=None,
    ):
        if not order_items_data:
            raise ValidationError("Order must contain at least one item.")

        if table and table.status == Table.Status.MAINTENANCE:
            raise ValidationError("Cannot place order on a table under maintenance.")

        shortages = InventoryService.check_stock_for_order_items(order_items_data)
        if shortages:
            raise ValidationError({"inventory": shortages})

        subtotal = Decimal("0")
        order = Order.objects.create(
            table=table,
            order_type=order_type,
            customer_name=customer_name,
            notes=notes,
            created_by=created_by,
        )

        for item_data in order_items_data:
            menu_item = item_data["menu_item"]
            quantity = item_data["quantity"]

            if not menu_item.is_available:
                raise ValidationError(f"Menu item '{menu_item.name}' is not available.")

            line_total = menu_item.price * quantity
            subtotal += line_total
            OrderItem.objects.create(
                order=order,
                menu_item=menu_item,
                quantity=quantity,
                unit_price=menu_item.price,
                line_total=line_total,
            )

        order.subtotal, order.tax, order.total = cls.calculate_totals(subtotal)
        order.save(update_fields=["subtotal", "tax", "total"])

        if table:
            table.status = Table.Status.OCCUPIED
            table.save(update_fields=["status"])

        return order

    @classmethod
    @transaction.atomic
    def update_status(cls, order, new_status):
        allowed = cls.VALID_STATUS_TRANSITIONS.get(order.status, [])
        if new_status not in allowed:
            raise ValidationError(
                f"Cannot transition from '{order.status}' to '{new_status}'."
            )

        order.status = new_status

        if new_status == Order.Status.COMPLETED:
            order.completed_at = timezone.now()
            InventoryService.deduct_for_order(order)
            if order.table:
                order.table.status = Table.Status.AVAILABLE
                order.table.save(update_fields=["status"])

        elif new_status == Order.Status.CANCELLED:
            if order.table:
                order.table.status = Table.Status.AVAILABLE
                order.table.save(update_fields=["status"])

        order.save()
        return order


class ReportingService:
    @classmethod
    def daily_sales(cls, date=None):
        if date is None:
            date = timezone.localdate()

        start = timezone.make_aware(datetime.combine(date, datetime.min.time()))
        end = start + timedelta(days=1)

        completed = Order.objects.filter(
            status=Order.Status.COMPLETED,
            completed_at__gte=start,
            completed_at__lt=end,
        )

        by_type = (
            completed.values("order_type")
            .annotate(count=Count("id"), revenue=Sum("total"))
            .order_by("order_type")
        )

        top_items = (
            OrderItem.objects.filter(order__in=completed)
            .values("menu_item__name")
            .annotate(
                quantity_sold=Sum("quantity"),
                revenue=Sum("line_total"),
            )
            .order_by("-quantity_sold")[:10]
        )

        aggregates = completed.aggregate(
            total_revenue=Sum("total", default=Decimal("0")),
            total_tax=Sum("tax", default=Decimal("0")),
            total_subtotal=Sum("subtotal", default=Decimal("0")),
        )

        return {
            "date": str(date),
            "order_count": completed.count(),
            "total_revenue": aggregates["total_revenue"],
            "total_tax": aggregates["total_tax"],
            "total_subtotal": aggregates["total_subtotal"],
            "by_order_type": list(by_type),
            "top_items": list(top_items),
        }

    @classmethod
    def stock_alerts(cls):
        low_stock = InventoryItem.objects.filter(
            quantity__lte=F("reorder_level")
        ).order_by("quantity")

        return [
            {
                "id": item.pk,
                "name": item.name,
                "sku": item.sku,
                "quantity": str(item.quantity),
                "reorder_level": str(item.reorder_level),
                "unit": item.unit,
                "deficit": str(max(Decimal("0"), item.reorder_level - item.quantity)),
            }
            for item in low_stock
        ]
