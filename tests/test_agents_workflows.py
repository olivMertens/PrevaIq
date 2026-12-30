"""Regression tests locking WorkbenchIQ agent + workflow contracts.

These are pure-construction / pure-function tests — no network, no live LLM.
CI runs ruff + import-check only (not pytest), so these act as local contract
locks. They exist to catch silent regressions in:

* ``_resp_text`` — the AgentResponse text-extraction shim (simplified in PR #20).
* ``_sanitize_refusal`` / ``_contains_refusal`` — the ``> ⚠️`` refusal marker the
  frontend renders as Markdown inside ``steps[].text``.
* ``_build_chat_client`` — chat-client construction on BOTH auth paths. This is the
  test that would have caught the ``model_id=`` → ``model=`` regression the 1.9
  framework bump exposed on the api-key path.
* The workflow result dict shape ``{workflow, status, steps:[{agent, text}], summary}``
  consumed verbatim by the frontend.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx2 as httpx
import pytest
from openai import AsyncOpenAI
from agent_framework import MCPStreamableHTTPTool
from agent_framework.openai import OpenAIChatClient

from app.agents import fraud_evidence
from app.agents import tools as agent_tools
from app.agents import workflows as wf
from app.agents.agents import (
    _agent_options,
    _build_chat_client,
    _create_agent,
    create_webiq_tool,
)
from app.agents.workflows import _contains_refusal, _resp_text, _sanitize_refusal
from app.config import load_settings
from app.jurisdiction import Jurisdiction
from app.languages import language_instruction, localized_message
from app.storage import ApplicationMetadata, StoredFile, fraud_source_revision

_MISSING = object()


@pytest.fixture(autouse=True)
def _clear_webiq_cache():
    agent_tools._webiq_cache.clear()
    yield
    agent_tools._webiq_cache.clear()


class _FakeResp:
    """Stand-in for AgentResponse with a controllable ``.text`` and known ``str()``."""

    def __init__(self, text=_MISSING):
        if text is not _MISSING:
            self.text = text

    def __str__(self) -> str:
        return "STR_FALLBACK"


# ── _resp_text: 5 shapes + None ──────────────────────────────────────────────


def test_resp_text_returns_text_when_present():
    assert _resp_text(_FakeResp("hello")) == "hello"


def test_resp_text_never_leaks_object_repr():
    for resp in (_FakeResp("   "), _FakeResp(), _FakeResp(None), _FakeResp(""), None):
        assert _resp_text(resp) == ""


# ── Refusal handling / UI marker ─────────────────────────────────────────────


def test_sanitize_refusal_truncates_and_flags():
    text = "Voici l'analyse structurée.\n\nI'm sorry, but I cannot assist with that request."
    out = _sanitize_refusal(text, agent_name="ExtractAgent")
    assert "I'm sorry" not in out
    assert "cannot assist" not in out
    assert "⚠️" in out  # frontend renders this Markdown blockquote marker
    assert "requires_human_review: true" in out
    assert out.startswith("Voici l'analyse structurée.")


def test_sanitize_refusal_passthrough_when_clean():
    text = "Analyse complète. Aucun refus détecté."
    assert _sanitize_refusal(text) == text


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("en", "manual review"),
        ("fr", "revue manuelle"),
        ("de", "manuelle Prüfung"),
        ("de-CH", "manuelle Prüfung"),
    ],
)
def test_sanitize_refusal_localizes_review_marker(language, expected):
    text = "Structured analysis.\n\nI'm sorry, but I cannot assist with that request."
    assert expected in _sanitize_refusal(text, language=language)


def test_contains_refusal_detects_en_and_fr():
    assert _contains_refusal("I'm sorry, but I cannot assist")
    assert _contains_refusal("Je suis désolé, mais je ne peux pas vous aider")
    assert not _contains_refusal("Analyse normale, recommandation documentée.")


# ── _build_chat_client: both auth paths (model_id regression guard) ──────────


def _base_openai_env(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "x" * 40)


@pytest.mark.parametrize("entra", [True, False])
def test_decisions_v1_wire_request(monkeypatch, entra):
    from app.agents.decisions import decide_route

    _base_openai_env(monkeypatch)
    monkeypatch.setenv("AGENTS_OPENAI_TRANSPORT", "v1")
    monkeypatch.setenv("AZURE_OPENAI_USE_AZURE_AD", str(entra))
    monkeypatch.setenv("AZURE_OPENAI_DECISIONS_DEPLOYMENT", "router")
    monkeypatch.setattr("azure.identity.get_bearer_token_provider", lambda *args: lambda: "fresh")
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "model": "router",
                "answers": [
                    {"type": "choice", "name": "route", "choice": "policy", "confidence": 0.96}
                ],
            },
        )

    monkeypatch.setattr(
        "openai.DefaultAsyncHttpxClient",
        lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(respond), **kwargs),
    )

    async def run():
        settings = load_settings()
        async with _build_chat_client(settings).client as client:
            return await decide_route(client, settings.foundry.decisions_deployment, "Exclusions ?")

    assert asyncio.run(run()) == "policy"
    (request,) = requests
    assert str(request.url) == "https://example.openai.azure.com/openai/v1/decisions"
    assert request.headers["authorization"] == "Bearer " + ("fresh" if entra else "x" * 40)
    payload = json.loads(request.content)
    assert payload["model"] == "router" and payload["input"] == "Exclusions ?"
    assert {c["value"] for c in payload["questions"][0]["choices"]} == {
        "auto",
        "analysis",
        "policy",
        "fraud",
    }


@pytest.mark.parametrize(
    "answer",
    [
        {"type": "refusal"},
        {"type": "choice", "choice": "analysis", "confidence": 0.35},
    ],
)
def test_decisions_abstain(answer):
    from unittest.mock import MagicMock
    from app.agents.decisions import decide_route

    client = MagicMock()
    client.with_options.return_value.decisions.create = AsyncMock(
        return_value=SimpleNamespace(answers=[SimpleNamespace(name="route", **answer)])
    )
    assert asyncio.run(decide_route(client, "router", "Bonjour")) == "auto"
    client.with_options.assert_called_once_with(max_retries=0)


def test_auto_routing_timeout_and_explicit_mode_precedence(monkeypatch):
    from app.agents import agents, decisions
    from app.agents.api_integration import agent_chat

    _base_openai_env(monkeypatch)
    monkeypatch.setenv("AGENTS_OPENAI_TRANSPORT", "v1")
    monkeypatch.setenv("AZURE_OPENAI_DECISIONS_DEPLOYMENT", "router")
    settings = load_settings()
    router = AsyncMock(side_effect=["fraud", TimeoutError])
    agent = SimpleNamespace(run=AsyncMock(return_value="Response"))
    monkeypatch.setattr(decisions, "decide_route", router)
    monkeypatch.setattr(agents, "_get_chat_client", lambda *_: SimpleNamespace(client="client"))
    monkeypatch.setattr(agents, "_create_agent", lambda *args, **kwargs: agent)
    monkeypatch.setattr(agents, "create_chat_agent", AsyncMock(return_value=agent))
    monkeypatch.setattr(agent_tools, "get_application_summary", lambda **kwargs: "Not for routing")
    fraud_calls = []

    def check_photos(**kwargs):
        fraud_calls.append(kwargs)
        return json.dumps(
            {
                "overall_assessment": {"overall_fraud_risk": "LOW"},
                "declaration_verification": {
                    "declaration_match": {"clarification_questions": ["Quel véhicule ?"]},
                    "visual_observations": {"cause_indicators": "Angle hors champ."},
                },
            }
        )

    monkeypatch.setattr(agent_tools, "analyze_image_fraud", check_photos)

    async def exercise():
        explicit = await agent_chat(settings, "case", "Fraude photo ?", agent_type="policy")
        assert explicit["agent"]["name"] == "PolicyAgent"
        fraud = await agent_chat(settings, "case", "Vérifie ceci", agent_type="fraud")
        assert fraud["agent"]["name"] == "FraudDetectionAgent"
        assert "Quel véhicule ?" in fraud["response"] and "Angle hors champ." in fraud["response"]
        router.assert_not_awaited()
        routed = await agent_chat(settings, "case", "Sind die Aufnahmen echt?")
        assert routed["agent"]["name"] == "FraudDetectionAgent"
        assert len(fraud_calls) == 2
        assert all(
            c["application_id"] == "case" and not c.get("declaration_text") for c in fraud_calls
        )
        router.assert_awaited_once_with("client", "router", "Sind die Aufnahmen echt?")
        fallback = await agent_chat(
            settings, "case", "Pas de fraude photo, combien coûte la réparation ?"
        )
        assert fallback["agent"]["name"] == "ChatAgent"
        assert router.await_count == 2

    asyncio.run(exercise())


def test_chat_model_cannot_replace_uploaded_evidence(monkeypatch):
    from app.agents import agents

    _base_openai_env(monkeypatch)
    monkeypatch.setattr(agents, "_get_chat_client", lambda *_: object())
    monkeypatch.setattr(agents, "_create_agent", lambda *args, **kwargs: kwargs)
    monkeypatch.setattr(agents, "_analyze_image_fraud", lambda app_id, **kwargs: (app_id, kwargs))
    agent = asyncio.run(agents.create_chat_agent(load_settings(), language="fr"))
    check = next(t for t in agent["tools"] if getattr(t, "__name__", "") == "analyze_image_fraud")
    with pytest.raises(TypeError):
        check("case", declaration_text="La photo a-t-elle été retouchée ?")
    app_id, options = check("case", filename="voiture.jpg")
    assert app_id == "case" and options["language"] == "fr" and "declaration_text" not in options


def test_build_chat_client_api_key_path(monkeypatch):
    """use_azure_ad=false must construct an OpenAIChatClient.

    Before the fix this raised ``TypeError: unexpected keyword argument 'model_id'``.
    """
    _base_openai_env(monkeypatch)
    monkeypatch.setenv("AZURE_OPENAI_USE_AZURE_AD", "false")
    settings = load_settings()
    client = _build_chat_client(settings, "chat")
    assert isinstance(client, OpenAIChatClient)


def test_build_chat_client_azure_ad_path(monkeypatch):
    """use_azure_ad=true must construct an OpenAIChatClient (lazy credential, no network)."""
    _base_openai_env(monkeypatch)
    monkeypatch.setenv("AZURE_OPENAI_USE_AZURE_AD", "true")
    settings = load_settings()
    client = _build_chat_client(settings, "chat")
    assert isinstance(client, OpenAIChatClient)


def test_azure_token_provider_is_awaitable(monkeypatch):
    _base_openai_env(monkeypatch)
    monkeypatch.setenv("AZURE_OPENAI_USE_AZURE_AD", "true")
    monkeypatch.setattr(
        "azure.identity.get_bearer_token_provider", lambda *args: lambda: "test-token"
    )
    client = _build_chat_client(load_settings(), "chat")
    assert asyncio.run(client.client._azure_ad_token_provider()) == "test-token"


def test_chat_defaults_to_primary_without_assuming_deployment_alias(monkeypatch):
    _base_openai_env(monkeypatch)
    monkeypatch.delenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_CHAT_MODEL_NAME", raising=False)
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT_NAME", "insurance-mini")
    monkeypatch.setenv("AZURE_OPENAI_MODEL_NAME", "gpt-5.4-mini")
    settings = load_settings()
    assert settings.openai.get_deployment("chat") == ("insurance-mini", "gpt-5.4-mini")
    assert _agent_options(settings) == {"reasoning": {"effort": "low"}}
    assert settings.openai.chat_reasoning_effort == "none"
    assert _agent_options(settings, effort=settings.openai.chat_reasoning_effort) == {
        "reasoning": {"effort": "none"}
    }


def test_invalid_agent_reasoning_effort_is_rejected(monkeypatch):
    _base_openai_env(monkeypatch)
    monkeypatch.setenv("AZURE_OPENAI_MODEL_NAME", "gpt-5.4-mini")
    with pytest.raises(ValueError):
        _agent_options(load_settings(), effort="turbo")


def test_non_reasoning_model_does_not_receive_reasoning_options():
    assert _agent_options(_fake_settings()) == {}


def test_chat_completions_rollback_flag(monkeypatch):
    from agent_framework.openai import OpenAIChatCompletionClient

    _base_openai_env(monkeypatch)
    monkeypatch.setenv("AZURE_OPENAI_USE_AZURE_AD", "false")
    monkeypatch.setenv("AZURE_OPENAI_MODEL_NAME", "gpt-5.4-mini")
    monkeypatch.setenv("AGENTS_OPENAI_API", "chat_completions")
    settings = load_settings()
    assert isinstance(_build_chat_client(settings, "chat"), OpenAIChatCompletionClient)
    assert _agent_options(settings) == {"reasoning_effort": "low"}


def test_reasoning_low_reaches_responses_request(monkeypatch):
    _base_openai_env(monkeypatch)
    monkeypatch.setenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME", "insurance-mini")
    monkeypatch.setenv("AZURE_OPENAI_CHAT_MODEL_NAME", "gpt-5.4-mini")
    monkeypatch.setenv("AZURE_OPENAI_REASONING_EFFORT", "low")
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "resp_test",
                "object": "response",
                "created_at": 1,
                "status": "completed",
                "model": "gpt-5.4-mini",
                "output": [
                    {
                        "id": "msg_test",
                        "type": "message",
                        "role": "assistant",
                        "status": "completed",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "Analyse disponible.",
                                "annotations": [],
                            }
                        ],
                    }
                ],
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as transport:
            client = OpenAIChatClient(
                model="insurance-mini",
                async_client=AsyncOpenAI(
                    api_key="test",
                    http_client=transport,
                ),
            )
            agent = _create_agent(
                client,
                name="Test",
                instructions="Respond briefly.",
                default_options=_agent_options(load_settings()),
            )
            result = await agent.run("Bonjour")
            assert result.text == "Analyse disponible."

    asyncio.run(run())
    assert requests[0]["model"] == "insurance-mini"
    assert requests[0]["reasoning"] == {"effort": "low"}


def test_webiq_tool_is_absent_without_key(monkeypatch):
    _base_openai_env(monkeypatch)
    monkeypatch.delenv("WEBIQ_API_KEY", raising=False)
    assert create_webiq_tool(load_settings()) is None


def test_webiq_tool_scopes_key_and_tools(monkeypatch):
    _base_openai_env(monkeypatch)
    monkeypatch.setenv("WEBIQ_API_KEY", "test-webiq-key")
    tool = create_webiq_tool(load_settings())
    assert isinstance(tool, MCPStreamableHTTPTool)
    assert tool.url == "https://api.microsoft.ai/v3/mcp"
    assert tool._static_headers == {"x-apikey": "test-webiq-key"}
    assert set(tool.allowed_tools) == {"web", "news", "browse"}
    assert not tool.is_connected


def test_webiq_mcp_runtime_dependencies_are_installed():
    # MAF MCP tools open sessions with the MCP v2 client and recover them with tenacity;
    # with an older mcp or without tenacity every Web IQ call fails at connection time.
    import mcp
    import tenacity

    assert hasattr(mcp, "Client")
    assert tenacity.AsyncRetrying


def test_web_tool_resolution_prefers_webiq_when_configured(monkeypatch):
    from app.agents.tools import resolve_web_tool, webiq_search

    _base_openai_env(monkeypatch)
    monkeypatch.delenv("WEBIQ_API_KEY", raising=False)
    assert resolve_web_tool(load_settings()) is webiq_search
    monkeypatch.setenv("WEBIQ_API_KEY", "test-webiq-key")
    assert resolve_web_tool(load_settings()) is webiq_search


class _FakeWebIqFunction:
    name = "webiq_web"

    def __init__(self, response):
        self.response = response
        self.arguments = None

    def parameters(self):
        return {
            "properties": {
                "query": {},
                "maxResults": {},
                "language": {},
                "region": {},
                "contentFormat": {},
                "maxLength": {},
            }
        }

    async def invoke(self, *, arguments):
        self.arguments = arguments
        if isinstance(self.response, BaseException):
            raise self.response
        return self.response


class _FakeWebIqTool:
    def __init__(self, function):
        self.functions = [function]

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False


@pytest.mark.parametrize("language", ["de-DE", "de-CH"])
def test_webiq_search_localizes_request_and_preserves_source(monkeypatch, language):
    from app.agents.tools import webiq_search

    function = _FakeWebIqFunction(
        [
            SimpleNamespace(
                text=json.dumps(
                    {
                        "webResults": [
                            {
                                "title": "Décret français",
                                "url": "https://example.test/decret",
                                "content": "Citation source française inchangée.",
                            }
                        ]
                    }
                )
            )
        ]
    )
    monkeypatch.setattr(
        "app.agents.tools.create_webiq_tool", lambda settings: _FakeWebIqTool(function)
    )

    result = asyncio.run(webiq_search("Hochwasser Nîmes", language=language))

    assert function.arguments["language"] == "de"
    assert function.arguments["region"] == "FR"
    assert "Quelle: https://example.test/decret" in result
    assert "Citation source française inchangée." in result


def test_webiq_search_localizes_missing_configuration(monkeypatch):
    from app.agents.tools import webiq_search

    monkeypatch.setattr("app.agents.tools.create_webiq_tool", lambda settings: None)

    result = asyncio.run(webiq_search("test", language="de"))

    assert result == "Web-Intelligenz ist nicht verfügbar, da Web IQ nicht konfiguriert ist."


@pytest.mark.parametrize("failure", [PermissionError("denied"), asyncio.TimeoutError()])
def test_webiq_search_localizes_runtime_failures(monkeypatch, failure):
    from app.agents.tools import webiq_search

    function = _FakeWebIqFunction(failure)
    monkeypatch.setattr(
        "app.agents.tools.create_webiq_tool", lambda settings: _FakeWebIqTool(function)
    )

    result = asyncio.run(webiq_search("test", language="en"))

    assert result == "Web intelligence is temporarily unavailable."


def test_webiq_search_caches_successful_results_only(monkeypatch):
    from app.agents.tools import webiq_search

    payload = {"webResults": [{"title": "Météo", "url": "https://example.test/m", "content": "x"}]}
    calls = []

    class _CountingFunction(_FakeWebIqFunction):
        async def invoke(self, *, arguments):
            calls.append(arguments["query"])
            return await super().invoke(arguments=arguments)

    good = _CountingFunction([SimpleNamespace(text=json.dumps(payload))])
    monkeypatch.setattr("app.agents.tools.create_webiq_tool", lambda s: _FakeWebIqTool(good))
    first = asyncio.run(webiq_search("météo Bordeaux 27 mars 2026", language="fr"))
    second = asyncio.run(webiq_search("  Météo  Bordeaux 27 mars 2026 ", language="fr"))
    assert first == second and "https://example.test/m" in first
    assert len(calls) == 1

    failing = _CountingFunction(PermissionError("throttled"))
    monkeypatch.setattr("app.agents.tools.create_webiq_tool", lambda s: _FakeWebIqTool(failing))
    for _ in range(2):
        asyncio.run(webiq_search("arrêté catastrophe naturelle Albi", language="fr"))
    assert calls[1:] == ["arrêté catastrophe naturelle Albi"] * 2


@pytest.mark.parametrize(
    ("lieu", "adresse", "ville", "expected"),
    [
        ("42 rue des Vignobles, 33000 Bordeaux - cave et sous-sol", "", "", "Bordeaux"),
        ("10 Chemin de Falgarde, 81000 Albi — Cave + RDC", "", "", "Albi"),
        ("Cave de la maison, 42 rue des Vignobles, 33000 Bordeaux", "", "", "Bordeaux"),
        ("", "12 rue Paradis, 13001 Marseille 1er", "", "Marseille"),
        ("", "", "33000 BORDEAUX CEDEX", "BORDEAUX"),
        ("Autoroute A7, sortie 15", "", "Saint-Étienne", "Saint-Étienne"),
        ("Autoroute A7, sortie 15", "", "", ""),
        ("Carrefour rue Ernest Renan, Issy-les-Moulineaux", "", "", "Issy-les-Moulineaux"),
        ("Parking du centre commercial, devant la boulangerie", "", "", ""),
        ("Collision au carrefour, Rue Victor Hugo", "", "", ""),
    ],
)
def test_search_place_keeps_only_the_municipality(lieu, adresse, ville, expected):
    assert agent_tools._search_place(lieu, adresse, ville) == expected


@pytest.mark.parametrize(
    ("lieu", "adresse", "ville", "expected"),
    [
        ("Kakaogasse 7, 8400 Winterthur", "", "", "Winterthur"),
        ("", "Kakaogasse 7, CH-8400 Winterthur ZH", "", "Winterthur"),
        ("", "Marktgasse 12, 9000 St. Gallen", "", "St. Gallen"),
        ("Laden und Atelier (8400 Winterthur)", "", "", "Winterthur"),
        ("Unwetter vom 28.08.2026 Winterthur", "", "", ""),
        ("Schaden 1'697'400 CHF", "", "Winterthur", "Winterthur"),
    ],
)
def test_search_place_reads_swiss_postcodes(lieu, adresse, ville, expected):
    assert agent_tools._search_place(lieu, adresse, ville, country="CH") == expected


def test_claim_search_place_detects_a_swiss_claim():
    app_md = SimpleNamespace(
        extracted_fields={
            "llm_extracted:LieuSinistre": {"value": "Laden und Atelier, Kakaogasse 7"},
            "cu_extracted:AdresseAssure": {"value": "Kakaogasse 7, 8400 Winterthur"},
            "MontantEstime": "CHF 1'697'400.00",
        }
    )

    assert agent_tools._claim_search_place(app_md) == "Winterthur"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("28.08.2026", ("28. August 2026", "August 2026")),
        ("2026-03-01", ("1. März 2026", "März 2026")),
        ("unbekannt", ("", "")),
    ],
)
def test_german_date_writes_dates_for_search(value, expected):
    assert agent_tools._german_date(value) == expected


def test_claim_search_place_reads_prefixed_extracted_fields():
    app_md = SimpleNamespace(
        extracted_fields={
            "llm_extracted:LieuSinistre": {"value": "Cave, 42 rue des Vignobles"},
            "cu_extracted:AdresseAssure": {"value": "42 rue des Vignobles, 33000 Bordeaux"},
            "Ville": "Mérignac",
        }
    )

    assert agent_tools._claim_search_place(app_md) == "Bordeaux"
    assert agent_tools._claim_search_place(SimpleNamespace(extracted_fields={})) == ""


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("27/03/2026", ("27 mars 2026", "mars 2026")),
        ("2025-10-28", ("28 octobre 2025", "octobre 2025")),
        ("1/8/2025", ("1 août 2025", "août 2025")),
        ("non spécifiée", ("", "")),
        ("31/13/2026", ("", "")),
    ],
)
def test_french_date_writes_dates_for_search(value, expected):
    assert agent_tools._french_date(value) == expected


def _fraud_settings():
    return SimpleNamespace(
        openai=SimpleNamespace(),
        fraud_detection=SimpleNamespace(deployment_name="fraud", model_name="fraud-model"),
    )


def test_claim_web_intelligence_builds_contextual_french_queries(monkeypatch):
    searches, prompts = [], []

    async def fake_search(query, news=False, language="en", region="FR"):
        searches.append((query, news, language, region))
        return f"### Résultat\nSource: https://example.test/{len(searches)}\nPassage"

    def fake_completion(settings, messages, **kwargs):
        prompts.append(messages)
        return {"content": '{"event_verified": true, "findings": [], "overall_assessment": "ok"}'}

    monkeypatch.setattr(agent_tools, "webiq_search", fake_search)
    monkeypatch.setattr("app.openai_client.chat_completion", fake_completion)

    result = agent_tools._run_webiq_intelligence(
        _fraud_settings(),
        claim_date="27/03/2026",
        claim_location=agent_tools._search_place(
            "42 rue des Vignobles, 33000 Bordeaux - cave et sous-sol",
            "42 rue des Vignobles, 33000 Bordeaux",
        ),
        claim_nature="Dégâts des eaux - infiltration suite à tempête",
        claim_type="habitation_claims",
        declared_amount="4 500 €",
        language="en",
    )

    assert searches == [
        ("météo Bordeaux 27 mars 2026 pluie vent orage", False, "fr", "FR"),
        ("arrêté catastrophe naturelle Bordeaux mars 2026", False, "fr", "FR"),
        ("Dégâts des eaux infiltration suite à tempête Bordeaux 27 mars 2026", True, "fr", "FR"),
    ]
    assert not any("rue" in query or "42" in query for query, *_ in searches)
    assert result["search_queries"] == [query for query, *_ in searches]
    assert result["search_region"] == "FR"
    assert result["source_urls"] == [f"https://example.test/{i}" for i in (1, 2, 3)]
    assert language_instruction("en") in prompts[0][0]["content"]
    assert "Suisse" not in prompts[0][1]["content"]


_SWISS_GERMAN = Jurisdiction(country="CH", language="de", currency="CHF", postal_code="8400")
_SWISS_FRENCH = Jurisdiction(country="CH", language="fr", currency="CHF", postal_code="1003")


@pytest.mark.parametrize(
    ("jurisdiction", "place", "date", "nature", "perils", "expected"),
    [
        (
            _SWISS_GERMAN,
            "Winterthur",
            "28.08.2026",
            "Hagel / Sturm (Elementarschaden)",
            (),
            [
                ("Unwetter Winterthur 28. August 2026 Hagel Sturm", False, "de", "CH"),
                ("Hagel Sturm Winterthur August 2026 Schäden", False, "de", "CH"),
                ("Hagel Sturm Winterthur 28. August 2026", True, "de", "CH"),
            ],
        ),
        (
            # A French declaration in German-speaking Switzerland: the profile's peril codes
            # give the German search words.
            _SWISS_GERMAN,
            "Winterthur",
            "28/08/2026",
            "Grêle / tempête (dommage élémentaire)",
            ("storm", "hail"),
            [
                ("Unwetter Winterthur 28. August 2026 Hagel Sturm", False, "de", "CH"),
                ("Hagel Sturm Winterthur August 2026 Schäden", False, "de", "CH"),
                ("Hagel Sturm Winterthur 28. August 2026", True, "de", "CH"),
            ],
        ),
        (
            _SWISS_FRENCH,
            "Lausanne",
            "2026-06-14",
            "Grêle",
            ("hail",),
            [
                ("intempéries Lausanne 14 juin 2026 grêle orage", False, "fr", "CH"),
                ("Grêle Lausanne juin 2026 dégâts", False, "fr", "CH"),
                ("Grêle Lausanne 14 juin 2026", True, "fr", "CH"),
            ],
        ),
    ],
)
@pytest.mark.parametrize("output_language", ["en", "de-CH"])
def test_claim_web_intelligence_searches_swiss_sources_without_catnat(
    monkeypatch, jurisdiction, place, date, nature, perils, expected, output_language
):
    searches, prompts = [], []

    async def fake_search(query, news=False, language="en", region="FR"):
        searches.append((query, news, language, region))
        return f"### Treffer\nQuelle: https://example.test/{len(searches)}\nPassage"

    def fake_completion(settings, messages, **kwargs):
        prompts.append(messages)
        return {"content": '{"event_verified": true, "findings": [], "overall_assessment": "ok"}'}

    monkeypatch.setattr(agent_tools, "webiq_search", fake_search)
    monkeypatch.setattr("app.openai_client.chat_completion", fake_completion)

    result = agent_tools._run_webiq_intelligence(
        _fraud_settings(),
        claim_date=date,
        claim_location=place,
        claim_nature=nature,
        claim_type="habitation_claims",
        declared_amount="CHF 1'697'400.00",
        language=output_language,
        jurisdiction=jurisdiction,
        perils=perils,
    )

    assert searches == expected
    assert not any("catastrophe" in query.lower() for query, *_ in searches)
    assert result["search_region"] == "CH"
    assert result["source_urls"] == [f"https://example.test/{i}" for i in (1, 2, 3)]
    assert "Suisse" in prompts[0][1]["content"]
    assert language_instruction(output_language) in prompts[0][0]["content"]


def test_webiq_search_region_is_sent_and_part_of_the_cache_key(monkeypatch):
    from app.agents.tools import webiq_search

    payload = {"webResults": [{"title": "Hagel", "url": "https://example.test/h", "content": "x"}]}
    calls = []

    class _RecordingFunction(_FakeWebIqFunction):
        async def invoke(self, *, arguments):
            calls.append((arguments["query"], arguments["region"]))
            return await super().invoke(arguments=arguments)

    function = _RecordingFunction([SimpleNamespace(text=json.dumps(payload))])
    monkeypatch.setattr("app.agents.tools.create_webiq_tool", lambda s: _FakeWebIqTool(function))

    query = "Unwetter Winterthur 28. August 2026 Hagel Sturm"
    asyncio.run(webiq_search(query, language="de", region="ch"))
    asyncio.run(webiq_search(query, language="de", region="CH"))
    asyncio.run(webiq_search(query, language="de"))
    asyncio.run(webiq_search(query, language="de", region="XX"))

    assert calls == [(query, "CH"), (query, "FR")]


def test_claim_web_intelligence_skips_search_without_municipality(monkeypatch):
    async def forbidden_search(*args, **kwargs):
        raise AssertionError("no generic web search without a municipality")

    monkeypatch.setattr(agent_tools, "webiq_search", forbidden_search)

    result = agent_tools._run_webiq_intelligence(
        _fraud_settings(),
        claim_date="29/01/2026",
        claim_location="",
        claim_nature="Collision / frottement latéral",
        claim_type="automotive_claims",
        declared_amount="non spécifié",
        language="de",
    )

    assert result["skipped"] == "missing_location"
    assert result["overall_assessment"] == localized_message("webiq_missing_location", "de")
    assert result["source_urls"] == [] and result["event_verified"] is None


# ── Workflow result-dict shape (UI data contract) ────────────────────────────


def _fraud_result(risk="LOW", score=0.12, **overall):
    return {
        "overall_assessment": {"overall_fraud_risk": risk, "risk_score": score, **overall},
        "image_analyses": [
            {"filename": "photo.jpg", "is_likely_authentic": True, "authenticity_score": 0.9}
        ],
        "analysis_timestamp": "2026-12-01T10:00:00+00:00",
    }


def _stub_workflow(monkeypatch, run, *, claim=None, fraud=None):
    """Stub agents, context, claim loading and the fraud pipeline of the workflow graphs."""
    monkeypatch.setattr(wf, "_cached_agent", lambda *a, **k: k["name"])
    monkeypatch.setattr(wf, "_run_agent_with_refusal_retry", run)

    async def _context(app_id, *, customer_history=False):
        return "Assuré : Marie Lefevre"

    async def _claim(settings, app_id):
        return claim

    def _pipeline(settings, app_id, language):
        return fraud_evidence.FraudEvidence(fraud_evidence.PIPELINE, _fraud_result())

    monkeypatch.setattr(wf, "_read_context", _context)
    monkeypatch.setattr(wf, "_load_claim", _claim)
    monkeypatch.setattr(fraud_evidence, "run_fraud_evidence", fraud or _pipeline)


def _claim_md(*, persona="automotive_claims", files=("photo.jpg",), fraud=None, fields=None):
    return ApplicationMetadata(
        id="APP-1",
        created_at="2026-12-01T09:00:00+00:00",
        external_reference=None,
        status="completed",
        files=[StoredFile(filename=name, path=f"APP-1/files/{name}") for name in files],
        persona=persona,
        document_markdown="constat amiable",
        extracted_fields=fields,
        fraud_analysis=fraud,
    )


def test_express_workflow_result_shape(monkeypatch):
    """create_express_workflow must return {workflow,status,steps[{agent,text}],summary}."""
    prompts = {}

    async def _fake_run(agent, prompt, *, agent_name, language="en", max_retries=1):
        prompts[agent_name] = prompt
        return f"[{agent_name}] canned analysis"

    _stub_workflow(monkeypatch, _fake_run)
    result = asyncio.run(wf.create_express_workflow(object(), "APP-1"))

    assert result["workflow"] == "express"
    assert result["status"] == "completed"
    assert [s["agent"] for s in result["steps"]] == ["ExtractAgent", "PolicyAgent", "DecisionAgent"]
    for step in result["steps"]:
        assert set(step) == {"agent", "text"}
    assert result["summary"] == "[DecisionAgent] canned analysis"
    assert "Marie Lefevre" in prompts["ExtractAgent"]
    assert "[PolicyAgent] canned analysis" in prompts["DecisionAgent"]


@pytest.mark.parametrize(
    "factory", [wf.create_express_workflow, wf.create_complet_workflow, wf.create_fraud_workflow]
)
def test_motor_workflows_share_reference_and_cannot_drop_required_review(monkeypatch, factory):
    from app.claims import api

    prompts = {}
    reads = []
    claim = _claim_md(files=(), fields={"VehicleType": {"value": "motorcycle"}})
    claim.llm_outputs = {
        "damage_areas": [
            {"location": "front", "parts": ["fork"]},
            {"location": "right_side", "parts": ["frame"]},
        ]
    }

    def reference(app_id):
        reads.append(app_id)
        return api.repair_estimate_for_metadata(claim)

    async def run(agent, prompt, *, agent_name, language="en", max_retries=1):
        prompts[agent_name] = prompt
        return "No review marker from this agent"

    _stub_workflow(monkeypatch, run, claim=claim)
    monkeypatch.setattr(api, "repair_estimate_for_claim", reference)
    result = asyncio.run(factory(object(), "APP-1", "automotive_claims"))
    assert result["status"] == "needs_review"
    assert reads == ["APP-1"]
    synthesis = prompts[result["steps"][-1]["agent"]]
    assert '"motorcycle"' in synthesis and '"fork"' in synthesis
    assert '"inspection_required"' in synthesis and '"settlement": null' in synthesis


def test_complet_runs_four_branches_concurrently_and_degrades(monkeypatch):
    # Wait for the fraud sub-workflow too, without assuming a scheduler latency.
    all_running = threading.Event()
    branches = threading.Barrier(4, action=all_running.set, timeout=5)

    async def _fake_run(agent, prompt, *, agent_name, language="en", max_retries=1):
        if agent_name != "RiskAgent":
            await asyncio.to_thread(branches.wait)
        return f"[{agent_name}] ok"

    def _failing_pipeline(settings, app_id, language):
        branches.wait()
        raise RuntimeError("vision unavailable")

    _stub_workflow(monkeypatch, _fake_run, fraud=_failing_pipeline)
    result = asyncio.run(wf.create_complet_workflow(object(), "APP-1"))

    assert all_running.is_set()
    steps = {s["agent"]: s["text"] for s in result["steps"]}
    assert list(steps) == [
        "ExtractAgent",
        "AnalysisAgent",
        "FraudAgent",
        "PolicyAgent",
        "RiskAgent",
    ]
    assert "requires_human_review: true" in steps["FraudAgent"]
    assert "vision unavailable" not in steps["FraudAgent"]
    assert result["status"] == "needs_review"
    assert result["summary"] == "[RiskAgent] ok"


def test_revised_structured_photo_evidence_invalidates_stored_fraud_check():
    claim = _claim_md(fraud=_fraud_result())
    fields = {"VehicleType": "scooter", "DamageAreas": [{"parts": ["fork"]}]}
    claim.markdown_pages = [{"file": "photo.jpg", "image_analysis": {"fields": fields}}]
    claim.fraud_analysis["source_revision"] = fraud_source_revision(claim)
    assert fraud_evidence.current_fraud_analysis(claim) is not None
    fields["VehicleType"] = "motorcycle"
    assert fraud_evidence.current_fraud_analysis(claim) is None


def test_a_corrected_page_invalidates_the_report_even_with_stale_combined_markdown():
    claim = _claim_md(files=("photo.jpg", "message.pdf"), fraud=_fraud_result())
    claim.markdown_pages = [{"file": "message.pdf", "markdown": "Feu ARG"}]
    claim.fraud_analysis["source_revision"] = fraud_source_revision(claim)
    assert fraud_evidence.current_fraud_analysis(claim)
    claim.markdown_pages[0]["markdown"] += "\nDésolé, je voulais dire ARD."
    assert fraud_evidence.current_fraud_analysis(claim) is None


def test_material_question_requests_review_without_a_fraud_referral():
    result = _fraud_result()
    question = "Sur quelle voiture avez-vous relevé la rayure ?"
    result["declaration_verification"] = {
        "overall_consistent": None,
        "consistency_score": None,
        "clarification_questions": [question],
    }
    evidence = fraud_evidence.FraudEvidence(fraud_evidence.STORED, result)
    text = fraud_evidence.render_fraud_evidence(evidence, "fr")
    assert fraud_evidence.needs_review(result)
    assert "pas de transmission au SIU" in text and "comparaison non concluante" in text
    assert question in text and "non concluante (" not in text


def test_complet_reuses_a_current_fraud_analysis_without_running_the_pipeline(monkeypatch):
    stored = _fraud_result("MODERATE", 0.38)
    cause = "Carter gauche compatible avec la chute ; côté droit hors champ."
    stored["declaration_verification"] = {
        "overall_consistent": True,
        "consistency_score": 0.9,
        "visual_observations": {"cause_indicators": cause},
    }
    claim = _claim_md(fraud=stored)
    stored["source_revision"] = fraud_source_revision(claim)
    prompts = {}

    async def _fake_run(agent, prompt, *, agent_name, language="en", max_retries=1):
        prompts[agent_name] = prompt
        return f"[{agent_name}] ok"

    def _pipeline(*args):
        raise AssertionError("the stored analysis is current")

    _stub_workflow(monkeypatch, _fake_run, claim=claim, fraud=_pipeline)
    result = asyncio.run(wf.create_complet_workflow(object(), "APP-1", language="fr"))

    fraud_text = next(s["text"] for s in result["steps"] if s["agent"] == "FraudAgent")
    assert "Risque de fraude : modéré (38 %)" in fraud_text
    assert "analyse fraude enregistrée le 01/12/2026" in fraud_text
    assert cause in fraud_text
    assert "requires_human_review: true" in fraud_text
    assert fraud_text in prompts["RiskAgent"]
    assert result["status"] == "needs_review"


def test_complet_runs_the_fraud_pipeline_when_the_stored_analysis_is_stale(monkeypatch):
    claim = _claim_md(fraud={**_fraud_result(), "source_revision": "files-changed-since"})
    calls = []

    async def _fake_run(agent, prompt, *, agent_name, language="en", max_retries=1):
        return f"[{agent_name}] ok"

    def _pipeline(settings, app_id, language):
        calls.append((app_id, language))
        return fraud_evidence.FraudEvidence(fraud_evidence.PIPELINE, _fraud_result())

    _stub_workflow(monkeypatch, _fake_run, claim=claim, fraud=_pipeline)
    result = asyncio.run(wf.create_complet_workflow(object(), "APP-1"))

    assert calls == [("APP-1", "en")]
    fraud_text = next(s["text"] for s in result["steps"] if s["agent"] == "FraudAgent")
    assert "Fraud risk: low (12%)" in fraud_text
    assert "fraud pipeline run now" in fraud_text
    assert result["status"] == "completed"


def test_fraud_branch_without_photos_is_skipped_with_the_reason(monkeypatch):
    events = []

    async def emit(event):
        events.append(event)

    async def _fake_run(agent, prompt, *, agent_name, language="en", max_retries=1):
        return f"[{agent_name}] ok"

    def _pipeline(*args):
        raise AssertionError("no photo to analyse")

    claim = _claim_md(files=("constat.pdf",))
    _stub_workflow(monkeypatch, _fake_run, claim=claim, fraud=_pipeline)
    result = asyncio.run(
        wf.create_complet_workflow(object(), "APP-1", language="de", on_event=emit)
    )

    fraud_text = next(s["text"] for s in result["steps"] if s["agent"] == "FraudAgent")
    assert fraud_text == localized_message("fraud_no_photos", "de")
    terminal = [e for e in events if e.get("agent") == "FraudAgent" and e["status"] != "running"]
    assert [e["status"] for e in terminal] == ["skipped"]
    assert result["status"] == "completed"


@pytest.mark.parametrize(
    ("files", "image_files", "extracted_at", "current"),
    [
        (("photo.jpg",), ("photo.jpg",), None, True),
        (("photo.jpg",), ("photo.jpg",), "2026-11-30T09:00:00+00:00", True),
        (("photo.jpg",), ("photo.jpg",), "2026-12-02T09:00:00+00:00", False),
        (("photo.jpg", "rear.png"), ("photo.jpg",), None, False),
    ],
    ids=["legacy", "legacy-extracted-before", "legacy-extracted-since", "photo-not-covered"],
)
def test_stored_fraud_analysis_without_revision_is_current_until_files_change(
    files, image_files, extracted_at, current
):
    stored = {
        **_fraud_result(),
        "image_analyses": [{"filename": name} for name in image_files],
    }
    claim = _claim_md(files=files, fraud=stored)
    if extracted_at:
        claim.orchestration = {"stages": {"extraction": {"completed_at": extracted_at}}}
    assert (fraud_evidence.current_fraud_analysis(claim) is stored) is current


def test_fraud_workflow_skips_the_web_check_when_it_does_not_fit_the_claim(monkeypatch):
    events, agents_run = [], []

    async def emit(event):
        events.append(event)

    async def _fake_run(agent, prompt, *, agent_name, language="en", max_retries=1):
        agents_run.append(agent_name)
        return f"[{agent_name}] ok"

    _stub_workflow(monkeypatch, _fake_run, claim=_claim_md())
    monkeypatch.delenv("WEBIQ_API_KEY", raising=False)
    result = asyncio.run(
        wf.create_fraud_workflow(
            SimpleNamespace(webiq=SimpleNamespace(enabled=False)),
            "APP-1",
            language="fr",
            on_event=emit,
        )
    )

    assert agents_run == ["CrossChecker"]
    steps = {s["agent"]: s["text"] for s in result["steps"]}
    assert steps["WebIntelligence"] == localized_message("webiq_not_relevant", "fr")
    terminal = {
        e["agent"]: e["status"] for e in events if "agent" in e and e["status"] != "running"
    }
    assert terminal == {
        "FraudDetector": "completed",
        "WebIntelligence": "skipped",
        "CrossChecker": "completed",
    }


@pytest.mark.parametrize("persona", ["habitation_claims", "automotive_claims"])
def test_missing_workflow_context_is_not_reported_as_success(monkeypatch, persona):
    events = []

    async def run(*args, **kwargs):
        return "Analysis"

    async def empty_context(*args, **kwargs):
        return ""

    async def emit(event):
        events.append(event)

    _stub_workflow(monkeypatch, run)
    monkeypatch.setattr(wf, "_read_context", empty_context)
    reference = AsyncMock(return_value=("Repair cost reference", False))
    monkeypatch.setattr(wf, "_motor_reference", reference)
    result = asyncio.run(wf.create_express_workflow(object(), "APP-1", persona, on_event=emit))
    assert reference.await_count == int(persona == "automotive_claims")
    assert result["status"] == "needs_review"
    assert {"type": "stage", "id": "context", "status": "failed"} in events


@pytest.mark.parametrize(
    ("workflow_id", "factory", "agents"),
    [
        ("express", wf.create_express_workflow, ["ExtractAgent", "PolicyAgent", "DecisionAgent"]),
        (
            "complet",
            wf.create_complet_workflow,
            ["ExtractAgent", "AnalysisAgent", "FraudAgent", "PolicyAgent", "RiskAgent"],
        ),
        ("fraude", wf.create_fraud_workflow, ["FraudDetector", "WebIntelligence", "CrossChecker"]),
    ],
)
def test_live_events_report_parallel_agents_before_synthesis(
    monkeypatch, workflow_id, factory, agents
):
    events = []

    async def emit(event):
        events.append(event)

    async def run(agent, prompt, *, agent_name, **kwargs):
        await asyncio.sleep(0.01)
        return f"{agent_name} analysis"

    def _failing_pipeline(settings, app_id, language):
        raise RuntimeError("vision unavailable")

    _stub_workflow(monkeypatch, run, fraud=_failing_pipeline)
    monkeypatch.delenv("WEBIQ_API_KEY", raising=False)
    result = asyncio.run(
        factory(SimpleNamespace(webiq=SimpleNamespace(enabled=False)), "APP-1", on_event=emit)
    )
    assert events[0]["type"] == "plan"
    assert [stage["id"] for stage in events[0]["plan"]] == ["context", "parallel", "synthesis"]
    assert events[0]["plan"][1]["agents"] == agents[:-1]
    starts = [
        event["agent"] for event in events if event.get("status") == "running" and "agent" in event
    ]
    assert starts == agents
    synthesis_index = next(
        i
        for i, event in enumerate(events)
        if event.get("agent") == agents[-1] and event["status"] == "running"
    )
    for agent in starts[:-1]:
        terminal = next(
            event
            for event in events
            if event.get("agent") == agent and event["status"] != "running"
        )
        assert events.index(terminal) < synthesis_index
        assert isinstance(terminal["duration_ms"], int)
    fraud_agent = {"complet": "FraudAgent", "fraude": "FraudDetector"}.get(workflow_id)
    if fraud_agent:
        assert (
            next(
                event
                for event in events
                if event.get("agent") == fraud_agent and event["status"] != "running"
            )["status"]
            == "failed"
        )
    assert result["status"] == ("completed" if workflow_id == "express" else "needs_review")
    assert result["plan"] == events[0]["plan"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('```json\n{"requires_human_review": true, "insured_name": "A"}\n```', True),
        ("- requires_human_review: true", True),
        ("> ⚠️ Step: timed out — `requires_human_review: true`.", True),
        ("**requires_human_review**: TRUE", True),
        ('{"requires_human_review": false}', False),
        ("requires_human_review: true_positive_rate", False),
        ("", False),
    ],
)
def test_human_review_flag_is_detected_in_json_and_text(text, expected):
    assert wf._requires_human_review(text) is expected
    status = wf._result("express", [("DecisionAgent", text)])["status"]
    assert status == ("needs_review" if expected else "completed")


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("en", "timed out"),
        ("fr", "délai dépassé"),
        ("de", "Zeitüberschreitung"),
        ("de-CH", "Zeitüberschreitung"),
    ],
)
def test_workflow_step_timeout_is_localized(monkeypatch, language, expected):
    async def slow_run(agent, prompt, *, agent_name, language="en", max_retries=1):
        await asyncio.sleep(1)

    monkeypatch.setattr(wf, "_run_agent_with_refusal_retry", slow_run)
    monkeypatch.setattr(wf, "AGENT_TIMEOUT_SECONDS", 0.01)

    result = asyncio.run(wf._run_step(None, "prompt", agent_name="Slow", language=language))

    assert result.status == "failed"
    assert expected in result.text
    assert "requires_human_review: true" in result.text


def test_fraud_workflow_runs_vision_and_web_in_parallel(monkeypatch):
    monkeypatch.delenv("WEBIQ_API_KEY", raising=False)
    lock, running, peak = threading.Lock(), 0, 0

    def _enter():
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)

    def _leave():
        nonlocal running
        with lock:
            running -= 1

    async def _fake_run(agent, prompt, *, agent_name, language="en", max_retries=1):
        _enter()
        await asyncio.sleep(0.05)
        _leave()
        return f"[{agent_name}] ok"

    def _pipeline(settings, app_id, language):
        _enter()
        time.sleep(0.05)
        _leave()
        return fraud_evidence.FraudEvidence(fraud_evidence.PIPELINE, _fraud_result())

    _stub_workflow(monkeypatch, _fake_run, fraud=_pipeline)
    result = asyncio.run(
        wf.create_fraud_workflow(SimpleNamespace(webiq=SimpleNamespace(enabled=False)), "APP-1")
    )

    assert peak == 2
    assert [s["agent"] for s in result["steps"]] == [
        "FraudDetector",
        "WebIntelligence",
        "CrossChecker",
    ]


# ── Agent cache (perf debt #6) ───────────────────────────────────────────────


def _fake_settings():
    openai = SimpleNamespace(
        endpoint="https://example.openai.azure.com",
        use_azure_ad=False,
        api_version="2025-04-01-preview",
        chat_api_version="2025-04-01-preview",
        api_key="x" * 40,
        get_deployment=lambda tier="chat": ("custom-chat", "custom-chat"),
    )
    return SimpleNamespace(openai=openai)


def test_cached_agent_dedupes_identical_config(monkeypatch):
    """Identical (config, name, instructions, tools) must reuse one Agent instance."""
    built = []

    def _fake_create(client, *, name, instructions, tools=None, default_options=None):
        built.append((name, instructions))
        return object()  # unique sentinel per construction

    monkeypatch.setattr(wf, "_get_chat_client", lambda s, tier="chat": object())
    monkeypatch.setattr(wf, "_create_agent", _fake_create)
    wf._AGENT_CACHE.clear()

    settings = _fake_settings()
    a1 = wf._cached_agent(settings, name="X", instructions="INSTR", tools=[])
    a2 = wf._cached_agent(settings, name="X", instructions="INSTR", tools=[])
    assert a1 is a2
    assert len(built) == 1  # built exactly once

    # Different instructions (e.g. another persona/lang) must NOT collide.
    a3 = wf._cached_agent(settings, name="X", instructions="OTHER", tools=[])
    assert a3 is not a1
    assert len(built) == 2

    wf._AGENT_CACHE.clear()
