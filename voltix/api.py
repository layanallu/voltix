import os, asyncio, json, logging, mimetypes, uuid
from datetime import datetime, timezone
from weakref import WeakValueDictionary
from fastapi import FastAPI, Request, HTTPException, Query
from fastapi.responses import JSONResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from .store import Store, DomainError, ROOT, HISTORY_LIMIT, digest
from .contracts import (
    Checkout,
    ChatInput,
    Confirm,
    CommerceConfirm,
    RecoveryStart,
    RecoveryVerify,
    CustomerRegistration,
    DraftDiscard,
)
from .agent import configured, turn, error_details
from .outcomes import authoritative_failure
from .mcp_client import connect, call
from .assistant.credit import CreditMonitor


# Static content types must not depend on the host. On Windows, Python reads them from the
# registry, which can lack .webp or map .js to text/plain; with nosniff the browser then
# refuses scripts and images.
WEB_TYPES = {
    ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
    ".svg": "image/svg+xml", ".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg",
    ".txt": "text/plain",
}


def register_web_types():
    mimetypes.init()
    for ext, kind in WEB_TYPES.items():
        mimetypes.add_type(kind, ext)


# Customer-facing failure codes. The UI words each one; the HTTP status keeps clients honest.
FAILURE_STATUS = {
    "provider_out_of_credit": 503,
    "provider_auth": 503,
    "provider_rate_limited": 429,
    "provider_unreachable": 504,
    "assistant_unavailable": 502,
}


def failure_code(details):
    kinds = {d.get("kind") for d in details} | {
        {402: "out_of_credit", 401: "auth", 403: "auth", 429: "rate_limited"}.get(d.get("http_status"))
        for d in details
    }
    for kind in ("out_of_credit", "auth", "rate_limited", "unreachable"):
        if kind in kinds:
            return "provider_" + kind
    return "assistant_unavailable"


def operator_notices():
    """Store-team detail (provider status, credit) in the chat UI. Off unless asked for."""
    return os.getenv("VOLTIX_OPERATOR_NOTICES") == "1"


