"""Talking to Astra: the tool definitions, the request and the saved response."""

import base64
import json
from pathlib import Path
from typing import Any

from langgraph.config import get_stream_writer
from openai import AsyncOpenAI, pydantic_function_tool
from pydantic import BaseModel

from .schemas import GetView, RunSettings, SubmitAnnotations

TOOL_ARGUMENTS: dict[str, type[BaseModel]] = {
    "get_view": GetView,
    "submit_annotations": SubmitAnnotations,
}

TOOL_DEFINITIONS = []
for tool_name, argument_model in TOOL_ARGUMENTS.items():
    definition = pydantic_function_tool(
        argument_model, name=tool_name, description=argument_model.__doc__
    )
    TOOL_DEFINITIONS.append({"type": "function", **definition["function"]})


def to_api_input(message: dict, run_folder: Path, image_detail: str) -> dict:
    """Convert a saved message to Responses input. Image bytes exist only in this request."""
    if message["role"] == "system":
        return {"role": "system", "content": message["text"]}

    if message["role"] == "tool":
        return {
            "type": "function_call_output",
            "call_id": message["call_id"],
            "output": json.dumps(message["output"]),
        }

    content: list[dict] = [{"type": "input_text", "text": message["text"]}]
    for image_path in message["images"]:
        encoded_image = base64.b64encode((run_folder / image_path).read_bytes()).decode()
        content.append(
            {
                "type": "input_image",
                "image_url": f"data:image/png;base64,{encoded_image}",
                "detail": image_detail,
            }
        )
    return {"role": "user", "content": content}


async def call_astra(
    client: AsyncOpenAI, settings: RunSettings, input_items: list[dict], **options: Any
) -> dict:
    """Make one Responses call and return the record to save. Retries belong to the graph."""
    response = await client.responses.create(
        model=settings.model,
        input=input_items,
        reasoning={"effort": settings.effort},
        service_tier=settings.service_tier,
        timeout=settings.request_timeout_seconds,
        **options,
    )

    # OpenAI may serve a Fast request at standard speed and report "default". Keep going,
    # but never let the change pass unnoticed.
    if response.service_tier != settings.service_tier:
        get_stream_writer()(
            {
                "run_id": settings.run_id,
                "event": "service_tier.changed",
                "requested": settings.service_tier,
                "served": response.service_tier,
            }
        )

    usage = response.usage.model_dump(mode="json") if response.usage else None
    output = [item.model_dump(mode="json", exclude_none=True) for item in response.output]
    return {
        "role": "assistant",
        "origin": "model",
        "response_id": response.id,
        "model": response.model,
        "service_tier": response.service_tier,
        "response_status": response.status,
        "usage": usage,
        "output": output,
        "output_text": response.output_text,
    }
