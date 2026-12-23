"""Base classes for host-only endpoints."""

from typing import TYPE_CHECKING, Any, cast

from rest_framework.exceptions import ValidationError
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.authentication import HostJWTAuthentication

if TYPE_CHECKING:
    from accounts.models import Host


class OptionalLimitOffset(LimitOffsetPagination):
    """Pagination only when the client asks for it with ?limit=N[&offset=M].

    Without `limit` the list comes back as a plain JSON array, exactly like before,
    so the frontend needs no change. With it: {"count", "next", "previous", "results"}.
    """

    default_limit = None
    max_limit = 100


class HostView(APIView):
    authentication_classes = [HostJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        # Routes capture ids as text, so "/quizzes/abc" is a 422 like before, not a 404.
        for name, value in list(kwargs.items()):
            if name.endswith("_id"):
                self.kwargs[name] = path_int(name, value)
        super().initial(request, *args, **kwargs)

    @property
    def host(self) -> "Host":
        return cast("Host", self.request.user)

    def paginated(self, request: Request, items: Any, serializer: Any) -> Response:
        paginator = OptionalLimitOffset()
        page: list[Any] | None = paginator.paginate_queryset(items, request, view=self)
        if page is None:
            return Response(serializer(items, many=True).data)
        return paginator.get_paginated_response(serializer(page, many=True).data)


def validated(serializer_class: Any, request: Request, **kwargs: Any) -> dict[str, Any]:
    serializer = serializer_class(data=request.data, **kwargs)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def path_int(name: str, value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValidationError(
            {name: ["Input should be a valid integer, unable to parse string as an integer"]}
        ) from None
