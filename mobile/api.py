"""Async HTTP client for the backend: bearer auth, silent token refresh, tidy errors."""
import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, status: int, message: str, fields: dict[str, str] | None = None):
        super().__init__(message)
        self.status, self.message, self.fields = status, message, fields or {}


class MemoryTokens:
    """Fallback token store (used if secure storage is unavailable, e.g. some desktop/web targets)."""

    def __init__(self):
        self.data: dict[str, str] = {}

    async def get(self, key):
        return self.data.get(key)
    async def set(self, key, value):
        self.data[key] = value
    async def remove(self, key):
        self.data.pop(key, None)


class SecureTokens:
    """Keychain / Keystore backed storage with an in-memory fallback if the platform can't do it."""

    def __init__(self, storage):
        self.storage, self.fallback = storage, MemoryTokens()

    async def get(self, key):
        try:
            return await self.storage.get(key) or await self.fallback.get(key)
        except Exception:
            return await self.fallback.get(key)

    async def set(self, key, value):
        await self.fallback.set(key, value)
        try:
            await self.storage.set(key, value)
        except Exception:
            pass

    async def remove(self, key):
        await self.fallback.remove(key)
        try:
            await self.storage.remove(key)
        except Exception:
            pass


class Api:
    def __init__(self, base_url: str, tokens, on_logout: Callable[[], Awaitable[None]],
                 transport: httpx.AsyncBaseTransport | None = None):
        self.client = httpx.AsyncClient(base_url=base_url, timeout=15, transport=transport)
        self.tokens = tokens
        self.on_logout = on_logout
        self.access: str | None = None
        self.refresh: str | None = None
        self._lock = asyncio.Lock()

    # Login tokens
    async def load_tokens(self) -> bool:
        self.access = await self.tokens.get("access")
        self.refresh = await self.tokens.get("refresh")
        return bool(self.refresh)

    async def set_tokens(self, access: str, refresh: str) -> None:
        self.access, self.refresh = access, refresh
        await self.tokens.set("access", access)
        await self.tokens.set("refresh", refresh)

    async def clear_tokens(self) -> None:
        self.access = self.refresh = None
        await self.tokens.remove("access")
        await self.tokens.remove("refresh")

    async def _refresh(self, stale_access: str | None) -> bool:
        async with self._lock:
            if self.access and self.access != stale_access:  # someone else already refreshed
                return True
            if not self.refresh:
                return False
            try:
                r = await self.client.post("/auth/refresh", json={"refresh_token": self.refresh})
            except httpx.HTTPError:
                return False
            if r.status_code != 200:
                return False
            data = r.json()
            await self.set_tokens(data["access_token"], data["refresh_token"])
            return True

    # Requests to the backend
    async def request(self, method: str, path: str, *, params: dict | None = None, json: Any = None,
                      auth: bool = True, _retry: bool = True) -> Any:
        headers = {"Authorization": f"Bearer {self.access}"} if auth and self.access else {}
        clean = {k: v for k, v in (params or {}).items() if v is not None and v != []}
        sent_access = self.access
        try:
            r = await self.client.request(method, path, params=clean, json=json, headers=headers)
        except httpx.HTTPError:
            raise ApiError(0, "Can't reach the server. Check your connection and try again.")
        if r.status_code == 401 and auth and _retry and self.refresh:
            if await self._refresh(sent_access):
                return await self.request(method, path, params=params, json=json, auth=auth, _retry=False)
            await self.on_logout()
        if r.status_code >= 400:
            raise self._error(r)
        return None if r.status_code == 204 or not r.content else r.json()

    @staticmethod
    def _error(r: httpx.Response) -> ApiError:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = None
        if isinstance(detail, str):
            return ApiError(r.status_code, detail)
        if isinstance(detail, list):  # FastAPI/Pydantic validation errors -> {field: message}
            fields: dict[str, str] = {}
            for d in detail:
                loc = [str(x) for x in d.get("loc", []) if x != "body"]
                msg = str(d.get("msg", "Invalid value")).removeprefix("Value error, ")
                fields.setdefault(loc[-1] if loc else "_", msg)
            first = next(iter(fields.values()), "Please check the form")
            return ApiError(r.status_code, first, fields)
        return ApiError(r.status_code, f"Something went wrong ({r.status_code})")

    async def get(self, path, **params): return await self.request("GET", path, params=params)
    async def post(self, path, json=None, **kw): return await self.request("POST", path, json=json, **kw)
    async def put(self, path, json=None): return await self.request("PUT", path, json=json)
    async def patch(self, path, json=None): return await self.request("PATCH", path, json=json)
    async def delete(self, path, **params): return await self.request("DELETE", path, params=params)
