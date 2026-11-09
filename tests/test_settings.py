"""Effort and service-tier settings follow the documented gpt-6-astra options."""

import pytest
from conftest import ScriptedClient, read_messages, submit_reply, text_reply
from pydantic import ValidationError

from powerline_agent.api import run_annotation
from powerline_agent.schemas import RunSettings


@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "max"])
def test_documented_effort_values_are_accepted(effort):
    RunSettings(inputs=["x"], run_id="r", effort=effort)


@pytest.mark.parametrize("effort", ["none", "minimal", "extreme"])
def test_unsupported_effort_values_are_refused_before_any_request(effort):
    with pytest.raises(ValidationError):
        RunSettings(inputs=["x"], run_id="r", effort=effort)


@pytest.mark.parametrize("tier", ["ultrafast", "standard", "flex"])
def test_unsupported_service_tiers_are_refused(tier):
    with pytest.raises(ValidationError):
        RunSettings(inputs=["x"], run_id="r", service_tier=tier)


async def test_chosen_effort_and_tier_are_sent(settings):
    settings = settings.model_copy(update={"effort": "xhigh", "service_tier": "default"})
    reply = text_reply()
    reply.service_tier = "default"
    client = ScriptedClient([reply])
    await run_annotation(settings, client=client)
    assert client.requests[0]["reasoning"] == {"effort": "xhigh"}
    assert client.requests[0]["service_tier"] == "default"


async def test_fast_request_served_at_standard_speed_is_reported(settings, target_id):
    downgraded = submit_reply("call_1")
    downgraded.service_tier = "default"
    client = ScriptedClient([downgraded])
    events: list[dict] = []
    await run_annotation(settings, client=client, on_event=events.append)
    changes = [event for event in events if event["event"] == "service_tier.changed"]
    assert [(event["requested"], event["served"]) for event in changes] == [("fast", "default")]
    assert read_messages(settings, target_id)[2]["service_tier"] == "default"


@pytest.mark.parametrize("model", ["gpt-6-astra", "gpt-6.1-sol", "gpt-6.1-terra", "gpt-6-luna"])
def test_documented_models_are_accepted(model):
    RunSettings(inputs=["x"], run_id="r", model=model)


def test_unknown_model_is_refused_before_any_request():
    with pytest.raises(ValidationError):
        RunSettings(inputs=["x"], run_id="r", model="gpt-unknown")


async def test_chosen_model_is_sent(settings):
    settings = settings.model_copy(update={"model": "gpt-6.1-terra"})
    client = ScriptedClient([text_reply()])
    await run_annotation(settings, client=client)
    assert client.requests[0]["model"] == "gpt-6.1-terra"
