import os, json, sqlite3, hashlib, secrets
from datetime import datetime, timezone, timedelta
from pathlib import Path
from contextlib import contextmanager
from .identity import normalize_mobile, credential
from .contracts import Catalog, Checkout, Order, OrderLine, Claim, ClaimInput

ROOT = Path(__file__).resolve().parents[1]


def now():
    return datetime.now(timezone.utc)


def uid():
    return secrets.token_urlsafe(24)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class DomainError(Exception):
    def __init__(self, message, code="not_available", **details):
        super().__init__(message)
        self.code = code
        self.details = details


# Bounded display retention, independent of the model-facing context budget.
HISTORY_LIMIT = 200
HISTORY_PAGE = 24


class Store:
    def __init__(self, db=None, catalog=None):
        self.path = Path(db or os.getenv("VOLTIX_DB", str(ROOT / "runtime" / "voltix.sqlite")))
        self.catalog_path = Path(catalog or os.getenv("VOLTIX_CATALOG", str(ROOT / "data" / "catalog.json")))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as c:
            c.executescript("""
        CREATE TABLE IF NOT EXISTS customers(id TEXT PRIMARY KEY,mobile TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,customer TEXT NOT NULL,expires TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,customer TEXT NOT NULL,request_id TEXT NOT NULL,payload TEXT NOT NULL,UNIQUE(customer,request_id));
        CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY,customer TEXT NOT NULL,payload TEXT NOT NULL,expires TEXT NOT NULL,claim_id TEXT);
        CREATE TABLE IF NOT EXISTS claims(id TEXT PRIMARY KEY,customer TEXT NOT NULL,order_id TEXT NOT NULL,item_id TEXT NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,UNIQUE(order_id,item_id,kind));
        CREATE TABLE IF NOT EXISTS histories(customer TEXT PRIMARY KEY,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS profiles(customer TEXT PRIMARY KEY,name TEXT NOT NULL,city TEXT);
        CREATE TABLE IF NOT EXISTS withdrawal_proposals(id TEXT PRIMARY KEY,customer TEXT NOT NULL,claim_id TEXT NOT NULL,expires TEXT NOT NULL,outcome TEXT);
        CREATE TABLE IF NOT EXISTS credentials(customer TEXT PRIMARY KEY,salt TEXT NOT NULL,hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS guests(token TEXT PRIMARY KEY,expires TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS challenges(id TEXT PRIMARY KEY,guest TEXT NOT NULL,mobile TEXT NOT NULL,expires TEXT NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,used INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS commerce_proposals(id TEXT PRIMARY KEY,customer TEXT NOT NULL,expires TEXT NOT NULL,payload TEXT NOT NULL,outcome TEXT);
        CREATE TABLE IF NOT EXISTS recovery_limits(mobile TEXT PRIMARY KEY,window TEXT NOT NULL,attempts INTEGER NOT NULL);
        """)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if "city" not in {r["name"] for r in c.execute("PRAGMA table_info(profiles)")}:
                c.execute("ALTER TABLE profiles ADD COLUMN city TEXT")
        self._migrate_claim_lifecycle()

    def _migrate_claim_lifecycle(self):
        # Preserve existing claim IDs and audit records; only active claims are exclusive.
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            sql = c.execute("SELECT sql FROM sqlite_master WHERE name='claims'").fetchone()[0]
            if "UNIQUE(order_id,item_id,kind)" in sql:
                c.execute("ALTER TABLE claims RENAME TO claims_legacy")
                c.execute(
                    "CREATE TABLE claims(id TEXT PRIMARY KEY,customer TEXT NOT NULL,order_id TEXT NOT NULL,item_id TEXT NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL)"
                )
                c.execute("INSERT INTO claims SELECT * FROM claims_legacy")
                c.execute("DROP TABLE claims_legacy")
            c.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS active_claim_per_item ON claims(order_id,item_id,kind) WHERE json_extract(payload,'$.status')='submitted'"
            )

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    def catalog(self):
        return Catalog.model_validate_json(self.catalog_path.read_text(encoding="utf-8"))

    def business_catalog(self):
        """Authoritative products and policy text; no filesystem media dependencies."""
        d = self.catalog().model_dump(mode="json")
        policies = d.pop("policies")
        for a in d["articles"] + d["knowledge"]:
            a["body"] = [s.format(**policies) for s in a["body"]]
        for p in d["products"]:
            p["media"] = {}
        return d

    def public_catalog(self):
        from .media import decorate_catalog

        return decorate_catalog(self.business_catalog(), ROOT / "frontend")

    def account(self, token):
        if not token:
            return None
        with self.db() as c:
            r = c.execute(
                "SELECT customers.*, COALESCE(profiles.name,'Voltix customer') AS name, profiles.city AS city FROM sessions JOIN customers ON sessions.customer=customers.id LEFT JOIN profiles ON profiles.customer=customers.id WHERE token=? AND expires>?",
                (digest(token), now().isoformat()),
            ).fetchone()
        return dict(r) if r else None

    def new_account(self, token=None, name=None, mobile=None, city=None):
        existing = self.account(token)
        if existing:
            if mobile is not None:
                raise DomainError("Sign out before creating a separate account")
            return token, existing
        token, customer = uid(), uid()
        code = str(secrets.randbelow(1000000)).zfill(6)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if mobile is not None:
                try:
                    mobile = normalize_mobile(mobile)
                except ValueError:
                    raise DomainError("Enter a valid Saudi mobile format", code="invalid_mobile") from None
                if c.execute("SELECT 1 FROM customers WHERE mobile=?", (mobile,)).fetchone():
                    raise DomainError(
                        "This mobile is unavailable. Sign in or use a different test number.",
                        code="mobile_unavailable",
                    )
            else:
                # Legacy fixture/API mode. Never call or send SMS.
                mobile = "+9665" + str(secrets.randbelow(100_000_000)).zfill(8)
                while c.execute("SELECT 1 FROM customers WHERE mobile=?", (mobile,)).fetchone():
                    mobile = "+9665" + str(secrets.randbelow(100_000_000)).zfill(8)
            display_name = name or "Voltix customer"
            c.execute("INSERT INTO customers VALUES (?,?)", (customer, mobile))
            c.execute(
                "INSERT INTO profiles(customer,name,city) VALUES (?,?,?)", (customer, display_name, city)
            )
            c.execute("INSERT INTO credentials VALUES (?,?,?)", (customer, *credential(code)))
            c.execute(
                "INSERT INTO sessions VALUES (?,?,?)",
                (digest(token), customer, (now() + timedelta(days=7)).isoformat()),
            )
        return token, {
            "id": customer,
            "mobile": mobile,
            "recovery_code": code,
            "name": display_name,
            "city": city,
        }

    def guest(self, token=None):
        if token:
            with self.db() as c:
                if c.execute(
                    "SELECT 1 FROM guests WHERE token=? AND expires>?", (digest(token), now().isoformat())
                ).fetchone():
                    return token
        token = uid()
        with self.db() as c:
            timestamp = now().isoformat()
            # Opportunistic cleanup on new guest creation.
            c.execute(
                "DELETE FROM histories WHERE customer IN (SELECT 'guest:' || token FROM guests WHERE expires<=?)",
                (timestamp,),
            )
            c.execute(
                "DELETE FROM challenges WHERE expires<=? AND guest IN (SELECT 'guest:' || token FROM guests WHERE expires<=?)",
                (timestamp, timestamp),
            )
            c.execute("DELETE FROM guests WHERE expires<=?", (timestamp,))
            c.execute(
                "INSERT INTO guests VALUES (?,?)", (digest(token), (now() + timedelta(days=7)).isoformat())
            )
        return token

    def conversation_key(self, token, guest=None):
        a = self.account(token)
        if a:
            return a["id"]
        if guest:
            with self.db() as c:
                if c.execute(
                    "SELECT 1 FROM guests WHERE token=? AND expires>?", (digest(guest), now().isoformat())
                ).fetchone():
                    return "guest:" + digest(guest)
        raise DomainError("Session required")

    def start_recovery(self, guest, mobile):
        try:
            mobile = normalize_mobile(mobile)
        except ValueError:
            raise DomainError("Invalid demo mobile format") from None
        key = self.conversation_key(None, guest)
        challenge = uid()
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            # One challenge per browser; per-mobile verification budget survives new challenges.
            c.execute("UPDATE challenges SET used=1 WHERE guest=? AND used=0", (key,))
            c.execute(
                "INSERT INTO challenges(id,guest,mobile,expires) VALUES (?,?,?,?)",
                (challenge, key, mobile, (now() + timedelta(minutes=10)).isoformat()),
            )
        return challenge

    def verify_recovery(self, guest, challenge, code):
        key = self.conversation_key(None, guest)
        token = uid()
        account = None
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            r = c.execute("SELECT * FROM challenges WHERE id=? AND guest=?", (challenge, key)).fetchone()
            if r and not r["used"] and r["expires"] > now().isoformat() and r["attempts"] < 5:
                mobile = r["mobile"]
                cutoff = (now() - timedelta(minutes=15)).isoformat()
                limit = c.execute("SELECT * FROM recovery_limits WHERE mobile=?", (mobile,)).fetchone()
                attempts = limit["attempts"] if limit and limit["window"] > cutoff else 0
                if attempts < 8:
                    c.execute(
                        "INSERT OR REPLACE INTO recovery_limits VALUES (?,?,?)",
                        (mobile, limit["window"] if attempts else now().isoformat(), attempts + 1),
                    )
                    c.execute("UPDATE challenges SET attempts=attempts+1 WHERE id=?", (challenge,))
                    a = c.execute(
                        "SELECT customers.*,credentials.salt,credentials.hash FROM customers JOIN credentials ON customers.id=credentials.customer WHERE mobile=?",
                        (mobile,),
                    ).fetchone()
                    candidate = credential(code, a["salt"] if a else "0" * 32)[1]
                    if a and secrets.compare_digest(candidate, a["hash"]):
                        account = {"id": a["id"], "mobile": a["mobile"]}
                        c.execute("UPDATE challenges SET used=1 WHERE id=?", (challenge,))
                        c.execute(
                            "INSERT INTO sessions VALUES (?,?,?)",
                            (digest(token), a["id"], (now() + timedelta(days=7)).isoformat()),
                        )
                        c.execute("DELETE FROM recovery_limits WHERE mobile=?", (mobile,))
        if not account:
            raise DomainError("Verification failed or expired")
        return token, account

    def logout(self, token):
        if token:
            with self.db() as c:
                c.execute("DELETE FROM sessions WHERE token=?", (digest(token),))

    def require(self, token):
        a = self.account(token)
        if not a:
            raise DomainError("Demo account required")
        return a

    def list_orders(self, token):
        a = self.require(token)
        with self.db() as c:
            return [
                Order.model_validate_json(r["payload"]).model_dump(mode="json")
                for r in c.execute(
                    "SELECT payload FROM orders WHERE customer=? ORDER BY rowid DESC", (a["id"],)
                )
            ]

    def checkout(self, token, request: Checkout):
        a = self.require(token)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            existing = c.execute(
                "SELECT payload FROM orders WHERE customer=? AND request_id=?", (a["id"], request.request_id)
            ).fetchone()
            if existing:
                saved = json.loads(existing["payload"])
                if (
                    (saved.get("payment") or {}).get("method") != request.payment_method
                    or saved["delivery"] != request.delivery
                    or [{k: l[k] for k in ("id", "color", "option", "qty")} for l in saved["lines"]]
                    != [l.model_dump() for l in request.lines]
                ):
                    raise DomainError("Idempotency key already used for different selection")
                return saved
            lines = self.price_lines(request.lines)
            if (
                request.expected_total is not None
                and sum(l.unitPrice * l.qty for l in lines) != request.expected_total
            ):
                raise DomainError("Catalog price changed; refresh before checkout")
            from .payments import collect

            payment = collect(
                request.payment_method, request.delivery, sum(l.unitPrice * l.qty for l in lines)
            )
            order = Order(
                id="VX-" + secrets.token_hex(6).upper(),
                created=now().isoformat(),
                delivery=request.delivery,
                status="received",
                lines=lines,
                payment=payment,
            )
            c.execute(
                "INSERT INTO orders VALUES (?,?,?,?)",
                (order.id, a["id"], request.request_id, order.model_dump_json()),
            )
            return order.model_dump(mode="json")

    def price_lines(self, selection):
        """Single authority for both storefront checkout and assistant quotes."""
        products = {p.id: p.model_copy(update={"media": {}}) for p in self.catalog().products}
        lines = []
        seen = set()
        for line in selection:
            p = products.get(line.id)
            key = (line.id, line.color, line.option)
            if (
                key in seen
                or not p
                or not p.available
                or line.color >= len(p.colors)
                or line.option >= len(p.options)
            ):
                raise DomainError("Unavailable or invalid selection", "selection_unavailable")
            seen.add(key)
            lines.append(
                OrderLine(
                    **line.model_dump(),
                    unitPrice=p.price + p.options[line.option].delta,
                    product=p,
                    item_id=uid(),
                )
            )
        return lines

    def order(self, token, id):
        a = self.require(token)
        with self.db() as c:
            row = c.execute("SELECT payload FROM orders WHERE id=? AND customer=?", (id, a["id"])).fetchone()
        if not row:
            raise DomainError("Order not available")
        return Order.model_validate_json(row["payload"]).model_dump(mode="json")

    def eligible(self, token, claim):
        order = self.order(token, claim.order_id)
        if not any(l["item_id"] == claim.item_id for l in order["lines"]):
            raise DomainError("That item is not in this order. Use the item_id of a line in this order, not the catalog product id.")
        if order["status"] != "completed" or not order["delivered_at"]:
            raise DomainError("Item not delivered", "not_delivered")
        expected = "unopened" if claim.kind == "return" else "device_fault"
        days = (
            self.catalog().policies.return_days
            if claim.kind == "return"
            else self.catalog().policies.warranty_days
        )
        elapsed = now() - datetime.fromisoformat(order["delivered_at"])
        if claim.reason_code != expected or elapsed < timedelta(0):
            raise DomainError("Claim not eligible", "invalid_reason")
        if elapsed > timedelta(days=days):
            raise DomainError(
                "Claim not eligible: window expired",
                "window_expired",
                days=days,
                delivered_at=order["delivered_at"],
            )

    def prepare(self, token, claim: ClaimInput):
        a = self.require(token)
        # Ownership checked before revealing existence of a claim.
        order = self.order(token, claim.order_id)
        item = next((l for l in order["lines"] if l["item_id"] == claim.item_id), None)
        if not item:
            raise DomainError("That item is not in this order. Use the item_id of a line in this order, not the catalog product id.")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            submitted = c.execute(
                "SELECT kind,payload FROM claims WHERE customer=? AND order_id=? AND item_id=? AND json_extract(payload,'$.status')='submitted' ORDER BY rowid",
                (a["id"], claim.order_id, claim.item_id),
            ).fetchall()
            same = next((r for r in submitted if r["kind"] == claim.kind), None)
            if same:
                # Never hand back an old submitted claim as if it were a new draft:
                # say plainly that one already exists and nothing was created.
                existing = json.loads(same["payload"])
                raise DomainError(
                    f"This item already has a submitted {claim.kind} request {existing['id']} "
                    f"(submitted {str(existing.get('submitted_at') or '')[:10]}). Nothing new was created.",
                    "existing_claim",
                    claim_id=existing["id"],
                    submitted_at=existing.get("submitted_at"),
                )
            if submitted:
                existing = json.loads(submitted[0]["payload"])
                raise DomainError(
                    f"This item already has a submitted {submitted[0]['kind']} request {existing['id']} "
                    f"(submitted {str(existing.get('submitted_at') or '')[:10]}). Nothing new was created.",
                    "existing_claim",
                    claim_id=existing["id"],
                    submitted_at=existing.get("submitted_at"),
                )
            self.eligible(token, claim)
            # Reuse the same active proposal across calls/turns; expiry is not extended.
            p = None
            for row in c.execute(
                "SELECT id,payload FROM proposals WHERE customer=? AND expires>? AND claim_id IS NULL",
                (a["id"], now().isoformat()),
            ):
                if ClaimInput.model_validate_json(row["payload"]) == claim:
                    p = row["id"]
                    break
            if p is None:
                p = uid()
                c.execute(
                    "INSERT INTO proposals VALUES (?,?,?,?,NULL)",
                    (p, a["id"], claim.model_dump_json(), (now() + timedelta(minutes=10)).isoformat()),
                )
        return {
            "proposal_id": p,
            **claim.model_dump(),
            "product_name": item["product"]["name"],
            "status": "confirmation_required",
        }

    def confirm(self, token, proposal_id, details=None):
        a = self.require(token)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            r = c.execute(
                "SELECT * FROM proposals WHERE id=? AND customer=?", (proposal_id, a["id"])
            ).fetchone()
            if not r:
                raise DomainError("Proposal unavailable")
            if r["claim_id"]:
                return json.loads(
                    c.execute("SELECT payload FROM claims WHERE id=?", (r["claim_id"],)).fetchone()["payload"]
                )
            if r["expires"] <= now().isoformat():
                raise DomainError("Proposal expired", "proposal_expired")
            claim = ClaimInput.model_validate_json(r["payload"])
            self.eligible(token, claim)
            # Only the customer-confirmed editable fields may replace the draft description.
            # The order, item, kind and eligibility are bound to the server proposal.
            if details is not None:
                from .contracts import ClaimDetails

                claim = claim.model_copy(update={"details": ClaimDetails.model_validate(details)})
            if claim.kind == "warranty" and claim.details is None:
                raise DomainError("Describe the device issue before submitting", "details_required")
            order = self.order(token, claim.order_id)
            item = next(l for l in order["lines"] if l["item_id"] == claim.item_id)
            # Recheck exclusivity atomically at confirmation. Alternative unconfirmed
            # drafts may exist, but only one submitted claim per order item is allowed.
            submitted = c.execute(
                "SELECT kind,payload FROM claims WHERE customer=? AND order_id=? AND item_id=? AND json_extract(payload,'$.status')='submitted'",
                (a["id"], claim.order_id, claim.item_id),
            ).fetchall()
            existing = next((r for r in submitted if r["kind"] == claim.kind), None)
            if existing:
                result = json.loads(existing["payload"])
            elif submitted:
                raise DomainError("Item already has a submitted claim")
            else:
                result = Claim(
                    id="CL-" + secrets.token_hex(8),
                    order_id=claim.order_id,
                    item_id=claim.item_id,
                    kind=claim.kind,
                    status="submitted",
                    details=claim.details,
                    reason_code=claim.reason_code,
                    product_name=item["product"]["name"],
                    submitted_at=now().isoformat(),
                ).model_dump(mode="json")
                c.execute(
                    "INSERT INTO claims VALUES (?,?,?,?,?,?)",
                    (result["id"], a["id"], claim.order_id, claim.item_id, claim.kind, json.dumps(result)),
                )
            c.execute("UPDATE proposals SET claim_id=? WHERE id=?", (result["id"], proposal_id))
            # Invalidate alternative consent for this same item in the transaction.
            # Withdrawing the winning claim must never reactivate an older form.
            c.execute(
                """UPDATE proposals SET expires=? WHERE customer=? AND claim_id IS NULL
                         AND json_extract(payload,'$.order_id')=? AND json_extract(payload,'$.item_id')=?
                         AND expires>?""",
                (now().isoformat(), a["id"], claim.order_id, claim.item_id, now().isoformat()),
            )
            history = self._conversation(c, a["id"])
            visible = history.get("visible", [])
            for message in visible:
                for block in message.get("blocks", []):
                    if block["type"] == "form" and (
                        block["data"].get("proposal_id") == proposal_id
                        or (
                            block["data"].get("order_id") == claim.order_id
                            and block["data"].get("item_id") == claim.item_id
                        )
                    ):
                        block["data"]["resolved"] = True
            events = history.get("events", [])
            if not any(e["id"] == result["id"] for e in events):
                events.append(result)
                visible.append(
                    {"role": "assistant", "text": "", "blocks": [{"type": "confirmation", "data": result}]}
                )
                from .conversation import record_event

                record_event(
                    history,
                    {"kind": claim.kind, "status": "submitted_by_customer", "claim_id": result["id"],
                     "order_id": claim.order_id, "product": result.get("product_name")},
                )
            state = history.get("state", {})
            from .conversation import clear_pending

            clear_pending(
                state,
                {proposal_id}
                | {
                    b["data"]["proposal_id"]
                    for m in visible
                    for b in m.get("blocks", [])
                    if b.get("type") == "form" and b["data"].get("resolved")
                },
            )
            history.update(visible=visible[-HISTORY_LIMIT:], events=events, state=state)
            c.execute(
                "INSERT OR REPLACE INTO histories VALUES (?,?)",
                (a["id"], json.dumps(history, ensure_ascii=False)),
            )
            return result

    def list_claims(self, token):
        a = self.require(token)
        with self.db() as c:
            return [
                json.loads(r["payload"])
                for r in c.execute("SELECT payload FROM claims WHERE customer=?", (a["id"],))
            ]

    def _conversation(self, c, key):
        r = c.execute("SELECT payload FROM histories WHERE customer=?", (key,)).fetchone()
        data = json.loads(r["payload"]) if r else {}
        return data if isinstance(data, dict) else {"turns": data, "visible": []}

    def conversation(self, token, guest=None):
        key = self.conversation_key(token, guest)
        with self.db() as c:
            history = self._conversation(c, key)
            if not key.startswith("guest:"):
                from .lifecycle import reconcile_pending

                reconcile_pending(c, key, history)
            return history

    def history(self, token, guest=None):
        return self.conversation(token, guest).get("turns", [])

    def chat_view(self, token, guest=None):
        return self.conversation(token, guest).get("visible", [])

    def chat_page(self, token, guest=None, before=None):
        messages = self.chat_view(token, guest)
        end = min(len(messages), before) if before is not None else len(messages)
        start = max(0, end - HISTORY_PAGE)
        return {"messages": messages[start:end], "history_before": start, "history_total": len(messages)}

    def clear_chat(self, token, guest=None):
        # Chat deletion does not delete orders, claims or their audit rows.
        key = self.conversation_key(token, guest)
        with self.db() as c:
            c.execute("DELETE FROM histories WHERE customer=?", (key,))

    def save_history(self, token, history, visible=None, guest=None, state=None, expected_key=None):
        key = self.conversation_key(token, guest)
        if expected_key is not None and key != expected_key:
            raise DomainError("Conversation identity changed")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            existing = self._conversation(c, key)
            existing.update(
                turns=history,
                visible=(visible if visible is not None else existing.get("visible", []))[-HISTORY_LIMIT:],
            )
            if state is not None:
                existing["state"] = state
            c.execute(
                "INSERT OR REPLACE INTO histories VALUES (?,?)",
                (key, json.dumps(existing, ensure_ascii=False)),
            )

    def resume_guest(self, token, guest):
        """Promote the active public thread once, preserving the actual conversation.

        Do not import tool-call protocol, private effects, or another account's
        context. The preceding signed-in thread is retained in a bounded archive.
        """
        from .privacy import sanitized_message
        from .assistant.records import Records

        def dump(value):
            return json.dumps(value, ensure_ascii=False)

        key = self.conversation_key(None, guest)
        owner = self.require(token)["id"]
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            source = self._conversation(c, key)
            pending = source.get("state", {}).pop("pending_question", None)
            if not pending:
                return None

            def safe_reply(value):
                if not isinstance(value, dict) or not isinstance(value.get("text"), str):
                    return None
                if value.get("status") not in ("dialogue", "grounded", "unavailable", "sources", "verify", "account"):
                    return None
                result = {"text": sanitized_message(value["text"]), "status": value["status"], "blocks": []}
                if isinstance(value.get("interaction"), dict):
                    result["interaction"] = value["interaction"]
                for block in value.get("blocks", []):
                    data = block.get("data", {}) if isinstance(block, dict) else {}
                    if (
                        block.get("type") in ("card", "comparison", "text", "configuration")
                        and isinstance(data, dict)
                        and data
                        and set(data) <= {"products", "articles"}
                    ):
                        result["blocks"].append(block)
                return result

            # A guest session can only reach public tools, so its remembered turns
            # hold catalog and help data only. Earlier storage formats are dropped.
            public = [t for t in source.get("turns", []) if isinstance(t, dict) and t.get("v") == 2 and "user" in t]
            if public and public[-1].get("user") == pending:
                public.pop()  # the intercepted request is replayed once after sign-in
            public = public[-12:] + [{"v": 2, "event": {"kind": "sign_in", "status": "customer signed in to continue"}}]
            visible = []
            for row in source.get("visible", [])[-HISTORY_LIMIT:]:
                if row.get("role") == "user":
                    visible.append({"role": "user", "text": sanitized_message(str(row.get("text", "")))})
                elif row.get("role") == "assistant":
                    reply = safe_reply(row)
                    if reply:
                        visible.append({"role": "assistant", **reply})
            if visible and visible[-1].get("role") == "user" and visible[-1].get("text") == pending:
                visible.pop()
            target = self._conversation(c, owner)
            archives = target.get("archived_threads", [])
            if target.get("visible"):
                archives = (
                    archives
                    + [
                        {
                            "turns": target.get("turns", []),
                            "visible": target["visible"],
                            "state": target.get("state", {}),
                        }
                    ]
                )[-3:]
            state = {"records": Records(source.get("state", {}).get("records")).public_only().dump()}
            target.update(turns=public, visible=visible, state=state, archived_threads=archives)
            c.execute("INSERT OR REPLACE INTO histories VALUES (?,?)", (owner, dump(target)))
            c.execute("INSERT OR REPLACE INTO histories VALUES (?,?)", (key, dump(source)))
            return pending

    def take_pending_question(self, guest):
        """Consume only a server-recorded guest request; never merge guest/account histories."""
        key = self.conversation_key(None, guest)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            history = self._conversation(c, key)
            question = history.get("state", {}).pop("pending_question", None)
            if question:
                c.execute(
                    "INSERT OR REPLACE INTO histories VALUES (?,?)",
                    (key, json.dumps(history, ensure_ascii=False)),
                )
            return question
