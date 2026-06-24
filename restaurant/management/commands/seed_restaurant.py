from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from restaurant.models import (
    Category,
    InventoryItem,
    MenuItem,
    MenuItemIngredient,
    Table,
)


class Command(BaseCommand):
    help = "Seed sample restaurant data (menu, tables, inventory, admin user)"

    def handle(self, *args, **options):
        self.stdout.write("Seeding restaurant data...")

        admin_user, created = User.objects.get_or_create(
            username="admin",
            defaults={"email": "admin@restaurant.com", "is_staff": True, "is_superuser": True},
        )
        if created:
            admin_user.set_password("admin123")
            admin_user.save()
            self.stdout.write(self.style.SUCCESS("Created admin user (admin / admin123)"))
        else:
            self.stdout.write("Admin user already exists")

        categories = {}
        for name, order in [("Appetizers", 1), ("Main Course", 2), ("Desserts", 3), ("Beverages", 4)]:
            cat, _ = Category.objects.get_or_create(name=name, defaults={"display_order": order})
            categories[name] = cat

        inventory = {}
        inv_data = [
            ("Chicken Breast", "CHK-001", Decimal("50"), "kg", Decimal("10")),
            ("Tomatoes", "VEG-001", Decimal("30"), "kg", Decimal("5")),
            ("Pasta", "DRY-001", Decimal("40"), "kg", Decimal("8")),
            ("Olive Oil", "OIL-001", Decimal("20"), "liters", Decimal("3")),
            ("Mozzarella", "DAI-001", Decimal("15"), "kg", Decimal("4")),
            ("Coffee Beans", "BEV-001", Decimal("10"), "kg", Decimal("2")),
            ("Flour", "DRY-002", Decimal("25"), "kg", Decimal("5")),
            ("Sugar", "DRY-003", Decimal("20"), "kg", Decimal("4")),
        ]
        for name, sku, qty, unit, reorder in inv_data:
            item, _ = InventoryItem.objects.get_or_create(
                sku=sku,
                defaults={"name": name, "quantity": qty, "unit": unit, "reorder_level": reorder},
            )
            inventory[name] = item

        menu_data = [
            ("Bruschetta", "Toasted bread with tomato and basil", Decimal("8.99"), "Appetizers", [
                ("Tomatoes", Decimal("0.15")),
                ("Olive Oil", Decimal("0.02")),
            ]),
            ("Caesar Salad", "Romaine lettuce with parmesan and croutons", Decimal("10.99"), "Appetizers", [
                ("Tomatoes", Decimal("0.1")),
                ("Olive Oil", Decimal("0.03")),
            ]),
            ("Grilled Chicken", "Herb-marinated chicken with vegetables", Decimal("18.99"), "Main Course", [
                ("Chicken Breast", Decimal("0.25")),
                ("Olive Oil", Decimal("0.02")),
                ("Tomatoes", Decimal("0.1")),
            ]),
            ("Pasta Marinara", "Penne in fresh tomato sauce", Decimal("14.99"), "Main Course", [
                ("Pasta", Decimal("0.2")),
                ("Tomatoes", Decimal("0.2")),
                ("Olive Oil", Decimal("0.02")),
            ]),
            ("Margherita Pizza", "Classic pizza with mozzarella and basil", Decimal("16.99"), "Main Course", [
                ("Flour", Decimal("0.25")),
                ("Mozzarella", Decimal("0.15")),
                ("Tomatoes", Decimal("0.15")),
                ("Olive Oil", Decimal("0.02")),
            ]),
            ("Tiramisu", "Classic Italian coffee dessert", Decimal("7.99"), "Desserts", [
                ("Coffee Beans", Decimal("0.02")),
                ("Sugar", Decimal("0.05")),
                ("Flour", Decimal("0.05")),
            ]),
            ("Espresso", "Single shot espresso", Decimal("3.49"), "Beverages", [
                ("Coffee Beans", Decimal("0.015")),
            ]),
            ("Cappuccino", "Espresso with steamed milk foam", Decimal("4.99"), "Beverages", [
                ("Coffee Beans", Decimal("0.02")),
            ]),
        ]

        for name, desc, price, cat_name, ingredients in menu_data:
            item, created = MenuItem.objects.get_or_create(
                name=name,
                defaults={
                    "description": desc,
                    "price": price,
                    "category": categories[cat_name],
                    "is_available": True,
                },
            )
            if created:
                for inv_name, qty in ingredients:
                    MenuItemIngredient.objects.get_or_create(
                        menu_item=item,
                        inventory_item=inventory[inv_name],
                        defaults={"quantity_required": qty},
                    )

        for number, capacity, location in [
            (1, 2, "Window"),
            (2, 2, "Window"),
            (3, 4, "Main Hall"),
            (4, 4, "Main Hall"),
            (5, 6, "Private Room"),
            (6, 8, "Banquet"),
        ]:
            Table.objects.get_or_create(
                number=number,
                defaults={"capacity": capacity, "location": location},
            )

        self.stdout.write(self.style.SUCCESS("Restaurant data seeded successfully!"))
        self.stdout.write(f"  Categories: {Category.objects.count()}")
        self.stdout.write(f"  Menu items: {MenuItem.objects.count()}")
        self.stdout.write(f"  Tables: {Table.objects.count()}")
        self.stdout.write(f"  Inventory items: {InventoryItem.objects.count()}")
