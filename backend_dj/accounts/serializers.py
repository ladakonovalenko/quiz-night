from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from accounts.models import Host
from common.fields import Strict, StrictText
from common.security import BCRYPT_MAX_BYTES

PASSWORD_MIN_LENGTH = 8


@extend_schema_field(OpenApiTypes.STR)
class NewPassword(serializers.Field):
    def to_internal_value(self, data: Any) -> str:
        if not isinstance(data, str):
            raise serializers.ValidationError("Input should be a valid string")
        if len(data) < PASSWORD_MIN_LENGTH:
            raise serializers.ValidationError(
                f"String should have at least {PASSWORD_MIN_LENGTH} characters"
            )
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


class LoginSerializer(Strict):
    email = serializers.EmailField(max_length=254)
    password = StrictText(max_length=256, collapse=False, write_only=True)


class HostSerializer(serializers.ModelSerializer[Host]):
    class Meta:
        model = Host
        fields = ["id", "email", "display_name", "created_at"]
        read_only_fields = fields


class TokenResponseSerializer(serializers.Serializer):
    access_token = serializers.CharField()
    token_type = serializers.ChoiceField(choices=["bearer"], default="bearer")
    host = HostSerializer()
