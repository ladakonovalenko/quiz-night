"""OpenAPI: describe host JWT authentication as `bearerAuth` in Swagger."""

from typing import Any

from drf_spectacular.extensions import OpenApiAuthenticationExtension


class HostJWTScheme(OpenApiAuthenticationExtension):
    target_class = "accounts.authentication.HostJWTAuthentication"
    name = "bearerAuth"

    def get_security_definition(self, auto_schema: Any) -> dict[str, str]:
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
