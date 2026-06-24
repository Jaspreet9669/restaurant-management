from django.contrib.auth.models import User
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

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
from .services import OrderService, TableAvailabilityService


class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ["id", "username", "email", "password"]

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data.get("email", ""),
            password=validated_data["password"],
        )


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "description", "display_order"]


class MenuItemListSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = MenuItem
        fields = [
            "id",
            "name",
            "description",
            "price",
            "category",
            "category_name",
            "is_available",
            "prep_time_minutes",
        ]


class MenuItemDetailSerializer(MenuItemListSerializer):
    ingredients = serializers.SerializerMethodField()

    class Meta(MenuItemListSerializer.Meta):
        fields = MenuItemListSerializer.Meta.fields + ["ingredients", "created_at", "updated_at"]

    def get_ingredients(self, obj):
        return [
            {
                "inventory_item": ing.inventory_item.name,
                "quantity_required": str(ing.quantity_required),
                "unit": ing.inventory_item.unit,
            }
            for ing in obj.ingredients.select_related("inventory_item")
        ]


class TableSerializer(serializers.ModelSerializer):
    class Meta:
        model = Table
        fields = ["id", "number", "capacity", "status", "location"]


class ReservationSerializer(serializers.ModelSerializer):
    table_number = serializers.IntegerField(source="table.number", read_only=True)

    class Meta:
        model = Reservation
        fields = [
            "id",
            "table",
            "table_number",
            "customer_name",
            "customer_phone",
            "customer_email",
            "party_size",
            "reservation_time",
            "duration_minutes",
            "status",
            "notes",
            "created_at",
        ]
        read_only_fields = ["status", "created_at"]


class ReservationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reservation
        fields = [
            "table",
            "customer_name",
            "customer_phone",
            "customer_email",
            "party_size",
            "reservation_time",
            "duration_minutes",
            "notes",
        ]

    def validate(self, attrs):
        table = attrs["table"]
        party_size = attrs["party_size"]
        start = attrs["reservation_time"]
        duration = attrs.get("duration_minutes", 90)

        available, reason = TableAvailabilityService.is_table_available(
            table, start, duration, party_size
        )
        if not available:
            raise serializers.ValidationError({"table": reason})
        return attrs

    def create(self, validated_data):
        reservation = Reservation.objects.create(**validated_data)
        if reservation.table.status == Table.Status.AVAILABLE:
            reservation.table.status = Table.Status.RESERVED
            reservation.table.save(update_fields=["status"])
        return reservation


class TableAvailabilityQuerySerializer(serializers.Serializer):
    reservation_time = serializers.DateTimeField()
    duration_minutes = serializers.IntegerField(default=90, min_value=30, max_value=240)
    party_size = serializers.IntegerField(min_value=1)


class InventoryItemSerializer(serializers.ModelSerializer):
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = InventoryItem
        fields = [
            "id",
            "name",
            "sku",
            "quantity",
            "unit",
            "reorder_level",
            "cost_per_unit",
            "is_low_stock",
            "updated_at",
        ]


class InventoryUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryItem
        fields = ["quantity", "reorder_level", "cost_per_unit"]


class OrderItemSerializer(serializers.ModelSerializer):
    menu_item_name = serializers.CharField(source="menu_item.name", read_only=True)

    class Meta:
        model = OrderItem
        fields = ["id", "menu_item", "menu_item_name", "quantity", "unit_price", "line_total"]
        read_only_fields = ["unit_price", "line_total"]


class OrderItemCreateSerializer(serializers.Serializer):
    menu_item_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1)


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    table_number = serializers.IntegerField(source="table.number", read_only=True, allow_null=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "table",
            "table_number",
            "order_type",
            "status",
            "customer_name",
            "notes",
            "subtotal",
            "tax",
            "total",
            "items",
            "created_at",
            "updated_at",
            "completed_at",
        ]
        read_only_fields = [
            "status",
            "subtotal",
            "tax",
            "total",
            "created_at",
            "updated_at",
            "completed_at",
        ]


class OrderCreateSerializer(serializers.Serializer):
    table_id = serializers.IntegerField(required=False, allow_null=True)
    order_type = serializers.ChoiceField(
        choices=Order.OrderType.choices,
        default=Order.OrderType.DINE_IN,
    )
    customer_name = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = OrderItemCreateSerializer(many=True)

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError("At least one item is required.")
        return value

    def validate(self, attrs):
        if attrs.get("order_type") == Order.OrderType.DINE_IN and not attrs.get("table_id"):
            raise serializers.ValidationError({"table_id": "Required for dine-in orders."})
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        table = None
        if validated_data.get("table_id"):
            table = Table.objects.get(pk=validated_data["table_id"])

        order_items_data = []
        for item in validated_data["items"]:
            menu_item = MenuItem.objects.get(pk=item["menu_item_id"])
            order_items_data.append({"menu_item": menu_item, "quantity": item["quantity"]})

        try:
            return OrderService.create_order(
                order_items_data=order_items_data,
                table=table,
                order_type=validated_data.get("order_type", Order.OrderType.DINE_IN),
                customer_name=validated_data.get("customer_name", ""),
                notes=validated_data.get("notes", ""),
                created_by=request.user if request.user.is_authenticated else None,
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(exc.message_dict) from exc
            raise serializers.ValidationError(str(exc)) from exc

    def to_representation(self, instance):
        return OrderSerializer(instance).data


class OrderStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices)
