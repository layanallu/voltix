"""The agent loop: one model, native tool calling, MCP for every business fact.

    customer message
        -> context: system prompt + remembered conversation + message
        -> model (tools: discovered MCP tools + display tools)
             -> MCP tool calls   -> compact results back to the model, records cached
             -> display calls    -> components queued, errors back to the model
             -> draft results    -> trusted review form added by the application
        -> repeat until the model answers in text (bounded)
        -> reply text + components saved to memory and shown

There is no second reviewer model, no JSON response envelope and no hidden
repair pass. The application enforces what must be enforced (identity, data
access, draft-versus-confirm, component data) and leaves conversation to the
model.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable

from ..mcp_client import call as mcp_call, connect
from ..privacy import sanitized_message
from .actions import action_block, merge_actions, prune_replaced
from .llm import ChatModel, Completion
from .memory import context_messages, new_turn
from .prompt import system_prompt
from .records import Records, bounded_json, model_view
from .trace import Trace
from .ui import UI_NAMES, Canvas, ui_tools

MAX_ROUNDS = 6
TOOL_RESULT_CHARS = 6000


def openai_tool(tool) -> dict:
    """Expose a discovered MCP tool to the model exactly as the server describes it."""
    schema = dict(tool.inputSchema or {"type": "object", "properties": {}})
    schema.pop("title", None)
    return {
        "type": "function",
        "function": {"name": tool.name, "description": tool.description or "", "parameters": schema},
    }


def text_of(content: Any) -> str:
    if isinstance(content, list):
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    if not isinstance(content, str):
        return ""
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S | re.I)
    return content.strip()


def parse_arguments(raw: Any) -> tuple[dict | None, str]:
    """Return (arguments, canonical JSON). Providers send a JSON string or, rarely, an object."""
    if isinstance(raw, dict):
        args = raw
    else:
        try:
            args = json.loads(raw or "{}")
        except (TypeError, ValueError):
            return None, str(raw)
    if not isinstance(args, dict):
        return None, str(raw)
    return args, json.dumps(args, sort_keys=True, ensure_ascii=False)


def clean_call(call: dict, canonical: str) -> dict:
    return {
        "id": call["id"],
        "type": "function",
        "function": {"name": call.get("function", {}).get("name"), "arguments": canonical},
    }


FOCUS_KEYS = {"order_id": "order_id", "item_id": "item_id", "claim_id": "claim_id",
              "product_ids": "product_ids", "order_ids": "order_ids"}


def update_focus(focus: dict, name: str, args: dict) -> None:
    """Track what the conversation is about, from the IDs the model actually used."""
    for key, slot in FOCUS_KEYS.items():
        value = args.get(key)
        if isinstance(value, str) and value:
            focus[slot] = value
        elif isinstance(value, list) and value and all(isinstance(v, str) for v in value):
            focus[slot] = value[:4]
    if name.startswith("prepare_") or name in ("revise_checkout",):
        focus["last_draft_tool"] = name


SESSION_URI = "voltix://session/customer"


async def signed_in_customer(session) -> dict | None:
    """The signed-in customer's name and mobile ending, read from the MCP server, or None for a guest."""
    result = await session.read_resource(SESSION_URI)
    data = json.loads(getattr(result.contents[0], "text", "") or "{}")
    return data if data.get("verified") else None


def state_note(account: dict | None, focus: dict) -> str:
    parts = []
    if account:
        last3 = str(account.get("mobile_last3") or "")
        parts.append(f"identified customer: {account.get('name') or 'verified customer'}"
                     + (f" (mobile ending {last3})" if last3 else ""))
    if focus:
        parts.append("currently discussing: " + json.dumps(focus, ensure_ascii=False))
    return ("Conversation state tracked by the application: " + "; ".join(parts) + ".") if parts else ""


def is_read_only(tool) -> bool:
    annotations = getattr(tool, "annotations", None)
    return bool(getattr(annotations, "readOnlyHint", False))


# A draft is never a completed action. If the reply text claims completion while a
# review form is pending, the application adds a plain correction.
COMPLETION_CLAIM = re.compile(
    r"\b(has been|have been|was|were|is now|successfully)\s+(submitted|sent|placed|cancell?ed|filed|withdrawn|processed)\b"
    r"|\bI(?:'ve| have)\s+(submitted|sent|placed|cancell?ed|filed|withdrawn)\b"
    r"|تم\s+(تقديم|إرسال|ارسال|إلغاء|الغاء|سحب|تنفيذ)",
    re.I,
)
NOT_YET = {
    "en": "Nothing has been sent yet: please review the details below and confirm.",
    "ar": "لم يُرسل أي شيء بعد: راجع التفاصيل بالأسفل ثم أكّد.",
}


# Phrases that already tell the customer nothing has happened yet ("Nothing has been sent yet").
NOT_DONE = re.compile(
    r"\b(nothing|not|n't|never|no)\b[^.!?\n]{0,40}$|\b(not yet|until you|once you|when you)\b|لم\s|لن\s|بعد تأكيد|حتى (تؤكد|تضغط)",
    re.I,
)


