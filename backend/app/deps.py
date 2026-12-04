from __future__ import annotations

from fastapi import Request

from app.state import AppResources


def get_resources(request: Request) -> AppResources:
    return request.app.state.resources
