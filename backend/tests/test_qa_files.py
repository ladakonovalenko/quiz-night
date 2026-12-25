"""QA artifacts stay in step: the Postman collection is what its builder writes, and the
test cases point at tests that exist."""

import json
import re
import runpy
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POSTMAN = ROOT / "qa" / "postman"


def test_collection_is_generated_from_the_builder(tmp_path: Path) -> None:
    builder = runpy.run_path(str(POSTMAN / "build_collection.py"))
    on_disk = json.loads((POSTMAN / "quiz-night.postman_collection.json").read_text())
    assert on_disk == json.loads(json.dumps(builder["collection"])), (
        "run python qa/postman/build_collection.py"
    )


def test_collection_size_and_no_secrets() -> None:
    text = (POSTMAN / "quiz-night.postman_collection.json").read_text()
    collection = json.loads(text)
    requests = [item for folder in collection["item"] for item in folder["item"]]
    assert 15 <= len(requests) <= 25
    assert all(item["event"] for item in requests), "every request has its own tests"
    assert not re.search(r"eyJ[\w-]{10,}\.[\w-]{10,}", text), "a JWT in the collection"
    assert "Bearer " not in text
    environment = json.loads((POSTMAN / "local.postman_environment.json").read_text())
    assert [v["key"] for v in environment["values"]] == ["base_url"]


def test_cases_name_tests_that_exist() -> None:
    cases = (ROOT / "docs" / "qa" / "TEST_CASES.md").read_text()
    assert len(re.findall(r"^### TC-\d\d ", cases, re.M)) == 20
    for path in sorted(set(re.findall(r"`((?:tests|frontend)/[\w/.-]+\.(?:py|ts))`", cases))):
        root = ROOT / "backend" if path.startswith("tests/") else ROOT
        assert (root / path).exists(), path
    specs = {p.name for p in (ROOT / "frontend" / "e2e").glob("*.spec.ts")}
    for spec in set(re.findall(r"`([\w-]+\.spec\.ts)`", cases)):
        assert spec in specs, spec
    for name in re.findall(r"› (test_\w+)", cases):
        found = subprocess.run(
            ["grep", "-rq", f"def {name}(", str(ROOT / "backend" / "tests")], check=False
        )
        assert found.returncode == 0, name