def create_app(store=None, model=None, credit=None):
    """model: optional chat model override (used by tests and offline demos).
    credit: optional CreditMonitor override (tests)."""
    register_web_types()
    store = store or Store()
    if os.getenv("VOLTIX_SEED_DEMO") == "1":
        from .demo_seed import seed

        seed(store)
    app = FastAPI(title="Voltix", docs_url=None, redoc_url=None)
    locks = WeakValueDictionary()

    def session_tag(token, guest):
        # A stale-tab guard only. Never accepted as an authentication credential.
        return digest(
            "voltix-tab:" + ("user:" + token if token and store.account(token) else "guest:" + (guest or ""))
        )

    @app.middleware("http")
    async def safety(request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and origin != str(request.base_url).rstrip("/"):
                return JSONResponse({"detail": "Origin denied"}, 403)
        expected = request.headers.get("x-voltix-session")
        if expected is not None and request.url.path.startswith("/api/"):
            actual = session_tag(request.cookies.get("voltix_session"), request.cookies.get("voltix_guest"))
            if actual != expected:
                return JSONResponse(
                    {"detail": {"code": "session_changed"}}, 409, headers={"Cache-Control": "no-store"}
                )
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request, e):
        return JSONResponse(
            {
                "detail": {"message": str(e), "code": e.code}
                if e.code in ("invalid_mobile", "mobile_unavailable")
                else str(e)
            },
            409,
        )

    def token(r):
        return r.cookies.get("voltix_session")

    def set_session(resp, t):
        resp.set_cookie(
            "voltix_session",
            t,
            httponly=True,
            samesite="strict",
            secure=os.getenv("VOLTIX_SECURE_COOKIE") == "1",
            max_age=604800,
        )

    @app.get("/api/catalog")
    def catalog():
        data = store.public_catalog()
        data.pop(
            "knowledge", None
        )  # Device reference material is retrieved through MCP, not storefront navigation.
        data.pop("knowledge_exclusions", None)
        return data

    def guest(r):
        return store.guest(r.cookies.get("voltix_guest"))

    def set_guest(resp, g):
        resp.set_cookie(
            "voltix_guest",
            g,
            httponly=True,
            samesite="strict",
            secure=os.getenv("VOLTIX_SECURE_COOKIE") == "1",
            max_age=604800,
        )

    def session_data(t, g):
        a = store.account(t)
        return {
            "session_tag": session_tag(t, g),
            "verified": bool(a),
            "mobile": a["mobile"] if a else None,
            "name": a.get("name") if a else None,
            "city": a.get("city") if a else None,
            "orders": store.list_orders(t) if a else [],
            "agent_enabled": model is not None or configured(),
            "claims": store.list_claims(t) if a else [],
            **store.chat_page(t, g),
        }

    @app.get("/api/session")
    def session(r: Request):
        g = guest(r)
        response = JSONResponse(session_data(token(r), g))
        set_guest(response, g)
        return response

    @app.post("/api/session", include_in_schema=False)
    @app.post("/api/accounts")
    def register(r: Request, body: CustomerRegistration, resume_pending: bool = False):
        t, account = store.new_account(token(r), body.name, body.mobile, body.city)
        g = guest(r)
        pending = store.resume_guest(t, g) if resume_pending else None
        data = session_data(t, g)
        data["recovery_code"] = account["recovery_code"]
        if pending:
            data["resume_message"] = pending
        response = JSONResponse(data, status_code=201)
        set_session(response, t)
        set_guest(response, g)
        return response

    @app.post("/api/identity/start")
    def recovery_start(r: Request, body: RecoveryStart):
        if store.account(token(r)):
            raise DomainError("Sign out first")
        g = guest(r)
        response = JSONResponse({"challenge_id": store.start_recovery(g, body.mobile)})
        set_guest(response, g)
        return response

    @app.post("/api/identity/verify")
    def recovery_verify(r: Request, body: RecoveryVerify):
        if store.account(token(r)):
            raise DomainError("Sign out first")
        g = guest(r)
        t, _ = store.verify_recovery(g, body.challenge_id, body.code)
        pending = store.resume_guest(t, g) if body.resume_pending else store.take_pending_question(g)
        data = session_data(t, g)
        if body.resume_pending and pending:
            data["resume_message"] = pending
        response = JSONResponse(data)
        set_session(response, t)
        set_guest(response, g)
        return response

    @app.delete("/api/session")
    def logout(r: Request):
        store.logout(token(r))
        g = store.guest()
        response = JSONResponse(session_data(None, g))
        response.delete_cookie("voltix_session")
        set_guest(response, g)
        return response

    @app.get("/api/orders")
    def orders(r: Request):
        return store.list_orders(token(r))

    @app.get("/api/claims")
    def claims(r: Request):
        return store.list_claims(token(r))

    @app.get("/api/chat/history")
    def chat_history(r: Request, before: int | None = Query(default=None, ge=0, le=HISTORY_LIMIT)):
        g = guest(r)
        response = JSONResponse(store.chat_page(token(r), g, before))
        set_guest(response, g)
        return response

    @app.delete("/api/chat/history")
    async def clear_chat(r: Request):
        t = token(r)
        g = guest(r)
        key = store.conversation_key(t, g)
        async with locks.setdefault(key, asyncio.Lock()):
            store.clear_chat(t, g)
        response = JSONResponse(store.chat_page(t, g))
        set_guest(response, g)
        return response

    @app.post("/api/orders")
    def checkout(r: Request, body: Checkout):
        t = token(r)
        a = store.require(t)
        o = store.checkout(t, body)
        return {"order": o, "mobile": a["mobile"]}

    def write_record(record):
        """One JSON line per event in runtime/agent-errors.jsonl. Never holds message text or keys."""
        record = {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), **record}
        try:
            with (store.path.parent / "agent-errors.jsonl").open("a", encoding="utf-8") as file:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass  # console diagnostic is still available

    credit = credit or CreditMonitor()
    credit.log = write_record

    def log_assistant_failure(reference, exc):
        details = error_details(exc)
        code = failure_code(details)
        logging.getLogger("voltix.agent").warning(
            "Assistant failure [%s] %s (types/status only): %s", reference, code, details
        )
        write_record({"event": "assistant_failure", "code": code, "reference": reference, "errors": details})
        credit.note_failure(details)
        return code, details

    def failure_body(reference, code, details):
        body = {"code": code, "reference": reference}
        if operator_notices():
            status = next((d["http_status"] for d in details if "http_status" in d), None)
            source = next((d["limit_source"] for d in details if "limit_source" in d), None)
            body["operator"] = {"http_status": status, "limit_source": source}
        return body

    @app.post("/api/chat")
    async def chat(r: Request, body: ChatInput):
        if model is None and not configured():
            raise HTTPException(503, "Inference is not enabled")
        t = token(r)
        g = guest(r)
        key = store.conversation_key(t, g)
        lock = locks.setdefault(key, asyncio.Lock())
        async with lock:
            try:
                result = await turn(store, t, body.message, body.language, provider=model, guest=g)
                credit.note_success()
                response = JSONResponse(
                    {
                        **result,
                        "session_verified": bool(store.account(t)),
                        "history_total": len(store.chat_view(t, g)),
                    }
                )
                set_guest(response, g)
                return response
            except Exception as exc:
                reference = uuid.uuid4().hex[:10]
                code, details = log_assistant_failure(reference, exc)
                raise HTTPException(FAILURE_STATUS[code], failure_body(reference, code, details)) from exc

    @app.post("/api/chat/stream")
    async def chat_stream(r: Request, body: ChatInput):
        if model is None and not configured():
            raise HTTPException(503, "Inference is not enabled")
        t = token(r)
        g = guest(r)
        key = store.conversation_key(t, g)
        lock = locks.setdefault(key, asyncio.Lock())
        queue = asyncio.Queue()

        async def work():
            try:
                async with lock:
                    result = await turn(
                        store,
                        t,
                        body.message,
                        body.language,
                        provider=model,
                        guest=g,
                        progress=lambda event: queue.put_nowait({"type": "progress", **event}),
                    )
                    credit.note_success()
                    queue.put_nowait(
                        {
                            "type": "result",
                            "result": {
                                **result,
                                "session_verified": bool(store.account(t)),
                                "history_total": len(store.chat_view(t, g)),
                            },
                        }
                    )
            except Exception as exc:
                reference = uuid.uuid4().hex[:10]
                code, details = log_assistant_failure(reference, exc)
                queue.put_nowait({"type": "error", **failure_body(reference, code, details)})
            finally:
                queue.put_nowait(None)

        async def events():
            task = asyncio.create_task(work())
            try:
                while True:
                    event = await queue.get()
                    if event is None:
                        break
                    yield json.dumps(event, ensure_ascii=False) + "\n"
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        response = StreamingResponse(
            events(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
        )
        set_guest(response, g)
        return response

    @app.post("/api/commerce/confirm")
    async def commerce_confirm(r: Request, body: CommerceConfirm):
        t = token(r)
        a = store.require(t)
        async with locks.setdefault(a["id"], asyncio.Lock()):
            async with connect(store, t, confirm=True) as mcp:
                result = await call(mcp, "confirm_commerce", body.model_dump())
            if "error" in result:
                raise HTTPException(409, authoritative_failure(result, "en") or "Action not confirmed")
            return result

    @app.post("/api/claims/withdraw")
    async def withdraw(r: Request, body: Confirm):
        t = token(r)
        a = store.require(t)
        async with locks.setdefault(a["id"], asyncio.Lock()):
            async with connect(store, t, confirm=True) as mcp:
                result = await call(mcp, "confirm_withdrawal_action", {"proposal_id": body.proposal_id})
            if "error" in result:
                raise HTTPException(409, authoritative_failure(result, "en") or "Withdrawal not confirmed")
            return result

    @app.post("/api/drafts/discard")
    async def discard(r: Request, body: DraftDiscard):
        t = token(r)
        a = store.require(t)
        async with locks.setdefault(a["id"], asyncio.Lock()):
            async with connect(store, t, confirm=True) as mcp:
                result = await call(mcp, "discard_draft", body.model_dump())
            if "error" in result:
                raise HTTPException(409, "Draft not discarded")
            return result

    @app.post("/api/claims/confirm")
    async def confirm(r: Request, body: Confirm):
        t = token(r)
        a = store.require(t)
        async with locks.setdefault(a["id"], asyncio.Lock()):
            async with connect(store, t, confirm=True) as mcp:
                result = await call(mcp, "confirm_claim", body.model_dump())
            if "error" in result:
                raise HTTPException(409, "Claim not confirmed")
            return result

    @app.get("/api/assistant/status")
    async def assistant_status():
        """Whether the assistant can answer. Credit figures only with operator notices on."""
        enabled = model is not None or configured()
        info = await credit.status() if enabled else {"state": "not_applicable"}
        result = {"enabled": enabled, "available": enabled and info["state"] != "exhausted", "operator": operator_notices()}
        if operator_notices():
            result["credit"] = info
        return result

    @app.get("/health")
    def health():
        return {"status": "ok", "inference_configured": configured()}

    @app.get("/")
    def index():
        return FileResponse(ROOT / "frontend" / "index.html")

    app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
    return app


app = create_app()
