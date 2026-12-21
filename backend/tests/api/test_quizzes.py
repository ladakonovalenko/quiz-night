"""Quiz editor: CRUD, ordering, validation."""

from httpx import AsyncClient

from tests.factories import add_question, add_round, create_quiz, error_code

# ---------- quizzes ----------


async def test_create_quiz_with_defaults(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers, title="  Вечір   ерудитів ", description="   ")

    assert quiz["title"] == "Вечір ерудитів"
    assert quiz["description"] is None  # blank text becomes null
    assert quiz["default_answer_time_sec"] == 60
    assert quiz["similarity_threshold"] == 85
    assert quiz["rounds"] == []


async def test_create_quiz_validation(client: AsyncClient, host_headers: dict) -> None:
    cases = [
        {"title": ""},
        {"title": "x" * 121},
        {"title": "Квіз", "similarity_threshold": 40},
        {"title": "Квіз", "default_answer_time_sec": 3},
        {"title": "Квіз", "unknown_field": 1},  # typos are errors, not silently ignored
    ]
    for body in cases:
        response = await client.post("/quizzes", json=body, headers=host_headers)
        assert response.status_code == 422, body


async def test_quizzes_require_token(client: AsyncClient) -> None:
    response = await client.get("/quizzes")

    assert response.status_code == 401


async def test_list_shows_only_own_quizzes_with_counts(
    client: AsyncClient, host_headers: dict, other_host_headers: dict
) -> None:
    mine = await create_quiz(client, host_headers, title="Мій")
    round_ = await add_round(client, host_headers, mine["id"])
    await add_question(client, host_headers, round_["id"])
    await add_question(client, host_headers, round_["id"])
    await create_quiz(client, other_host_headers, title="Чужий")

    response = await client.get("/quizzes", headers=host_headers)

    assert response.status_code == 200
    quizzes = response.json()
    assert [q["title"] for q in quizzes] == ["Мій"]
    assert quizzes[0]["round_count"] == 1
    assert quizzes[0]["question_count"] == 2


async def test_patch_quiz_changes_only_sent_fields(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers, title="Старий", description="Опис")

    response = await client.patch(
        f"/quizzes/{quiz['id']}", json={"title": "Новий"}, headers=host_headers
    )

    assert response.status_code == 200
    updated = response.json()
    assert updated["title"] == "Новий"
    assert updated["description"] == "Опис"
    assert updated["updated_at"] >= quiz["updated_at"]


async def test_patch_quiz_can_clear_description_but_not_title(
    client: AsyncClient, host_headers: dict
) -> None:
    quiz = await create_quiz(client, host_headers, description="Опис")
    url = f"/quizzes/{quiz['id']}"

    cleared = await client.patch(url, json={"description": None}, headers=host_headers)
    null_title = await client.patch(url, json={"title": None}, headers=host_headers)

    assert cleared.status_code == 200
    assert cleared.json()["description"] is None
    assert null_title.status_code == 422


