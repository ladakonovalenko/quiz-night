"""Quiz editor endpoints. Every route requires a host token and checks ownership."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from common.views_base import HostView, validated
from quizzes import services
from quizzes.serializers import (
    QuestionCreateSerializer,
    QuestionSerializer,
    QuestionUpdateSerializer,
    QuizCreateSerializer,
    QuizDetailSerializer,
    QuizSummarySerializer,
    QuizUpdateSerializer,
    ReorderSerializer,
    RoundCreateSerializer,
    RoundSerializer,
    RoundUpdateSerializer,
)

PAGINATION = [
    OpenApiParameter("limit", int, description="Page size (optional; no limit = plain list)"),
    OpenApiParameter("offset", int, description="Items to skip (with limit)"),
]


class QuizListView(HostView):
    @extend_schema(parameters=PAGINATION, responses={200: QuizSummarySerializer(many=True)})
    def get(self, request: Request) -> Response:
        return self.paginated(request, services.list_quizzes(self.host), QuizSummarySerializer)

    @extend_schema(request=QuizCreateSerializer, responses={201: QuizDetailSerializer})
    def post(self, request: Request) -> Response:
        quiz = services.create_quiz(self.host, validated(QuizCreateSerializer, request))
        return Response(QuizDetailSerializer(quiz).data, status=status.HTTP_201_CREATED)


class QuizDetailView(HostView):
    @extend_schema(responses={200: QuizDetailSerializer})
    def get(self, request: Request, quiz_id: int) -> Response:
        return Response(QuizDetailSerializer(services.get_owned_quiz(self.host, quiz_id)).data)

    @extend_schema(request=QuizUpdateSerializer, responses={200: QuizDetailSerializer})
    def patch(self, request: Request, quiz_id: int) -> Response:
        data = validated(QuizUpdateSerializer, request, partial=True)
        return Response(QuizDetailSerializer(services.update_quiz(self.host, quiz_id, data)).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, quiz_id: int) -> Response:
        services.delete_quiz(self.host, quiz_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RoundCreateView(HostView):
    @extend_schema(request=RoundCreateSerializer, responses={201: RoundSerializer})
    def post(self, request: Request, quiz_id: int) -> Response:
        data = validated(RoundCreateSerializer, request)
        round_ = services.create_round(self.host, quiz_id, data["title"])
        return Response(RoundSerializer(round_).data, status=status.HTTP_201_CREATED)


class RoundOrderView(HostView):
    @extend_schema(request=ReorderSerializer, responses={200: QuizDetailSerializer})
    def put(self, request: Request, quiz_id: int) -> Response:
        ids = validated(ReorderSerializer, request)["ids"]
        quiz = services.reorder_rounds(self.host, quiz_id, ids)
        return Response(QuizDetailSerializer(quiz).data)


class RoundDetailView(HostView):
    @extend_schema(request=RoundUpdateSerializer, responses={200: RoundSerializer})
    def patch(self, request: Request, round_id: int) -> Response:
        data = validated(RoundUpdateSerializer, request, partial=True)
        return Response(RoundSerializer(services.update_round(self.host, round_id, data)).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, round_id: int) -> Response:
        services.delete_round(self.host, round_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class QuestionCreateView(HostView):
    @extend_schema(request=QuestionCreateSerializer, responses={201: QuestionSerializer})
    def post(self, request: Request, round_id: int) -> Response:
        data = validated(QuestionCreateSerializer, request)
        question = services.create_question(self.host, round_id, data)
        return Response(QuestionSerializer(question).data, status=status.HTTP_201_CREATED)


class QuestionOrderView(HostView):
    @extend_schema(request=ReorderSerializer, responses={200: RoundSerializer})
    def put(self, request: Request, round_id: int) -> Response:
        ids = validated(ReorderSerializer, request)["ids"]
        return Response(RoundSerializer(services.reorder_questions(self.host, round_id, ids)).data)


class QuestionDetailView(HostView):
    @extend_schema(request=QuestionUpdateSerializer, responses={200: QuestionSerializer})
    def patch(self, request: Request, question_id: int) -> Response:
        data = validated(QuestionUpdateSerializer, request, partial=True)
        question = services.update_question(self.host, question_id, data)
        return Response(QuestionSerializer(question).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, question_id: int) -> Response:
        services.delete_question(self.host, question_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
