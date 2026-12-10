"""Local HTTP API and static interface."""

import json
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .dialogue import DialogueManager
from .store import ROOMS, Store

ROOT = Path(__file__).resolve().parents[1]


class SessionInput(BaseModel):
    mode: Literal["clarify", "baseline"] = "clarify"
    style: Literal["formal", "informal", "technical"] = "formal"


class MessageInput(BaseModel):
    message: str = Field(min_length=1, max_length=1000, examples=["Zarezerwuj B202 jutro o 10:00 na 60 minut"])


def create_app(db_path=None, clock=None, rate_limit=120):
    store = Store(db_path or os.getenv("DATABASE_PATH", str(ROOT / "var" / "app.sqlite3")))
    manager = DialogueManager(store, clock)

    @asynccontextmanager
    async def lifespan(api):
        yield
        store.close()

    api = FastAPI(
        title="ClarifyRoom API",
        version="1.0.0",
        description="Projekt 188. Lokalny system rezerwacji sal. Token Bearer przypisany do sesji.",
        lifespan=lifespan,
    )
    api.openapi_version = "3.1.0"
    api.state.store, api.state.manager = store, manager
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    requests = defaultdict(deque)

    @api.middleware("http")
    async def limits(request: Request, call_next):
        if request.method in ("POST", "PUT", "PATCH"):
            data = bytearray()
            async for chunk in request.stream():
                data.extend(chunk)
                if len(data) > 4096:
                    return JSONResponse({"detail": "Żądanie przekracza 4096 bajtów."}, status_code=413)
            request._body = bytes(data)
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        queue = requests[key]
        while queue and queue[0] < now - 60:
            queue.popleft()
        if request.url.path.startswith("/api") and len(queue) >= rate_limit:
            return JSONResponse({"detail": "Limit zapytań. Spróbuj za minutę."}, status_code=429, headers={"Retry-After": "60"})
        queue.append(now)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    def authorize(sid, authorization):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "Wymagany token Bearer.")
        token = authorization[7:]
        try:
            store.session(sid, token)
        except PermissionError as exc:
            raise HTTPException(401, str(exc)) from exc
        return token

    @api.get("/api/health", summary="Stan usługi")
    def health():
        return {"status": "ok", "version": "1.0.0", "timezone": "Europe/Warsaw"}

    @api.get("/api/rooms", summary="Katalog sal")
    def rooms():
        return ROOMS

    @api.post("/api/sessions", status_code=201, summary="Utworzenie sesji", responses={429: {"description": "Limit sesji lub zapytań"}})
    def session(body: SessionInput):
        try:
            return store.create_session(body.mode, body.style)
        except ValueError as exc:
            raise HTTPException(429, str(exc)) from exc

    @api.post(
        "/api/sessions/{sid}/messages",
        summary="Wiadomość do asystenta",
        responses={
            401: {"description": "Nieprawidłowy token"},
            413: {"description": "Przekroczony rozmiar"},
            422: {"description": "Błędne dane"},
            429: {"description": "Limit zapytań"},
        },
    )
    def chat(sid: str, body: MessageInput, authorization: str | None = Header(default=None)):
        token = authorize(sid, authorization)
        if not body.message.strip():
            raise HTTPException(422, "Wiadomość jest pusta.")
        try:
            return manager.reply(sid, token, body.message)
        except PermissionError as exc:
            raise HTTPException(401, str(exc)) from exc

    @api.get("/api/sessions/{sid}/bookings", summary="Rezerwacje bieżącej sesji", responses={401: {"description": "Nieprawidłowy token"}})
    def bookings(sid: str, authorization: str | None = Header(default=None)):
        authorize(sid, authorization)
        return store.bookings(sid)

    @api.delete("/api/sessions/{sid}", summary="Usunięcie sesji i jej rezerwacji", responses={401: {"description": "Nieprawidłowy token"}})
    def delete(sid: str, authorization: str | None = Header(default=None)):
        authorize(sid, authorization)
        store.delete_session(sid)
        return {"deleted": True}

    @api.get("/api/results", summary="Odczyt zapisanego eksperymentu", responses={404: {"description": "Brak wyników"}})
    def results():
        path = ROOT / "reports" / "evaluation.json"
        if not path.exists():
            raise HTTPException(404, "Uruchom python -m scripts.evaluate, aby wygenerować wyniki.")
        return json.loads(path.read_text(encoding="utf-8"))

    @api.get("/", include_in_schema=False)
    def index():
        return FileResponse(ROOT / "web" / "index.html")

    api.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")
    return api


app = create_app()