async def test_delete_quiz(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    round_ = await add_round(client, host_headers, quiz["id"])
    await add_question(client, host_headers, round_["id"])

    deleted = await client.delete(f"/quizzes/{quiz['id']}", headers=host_headers)
    after = await client.get(f"/quizzes/{quiz['id']}", headers=host_headers)

    assert deleted.status_code == 204
    assert after.status_code == 404


async def test_get_missing_quiz(client: AsyncClient, host_headers: dict) -> None:
    response = await client.get("/quizzes/999999", headers=host_headers)

    assert response.status_code == 404
    assert error_code(response) == "quiz_not_found"


# ---------- rounds ----------


async def test_rounds_get_sequential_positions(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    for title in ["Розминка", "Історія", "Фінал"]:
        await add_round(client, host_headers, quiz["id"], title)

    detail = (await client.get(f"/quizzes/{quiz['id']}", headers=host_headers)).json()

    assert [(r["position"], r["title"]) for r in detail["rounds"]] == [
        (1, "Розминка"),
        (2, "Історія"),
        (3, "Фінал"),
    ]


async def test_reorder_rounds(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    a = await add_round(client, host_headers, quiz["id"], "A")
    b = await add_round(client, host_headers, quiz["id"], "B")
    c = await add_round(client, host_headers, quiz["id"], "C")

    response = await client.put(
        f"/quizzes/{quiz['id']}/rounds/order",
        json={"ids": [c["id"], a["id"], b["id"]]},
        headers=host_headers,
    )

    assert response.status_code == 200
    assert [(r["position"], r["title"]) for r in response.json()["rounds"]] == [
        (1, "C"),
        (2, "A"),
        (3, "B"),
    ]


async def test_reorder_rounds_requires_every_id_once(
    client: AsyncClient, host_headers: dict
) -> None:
    quiz = await create_quiz(client, host_headers)
    a = await add_round(client, host_headers, quiz["id"], "A")
    b = await add_round(client, host_headers, quiz["id"], "B")
    url = f"/quizzes/{quiz['id']}/rounds/order"

    missing = await client.put(url, json={"ids": [a["id"]]}, headers=host_headers)
    foreign = await client.put(url, json={"ids": [a["id"], 999999]}, headers=host_headers)
    repeated = await client.put(
        url, json={"ids": [a["id"], a["id"], b["id"]]}, headers=host_headers
    )

    assert missing.status_code == 422
    assert error_code(missing) == "invalid_order"
    assert foreign.status_code == 422
    assert repeated.status_code == 422


async def test_delete_round_renumbers_the_rest(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    await add_round(client, host_headers, quiz["id"], "A")
    b = await add_round(client, host_headers, quiz["id"], "B")
    await add_round(client, host_headers, quiz["id"], "C")

    response = await client.delete(f"/rounds/{b['id']}", headers=host_headers)
    detail = (await client.get(f"/quizzes/{quiz['id']}", headers=host_headers)).json()

    assert response.status_code == 204
    assert [(r["position"], r["title"]) for r in detail["rounds"]] == [(1, "A"), (2, "C")]


async def test_rename_round(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    round_ = await add_round(client, host_headers, quiz["id"], "Старий")

    response = await client.patch(
        f"/rounds/{round_['id']}", json={"title": "Новий"}, headers=host_headers
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Новий"


# ---------- questions ----------


async def test_create_question_cleans_variants(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    round_ = await add_round(client, host_headers, quiz["id"])

    question = await add_question(
        client,
        host_headers,
        round_["id"],
        correct_answer="Іван Франко",
        accepted_variants=["Франко", "франко", "ІВАН ФРАНКО", "  І.   Франко "],
    )

    # Duplicates and the correct answer itself are removed; spaces are collapsed.
    assert question["accepted_variants"] == ["Франко", "І. Франко"]
    assert question["points"] == 1
    assert question["answer_time_sec"] is None  # falls back to the quiz default
    assert question["position"] == 1


async def test_create_question_validation(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    round_ = await add_round(client, host_headers, quiz["id"])
    url = f"/rounds/{round_['id']}/questions"
    base = {"text": "Питання?", "correct_answer": "Відповідь"}

    cases = [
        {**base, "text": "   "},
        {**base, "correct_answer": ""},
        {**base, "correct_answer": "x" * 201},
        {**base, "points": 0},
        {**base, "points": 11},
        {**base, "answer_time_sec": 4},
        {**base, "accepted_variants": [f"v{i}" for i in range(21)]},
    ]
    for body in cases:
        response = await client.post(url, json=body, headers=host_headers)
        assert response.status_code == 422, body


async def test_update_question_rechecks_variants(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    round_ = await add_round(client, host_headers, quiz["id"])
    question = await add_question(
        client, host_headers, round_["id"], correct_answer="Київ", accepted_variants=["Kyiv"]
    )

    response = await client.patch(
        f"/questions/{question['id']}", json={"correct_answer": "kyiv"}, headers=host_headers
    )

    assert response.status_code == 200
    # "Kyiv" is now the correct answer itself, so it leaves the variants list.
    assert response.json()["accepted_variants"] == []


async def test_reorder_and_delete_questions(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    round_ = await add_round(client, host_headers, quiz["id"])
    q1 = await add_question(client, host_headers, round_["id"], text="Перше")
    q2 = await add_question(client, host_headers, round_["id"], text="Друге")
    q3 = await add_question(client, host_headers, round_["id"], text="Третє")

    reordered = await client.put(
        f"/rounds/{round_['id']}/questions/order",
        json={"ids": [q3["id"], q2["id"], q1["id"]]},
        headers=host_headers,
    )
    deleted = await client.delete(f"/questions/{q2['id']}", headers=host_headers)
    detail = (await client.get(f"/quizzes/{quiz['id']}", headers=host_headers)).json()

    assert reordered.status_code == 200
    assert [q["text"] for q in reordered.json()["questions"]] == ["Третє", "Друге", "Перше"]
    assert deleted.status_code == 204
    questions = detail["rounds"][0]["questions"]
    assert [(q["position"], q["text"]) for q in questions] == [(1, "Третє"), (2, "Перше")]


async def test_question_text_keeps_line_breaks(client: AsyncClient, host_headers: dict) -> None:
    quiz = await create_quiz(client, host_headers)
    round_ = await add_round(client, host_headers, quiz["id"])

    question = await add_question(client, host_headers, round_["id"], text="  Рядок 1\nРядок 2  ")

    assert question["text"] == "Рядок 1\nРядок 2"
