"""Text backend adapter for ChatGPT subscription accounts via OpenAI Responses API."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import cast

import httpx2 as httpx
from openai import AsyncOpenAI, Omit

from dramaflow.auth.chatgpt_subscription import API_BASE_URL, SubscriptionError, SubscriptionModel, SubscriptionSession
from lib.backends.text_backends.base import TextCapability, TextGenerationRequest, TextGenerationResult
from lib.backends.text_backends.openai_responses import OpenAIResponsesTextBackend
from lib.capabilities.kernel import CapabilitySnapshot
from lib.config.resolver import ProviderModel
from lib.custom_provider.model_facts import text_capability_snapshot

CHATGPT_SUBSCRIPTION_PROVIDER = "chatgpt-subscription"


async def list_available_subscription_models() -> tuple[SubscriptionModel, ...]:
    try:
        session = await asyncio.to_thread(SubscriptionSession.from_environment)
        return await session.list_models()
    except SubscriptionError:
        return ()


@dataclass(frozen=True)
class SubscriptionTextSpec:
    snapshot: CapabilitySnapshot
    session: SubscriptionSession = field(repr=False)
    endpoint: str = "openai-responses"


async def resolve_subscription_text_spec(selected: ProviderModel) -> SubscriptionTextSpec:
    session = await asyncio.to_thread(SubscriptionSession.from_environment)
    models = await session.list_models()
    if not any(model["slug"] == selected.model_id for model in models):
        raise SubscriptionError("The selected model is unavailable for the connected ChatGPT account")
    return SubscriptionTextSpec(subscription_snapshot(selected), session)


def subscription_snapshot(selected: ProviderModel) -> CapabilitySnapshot:
    return text_capability_snapshot(
        selected.model_id, endpoint="openai-responses", entry=None, provider_id=selected.provider_id
    )


@dataclass(frozen=True)
class SubscriptionTextBackend:
    model: str
    session: SubscriptionSession = field(repr=False)
    name: str = CHATGPT_SUBSCRIPTION_PROVIDER

    @property
    def capabilities(self) -> set[TextCapability]:
        return {TextCapability.TEXT_GENERATION, TextCapability.STRUCTURED_OUTPUT, TextCapability.VISION}

    async def generate(self, request: TextGenerationRequest) -> TextGenerationResult:
        http_client = await asyncio.to_thread(httpx.AsyncClient, timeout=httpx.Timeout(None, connect=15, write=15, pool=15), trust_env=False)
        async with AsyncOpenAI(
            api_key=self.session.access_token,
            base_url=API_BASE_URL,
            default_headers=cast(Mapping[str, str], {"OpenAI-Organization": Omit(), "OpenAI-Project": Omit()}),
            max_retries=0,
            http_client=http_client,
        ) as client:
            backend = OpenAIResponsesTextBackend(
                client=client, model=self.model, provider_name=self.name, send_max_output_tokens=False
            )
            return await backend.generate(request)
