import json
from urllib.error import HTTPError

import pytest
from tests.conftest import BILL_END, FakeResponse

from utility_insight.core.advice_context import build_context
from utility_insight.core.errors import InsightError
from utility_insight.core.simulation import simulate_week
from utility_insight.services.advisor import OUTPUT_KEYS, generate_advice
from utility_insight.services.prompts import load_prompt

ADVICE = dict.fromkeys(OUTPUT_KEYS, "A short, cautious explanation.")


def week(source="simulated", scenario="none"):
    readings = simulate_week(BILL_END, "30", "1200", "60", scenario)
    for reading in readings:
        reading.source = source
    return readings


def test_personal_data_never_reaches_the_model():
    readings = week()
    readings[0].event = "private note"
    bill = {
        "days": "30",
        "electricity_consumption": "1,200",
        "location": "private street",
        "account_number": "private-123",
        "current_charges": "private",
        "period_start": "private",
        "water_yoy": "private",
    }
    checks = [{"label": "total", "status": "match", "detail": "private-123"}]
    assert "private" not in json.dumps(build_context(readings, bill, checks))


def test_useful_facts_do_reach_the_model():
    bill = {"electricity_consumption": "1,200", "electricity_yoy": "Up 11%"}
    context = build_context(week(scenario="night_water_leak"), bill, [])
    assert context["bill"] == {"electricity_consumption": "1200", "electricity_yoy": "Up 11%"}
    assert context["readings"]["source"] == "simulated"
    water = context["readings"]["utilities"]["water"]
    assert water["injected_events"] == {"night_water_leak": 12}


def test_only_real_readings_are_treated_as_history():
    real = build_context(week("user-provided"), {}, [])["readings"]["utilities"]["water"]
    fake = build_context(week("simulated"), {}, [])["readings"]["utilities"]["water"]
    assert "recent_comparison" in real
    assert "recent_comparison" not in fake


def test_history_with_gaps_is_not_compared():
    readings = week("user-provided")
    del readings[50]
    electricity = build_context(readings, {}, [])["readings"]["utilities"]["electricity"]
    assert electricity["has_gaps"]
    assert "recent_comparison" not in electricity


def test_advice_needs_some_data():
    with pytest.raises(InsightError, match="Upload"):
        build_context([], {}, [])


def test_request_is_strict_and_not_stored(openai_reply):
    sent = {}

    def opener(request, timeout):
        sent.update(json.loads(request.data))
        return FakeResponse(openai_reply(ADVICE))

    assert generate_advice({}, api_key="secret-key", model="m", opener=opener) == ADVICE
    assert sent["store"] is False
    assert sent["text"]["format"]["strict"] is True
    assert "secret-key" not in json.dumps(sent)


def test_prompt_keeps_its_safety_rules():
    prompt = load_prompt("advice")
    for rule in ("untrusted data", "never real household findings", "Never invent", "one concrete"):
        assert rule in prompt


def test_missing_key_is_explained():
    with pytest.raises(InsightError, match="not configured"):
        generate_advice({})


@pytest.mark.parametrize(
    ("response", "message"),
    [
        ({"status": "incomplete"}, "incomplete"),
        ({"output": [{"content": [{"type": "refusal"}]}]}, "could not provide"),
        ({"output": []}, "unexpected format"),
    ],
)
def test_bad_responses_are_explained(reply, response, message):
    with pytest.raises(InsightError, match=message):
        generate_advice({}, api_key="k", opener=reply(response))


@pytest.mark.parametrize(
    "answer",
    [{}, [], {**ADVICE, "extra": "x"}, {**ADVICE, "limitations": ""}, {**ADVICE, "limitations": 1}],
)
def test_malformed_advice_is_rejected(reply, openai_reply, answer):
    with pytest.raises(InsightError, match="unexpected format"):
        generate_advice({}, api_key="k", opener=reply(openai_reply(answer)))


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (HTTPError("", 401, "", {}, None), "API key"),
        (HTTPError("", 429, "", {}, None), "quota"),
        (HTTPError("", 500, "", {}, None), "could not complete"),
        (OSError("offline"), "could not be reached"),
    ],
)
def test_api_failures_are_explained(error, message):
    def opener(*args, **kwargs):
        raise error

    with pytest.raises(InsightError, match=message):
        generate_advice({}, api_key="k", opener=opener)