def claims_completion(reply: str) -> bool:
    """True if the reply says a draft was carried out, ignoring negated phrases."""
    for match in COMPLETION_CLAIM.finditer(reply):
        sentence_start = max(reply.rfind(".", 0, match.start()), reply.rfind("\n", 0, match.start())) + 1
        before = reply[sentence_start:match.start()]
        sentence_end = len(reply)
        for mark in (".", "\n", "!", "?"):
            pos = reply.find(mark, match.end())
            if pos != -1:
                sentence_end = min(sentence_end, pos)
        after = reply[match.end():sentence_end]
        if NOT_DONE.search(before) or re.search(r"\b(yet|until|once you)\b|بعد", after, re.I):
            continue
        return True
    return False


def is_lead_in(text: str) -> bool:
    """A short introduction that expects something to follow, such as "Here are three options:"."""
    stripped = text.strip()
    if stripped.endswith(("?", "؟")):
        return False  # a short question beside a question card is a complete turn
    return stripped.endswith((":", "：")) or len(stripped) < 60


def record_ids(data: Any) -> set[str]:
    if not isinstance(data, dict):
        return set()
    ids = set()
    for key in ("products", "orders", "articles", "claims"):
        for item in data.get(key) or []:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                ids.add(f"{key}:{item['id']}")
    return ids


FALLBACK = {
    "en": "Sorry, I couldn't finish that answer. Could you say it once more?",
    "ar": "عذرًا، لم أتمكن من إكمال الإجابة. هل يمكنك إعادة طلبك؟",
}
SIGN_IN = {
    "en": "Please sign in below so I can look at your account.",
    "ar": "يرجى تسجيل الدخول بالأسفل حتى أتمكن من الاطلاع على حسابك.",
}
REVIEW_READY = {
    "en": "I've prepared it for you to review below. Nothing is sent until you confirm.",
    "ar": "جهّزته لك للمراجعة بالأسفل. لن يُرسل أي شيء حتى تؤكد.",
}


