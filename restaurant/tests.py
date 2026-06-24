from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from restaurant.models import InventoryItem, MenuItem, Order, Reservation, Table
from restaurant.services import OrderService, TableAvailabilityService


class RestaurantAPITestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="staff", password="testpass123")
        self.client.force_authenticate(user=self.user)

        self.table = Table.objects.create(number=1, capacity=4)
        self.menu_item = MenuItem.objects.create(
            name="Test Burger",
            price=Decimal("12.99"),
            is_available=True,
        )
        self.inventory = InventoryItem.objects.create(
            name="Beef Patty",
            sku="BEEF-001",
            quantity=Decimal("100"),
            unit="pieces",
            reorder_level=Decimal("10"),
        )
        from restaurant.models import MenuItemIngredient

        MenuItemIngredient.objects.create(
            menu_item=self.menu_item,
            inventory_item=self.inventory,
            quantity_required=Decimal("1"),
        )

    def test_menu_list_public(self):
        self.client.force_authenticate(user=None)
        response = self.client.get("/api/menu/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_place_order(self):
        response = self.client.post(
            "/api/orders/",
            {
                "table_id": self.table.pk,
                "order_type": "dine_in",
                "items": [{"menu_item_id": self.menu_item.pk, "quantity": 2}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "pending")
        self.table.refresh_from_db()
        self.assertEqual(self.table.status, Table.Status.OCCUPIED)

    def test_order_completion_deducts_inventory(self):
        order = OrderService.create_order(
            [{"menu_item": self.menu_item, "quantity": 5}],
            table=self.table,
        )
        OrderService.update_status(order, Order.Status.PREPARING)
        OrderService.update_status(order, Order.Status.READY)
        OrderService.update_status(order, Order.Status.SERVED)
        OrderService.update_status(order, Order.Status.COMPLETED)

        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.quantity, Decimal("95"))

    def test_table_availability_check(self):
        start = timezone.now() + timezone.timedelta(hours=2)
        available, _ = TableAvailabilityService.is_table_available(
            self.table, start, 90, 3
        )
        self.assertTrue(available)

        Reservation.objects.create(
            table=self.table,
            customer_name="Jane Doe",
            customer_phone="555-0100",
            party_size=2,
            reservation_time=start,
            duration_minutes=90,
        )
        available, reason = TableAvailabilityService.is_table_available(
            self.table, start, 90, 2
        )
        self.assertFalse(available)
        self.assertIn("conflicting", reason)

    def test_stock_alerts_report(self):
        self.inventory.quantity = Decimal("5")
        self.inventory.reorder_level = Decimal("10")
        self.inventory.save()

        response = self.client.get("/api/reports/stock-alerts/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["alerts"][0]["name"], "Beef Patty")
