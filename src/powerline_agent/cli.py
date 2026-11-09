"""Command-line interface over the shared package function."""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import get_args

from openai import OpenAIError
from pydantic import ValidationError

from .api import run_annotation
from .schemas import AnnotationError, ReasoningEffort, RunSettings, ServiceTier, SupportedModel


def main() -> None:
    parser = argparse.ArgumentParser(prog="powerline")
    commands = parser.add_subparsers(dest="command", required=True)

    annotate = commands.add_parser("annotate", help="Start or resume an annotation run")
    annotate.add_argument("inputs", nargs="+", type=Path)
    annotate.add_argument("--run-id", required=True)
    annotate.add_argument("--limit", type=int, default=None)
    annotate.add_argument("--knowledge", type=Path, default=Path("dataset"))
    annotate.add_argument(
        "--model",
        choices=get_args(SupportedModel),
        default=RunSettings.model_fields["model"].default,
    )
    annotate.add_argument(
        "--effort",
        choices=get_args(ReasoningEffort),
        default=RunSettings.model_fields["effort"].default,
    )
    annotate.add_argument(
        "--service-tier",
        choices=get_args(ServiceTier),
        default=RunSettings.model_fields["service_tier"].default,
        help="fast costs twice the standard (default) rate",
    )
    annotate.add_argument(
        "--allow-hosted", action="store_true", help="Send images to the OpenAI API"
    )
    arguments = parser.parse_args()

    def print_event(event: dict) -> None:
        print(json.dumps(event), flush=True)

    try:
        settings = RunSettings(
            inputs=arguments.inputs,
            run_id=arguments.run_id,
            image_limit=arguments.limit,
            knowledge_dir=arguments.knowledge,
            model=arguments.model,
            effort=arguments.effort,
            service_tier=arguments.service_tier,
            allow_hosted=arguments.allow_hosted,
        )
        result = asyncio.run(run_annotation(settings, on_event=print_event))
    except KeyboardInterrupt:
        sys.exit("Cancelled. Re-run the same command to resume.")
    except AnnotationError as error:
        sys.exit(f"Error: {error}")
    except ValidationError as error:
        sys.exit(f"Invalid settings ({error.error_count()} problems)")
    except OpenAIError as error:
        sys.exit(f"OpenAI request failed ({type(error).__name__}). Re-run to resume.")
    print(json.dumps(result, indent=2))