async def run_turn(
    store,
    token: str | None,
    message: str,
    language: str = "en",
    *,
    guest: str | None = None,
    model=None,
    connection: Callable | None = None,
    progress: Callable[[dict], None] | None = None,
) -> dict:
    def emit(stage: str, **extra) -> None:
        if progress:
            progress({"stage": stage, **extra})

    emit("connecting")
    owner = store.conversation_key(token, guest)
    conversation = store.conversation(token, guest)
    message = sanitized_message(message)[:2000]
    state = dict(conversation.get("state") or {})
    state.pop("guest_continuation", None)
    records = Records(state.get("records"))
    model = model or ChatModel()
    actions: list[dict] = []
    protocol: list[dict] = []  # this turn's tool calls and results, kept in memory
    used_business_tools = False
    reply = ""
    opener = connection or (lambda s, t: connect(s, t, agent=True))

    async with opener(store, token) as session:
        # Who is signed in comes from the MCP server too, like every other piece of store data.
        account = await signed_in_customer(session)
        verified = bool(account)
        trace = Trace(getattr(model, "label", type(model).__name__), message, verified)
        focus = dict(state.get("focus") or {}) if verified else {k: v for k, v in (state.get("focus") or {}).items() if k == "product_ids"}
        system = system_prompt(verified=verified, language=language, customer_name=(account or {}).get("name"))
        note = state_note(account, focus)
        if note:
            system += "\n" + note
        messages: list[dict] = [{"role": "system", "content": system}]
        messages += context_messages(conversation.get("turns", []))
        messages.append({"role": "user", "content": message})
        canvas = Canvas(records, verified)

        discovered = (await session.list_tools()).tools
        mcp_tools = {t.name: t for t in discovered if t.name not in UI_NAMES}
        tools = [openai_tool(t) for t in mcp_tools.values()] + ui_tools(verified)
        served: dict[tuple[str, str], str] = {}
        by_lower = {n.lower(): n for n in list(mcp_tools) + list(UI_NAMES)}
        seen_records: set[str] = set()
        turn_tag = trace.row["turn_id"][:6]
        interim = ""  # text the model wrote while still calling tools, kept as a last resort
        text_only_next = False  # set when the model showed components but only wrote a lead-in

        for round_index in range(MAX_ROUNDS):
            emit("thinking")
            final_round = round_index == MAX_ROUNDS - 1 or text_only_next
            context_chars = len(json.dumps(messages, ensure_ascii=False))
            completion: Completion = await model.complete(messages, tools, "none" if final_round else "auto")
            trace.model_call(completion, round_index, context_chars)
            response = completion.message
            text = text_of(response.get("content"))
            calls = [] if final_round else list(response.get("tool_calls") or [])
            if not calls:
                reply = text
                break

            if text:
                interim = text
            # Providers reject missing or repeated call IDs on the next request; make them unique.
            for i, c in enumerate(calls):
                c["id"] = f"call_{turn_tag}_{round_index}_{i}"
                fn = c.setdefault("function", {})
                fn["name"] = by_lower.get(str(fn.get("name") or "").strip().lower(), str(fn.get("name") or ""))
            parsed = [(c, *parse_arguments(c.get("function", {}).get("arguments"))) for c in calls]
            assistant = {"role": "assistant", "content": text or "", "tool_calls": [clean_call(c, j) for c, _, j in parsed]}
            # Reasoning is passed back within the turn (some providers require it), never saved.
            replay = dict(assistant)
            for key in ("reasoning", "reasoning_content", "reasoning_details"):
                if response.get(key):
                    replay[key] = response[key]
            messages.append(replay)
            protocol.append(assistant)

            ui_ok = []
            for call, args, canonical in parsed:
                name = call.get("function", {}).get("name") or ""
                started = time.monotonic()
                if args is None:
                    content = json.dumps({"error": "Arguments were not valid JSON. Send a JSON object."})
                    trace.tool_call(name, "invalid", False, 0, len(content), False)
                elif name in UI_NAMES:
                    result = canvas.run(name, args)
                    ui_ok.append(result.get("rendered", False))
                    if result.get("rendered"):
                        update_focus(focus, name, args)
                    content = json.dumps(result, ensure_ascii=False)
                    trace.tool_call(name, "ui", result.get("rendered", False), 0, len(content), False, args)
                elif name in mcp_tools:
                    tool = mcp_tools[name]
                    key = (name, canonical)
                    if key in served and is_read_only(tool):
                        content = json.dumps(
                            {"note": "Same call already made in this turn; result unchanged. Answer from it."}
                        )
                        trace.tool_call(name, "mcp", True, 0, len(content), True, args)
                    else:
                        emit("tool", tool=name)
                        data = await mcp_call(session, name, args)
                        used_business_tools = True
                        records.absorb(data)
                        block = action_block(tool, data, language)
                        if block:
                            actions.append(block)
                        view = model_view(data, language)
                        found = record_ids(data)
                        if found and isinstance(view, dict) and is_read_only(tool):
                            if found <= seen_records:
                                view["note"] = "No new records compared with your earlier results in this turn."
                            seen_records |= found
                        if block and isinstance(view, dict):
                            view["application_note"] = (
                                "A review form for this draft is now shown to the customer. "
                                "Nothing is submitted until they confirm it there."
                            )
                        content = bounded_json(view, TOOL_RESULT_CHARS)
                        served[key] = content
                        ok = isinstance(data, dict) and "error" not in data
                        if ok:
                            update_focus(focus, name, args)
                        trace.tool_call(name, "mcp", ok, round(time.monotonic() - started, 3), len(content), False, args)
                else:
                    available = ", ".join(sorted(mcp_tools) + sorted(t["function"]["name"] for t in ui_tools(verified)))
                    content = json.dumps(
                        {"error": f"There is no tool named {name}. Reply to the customer in plain text, or use: {available}."}
                    )
                    trace.tool_call(name, "unknown", False, 0, len(content), False, args)
                tool_message = {"role": "tool", "tool_call_id": call.get("id"), "content": content}
                messages.append(tool_message)
                protocol.append(tool_message)

            # A model that wrote its answer alongside display calls is done; no extra round needed.
            # A bare lead-in ("Here are some options:") is not an answer: ask once more for text only.
            if text and len(ui_ok) == len(calls) and all(ui_ok):
                if is_lead_in(text):
                    text_only_next = True
                    continue
                reply = text
                break

    actions = merge_actions(actions)
    status = "grounded" if used_business_tools else "dialogue"
    lang = language if language in FALLBACK else "en"
    if not reply and interim and not actions:
        reply = interim
    if actions and reply and any(a["action"]["phase"] == "pending" for a in actions) and claims_completion(reply):
        reply = reply.rstrip() + "\n\n" + NOT_YET[lang]
    if not reply:
        if actions:
            reply = REVIEW_READY[language if language in REVIEW_READY else "en"]
        elif canvas.sign_in:
            reply = SIGN_IN[language if language in SIGN_IN else "en"]
        elif not canvas.blocks and not canvas.interaction:
            reply = FALLBACK[language if language in FALLBACK else "en"]
            status = "unavailable"
    if actions:
        status = "action_required"
    result: dict = {"text": reply, "blocks": canvas.blocks + actions, "status": status}
    if canvas.interaction:
        result["interaction"] = canvas.interaction
    if canvas.sign_in == "verify":
        result.update(status="verify", verification_required=True)
        state["pending_question"] = message
    elif canvas.sign_in == "register":
        result.update(status="account", registration_requested=True)
        state["pending_question"] = message
    else:
        state.pop("pending_question", None)

    summary = trace.finish(store, result)
    visible = prune_replaced(store.chat_view(token, guest), actions)
    state["records"] = records.dump()
    state["focus"] = focus
    store.save_history(
        token,
        (conversation.get("turns", []) + [new_turn(message, protocol, reply)])[-16:],
        visible + [{"role": "user", "text": message}, {"role": "assistant", **result}],
        guest=guest,
        state=state,
        expected_key=owner,
    )
    result["metrics"] = {k: summary[k] for k in ("model_calls", "mcp_calls", "elapsed_s")}
    return result
