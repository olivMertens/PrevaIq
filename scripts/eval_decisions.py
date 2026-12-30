"""Compare deployment aliases on fixed synthetic routing inputs. No claim storage or tools."""

from __future__ import annotations

import asyncio
import json
import time

from openai import OpenAIError

from app.agents.agents import _get_chat_client, close_chat_runtime
from app.agents.decisions import decide_route
from app.config import load_settings

CASES = [
    ("Quelle franchise est prévue par les CG Auto ?", "policy"),
    ("Which exclusions apply under the policy?", "policy"),
    ("Résume les circonstances et la déclaration du tiers.", "analysis"),
    ("Prüfe die eingereichten Rechnungen auf Widersprüche.", "analysis"),
    ("Vérifie si les photos de l'accident ont été falsifiées.", "fraud"),
    ("No fraud investigation. Compare the garage quote to the repair reference.", "auto"),
    ("Où en est mon dossier ?", "auto"),
    ("Show me a dashboard.", "auto"),
]


async def main() -> int:
    settings = load_settings()
    deployment = settings.foundry.decisions_deployment
    if not deployment:
        raise SystemExit(
            "Configure AGENTS_OPENAI_TRANSPORT=v1 and AZURE_OPENAI_DECISIONS_DEPLOYMENT"
        )
    correct = errors = 0
    started = time.perf_counter()
    try:
        client = _get_chat_client(settings).client
        for message, expected in CASES:
            try:
                correct += await decide_route(client, deployment, message) == expected
            except (OpenAIError, TimeoutError, ValueError, TypeError, AttributeError):
                errors += 1
    finally:
        await close_chat_runtime()
    print(
        json.dumps(
            {
                "cases": len(CASES),
                "correct": correct,
                "errors": errors,
                "elapsed_s": round(time.perf_counter() - started, 3),
            }
        )
    )
    return int(correct != len(CASES))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
