import json

import httpx
import pytest

from app.domain.errors import ExtractionFailed
from app.infrastructure.openai_cv import OpenAiCvExtractor


def _extractor(handler: httpx.MockTransport) -> OpenAiCvExtractor:
    return OpenAiCvExtractor("https://llm.test/v1/", "key-123", "some-model", transport=handler)


def _reply(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


async def test_request_shape_and_parsed_reply() -> None:
    seen: list[httpx.Request] = []
    answer = {
        "full_name": "Jane Doe",
        "phone": None,  # null for an empty field is dropped, not an error
        "social_media": {"github": "lala"},
        "skills": {"hard_skills": ["Go"], "soft_skills": None},
        "experience": [{"company": "Tech Co", "currently_working": True, "end_date": ""}],
        "education": [{"institution": "UoE", "gpa": "3.8", "gpa_scale": 4.0}],
        "unknown_key": 1,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _reply(json.dumps(answer))

    cv = await _extractor(httpx.MockTransport(handler)).extract("Jane Doe\nGo developer")

    request = seen[0]
    body = json.loads(request.content)
    assert str(request.url) == "https://llm.test/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer key-123"
    assert body["model"] == "some-model" and body["response_format"] == {"type": "json_object"}
    assert body["messages"][1]["content"] == "<cv>\nJane Doe\nGo developer\n</cv>"
    assert cv.full_name == "Jane Doe" and cv.phone is None and cv.social_media == {"github": "lala"}
    assert cv.skills.hard_skills == ("Go",) and cv.skills.soft_skills == ()
    assert cv.experience[0].currently_working is True and cv.education[0].gpa == 3.8


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="boom"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]}),
        httpx.Response(200, json={"choices": [{"message": {"content": '{"experience": "oops"}'}}]}),
    ],
)
async def test_bad_upstream_answers_are_extraction_failed(response: httpx.Response) -> None:
    extractor = _extractor(httpx.MockTransport(lambda request: response))
    with pytest.raises(ExtractionFailed):
        await extractor.extract("text")
