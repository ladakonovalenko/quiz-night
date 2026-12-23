from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail

from accounts.models import Host
from common.fields import Strict, StrictText
from common.security import BCRYPT_MAX_BYTES


@extend_schema_field(OpenApiTypes.STR)
class NewPassword(serializers.Field):
    def to_internal_value(self, data: Any) -> str:
        if not isinstance(data, str):
            raise serializers.ValidationError("Input should be a valid string")
        # Cyrillic letters take 2 bytes in UTF-8, so 72 bytes can be just 36 letters.
        if len(data.encode("utf-8")) > BCRYPT_MAX_BYTES:
            raise serializers.ValidationError(
                f"Value error, Password must be at most {BCRYPT_MAX_BYTES} bytes in UTF-8"
            )
        return data

    def to_representation(self, value: Any) -> Any:  # pragma: no cover - write only
        return value


class RegisterSerializer(Strict):
    email = serializers.EmailField(max_length=254)
    password = NewPassword(write_only=True)
    display_name = StrictText(max_length=80)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Django's password validators (S-10), with the account's own email and name
        to compare against. Every message keeps its code for the app to translate."""
        candidate = Host(email=attrs["email"].strip().lower(), display_name=attrs["display_name"])
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {
                    "password": [
                        ErrorDetail(str(e.message % (e.params or {})), code=e.code)
                        for e in error.error_list
                    ]
                }
            ) from error
        return attrs


class LoginSerializer(Strict):
    email = serializers.EmailField(max_length=254)
    password = StrictText(max_length=256, collapse=False, write_only=True)


class HostSerializer(serializers.ModelSerializer[Host]):
    class Meta:
        model = Host
        fields = ["id", "email", "display_name", "created_at"]
        read_only_fields = fields


class SignedInSerializer(serializers.Serializer[Any]):
    """Answer of register / login / refresh. The tokens are in httpOnly cookies."""

    host = HostSerializer()


class WsTicketRequestSerializer(Strict):
    game_code = StrictText(max_length=12)


class WsTicketSerializer(serializers.Serializer[Any]):
    ticket = serializers.CharField()
    expires_in = serializers.IntegerField(help_text="seconds; the ticket works once")
