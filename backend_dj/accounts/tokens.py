"""Host JWTs via djangorestframework-simplejwt.

Same claims as the FastAPI version: {"sub": "<host id>", "type": "host", "iat", "exp"}
(no "jti"). HS256 with JWT_SECRET; the algorithm list is fixed in
the settings, a token never chooses its own algorithm.
"""

from typing import Any

from rest_framework_simplejwt.tokens import AccessToken

TOKEN_TYPE_HOST = "host"


class HostAccessToken(AccessToken):
    token_type = TOKEN_TYPE_HOST

    def set_jti(self) -> None:
        """No token id (JTI_CLAIM is None): the old tokens had none either."""


def access_token_for(host: Any) -> str:
    return str(HostAccessToken.for_user(host))
