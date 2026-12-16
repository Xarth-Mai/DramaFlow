"""FastAPI router for ChatGPT subscription status and logout."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException

from dramaflow.auth.chatgpt_subscription import SubscriptionError, SubscriptionSession
from server.http.auth import reject_embedded_agent

subscription_router = APIRouter(
    prefix="/chatgpt-subscription",
    tags=["Providers"],
    dependencies=[Depends(reject_embedded_agent)],
)


@subscription_router.get("")
async def chatgpt_subscription_status(include_models: bool = True):
    try:
        session = await asyncio.to_thread(SubscriptionSession.from_environment)
        status = await session.status()
    except SubscriptionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not include_models:
        return status
    try:
        models = await session.list_models() if status["connected"] else ()
    except SubscriptionError:
        return {**status, "models": (), "models_unavailable": True}
    return {**status, "models": models}


@subscription_router.post("/logout")
async def logout_chatgpt_subscription():
    try:
        session = await asyncio.to_thread(SubscriptionSession.from_environment)
        return {"revoked": await session.logout()}
    except SubscriptionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
