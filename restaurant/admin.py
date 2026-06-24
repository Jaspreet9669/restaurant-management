from django.contrib import admin

from .models import (
    Category,
    InventoryItem,
    MenuItem,
    MenuItemIngredient,
    Order,
    OrderItem,
    Reservation,
    Table,
)


class MenuItemIngredientInline(admin.TabularInline):
    model = MenuItemIngredient
    extra = 1


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "display_order"]
    search_fields = ["name"]


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "price", "is_available", "prep_time_minutes"]
    list_filter = ["category", "is_available"]
    search_fields = ["name", "description"]
    inlines = [MenuItemIngredientInline]


@admin.register(Table)
class TableAdmin(admin.ModelAdmin):
    list_display = ["number", "capacity", "status", "location"]
    list_filter = ["status"]
    search_fields = ["number", "location"]


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = [
        "customer_name",
        "table",
        "party_size",
        "reservation_time",
        "status",
    ]
    list_filter = ["status", "reservation_time"]
    search_fields = ["customer_name", "customer_phone", "customer_email"]
    date_hierarchy = "reservation_time"
    raw_id_fields = ["table"]


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ["name", "sku", "quantity", "unit", "reorder_level", "is_low_stock"]
    list_filter = ["unit"]
    search_fields = ["name", "sku"]

    @admin.display(boolean=True, description="Low stock")
    def is_low_stock(self, obj):
        return obj.is_low_stock


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ["line_total"]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "table",
        "order_type",
        "status",
        "total",
        "created_at",
    ]
    list_filter = ["status", "order_type", "created_at"]
    search_fields = ["customer_name", "notes"]
    date_hierarchy = "created_at"
    readonly_fields = ["subtotal", "tax", "total", "completed_at"]
    inlines = [OrderItemInline]
    raw_id_fields = ["table", "created_by"]


@admin.register(MenuItemIngredient)
class MenuItemIngredientAdmin(admin.ModelAdmin):
    list_display = ["menu_item", "inventory_item", "quantity_required"]
    list_filter = ["menu_item__category"]
    raw_id_fields = ["menu_item", "inventory_item"]
