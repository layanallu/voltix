"""Owner-scoped, consent-bound support lifecycle transitions."""

import json
from datetime import timedelta
from .contracts import Claim, WithdrawalDraft
from .store import DomainError, now, uid, HISTORY_LIMIT


def mark_draft(history, proposal_id):
    for m in history.get("visible", []):
        for b in m.get("blocks", []):
            if b.get("data", {}).get("proposal_id") == proposal_id:
                b["data"]["resolved"] = True
    state = history.get("state", {})
    from .conversation import clear_pending

    clear_pending(state, {proposal_id})


def reconcile_pending(c, owner, history):
    """Expire stale UI and reference hints on read, without changing audit history."""
    state = history.get("state", {})
    ids = set(state.get("pending_action_ids", []))
    if state.get("pending_action_id"):
        ids.add(state["pending_action_id"])
    forms = {}
    for row in history.get("visible", []):
        for block in row.get("blocks", []):
            if block.get("type") not in ("form", "commerce_form", "withdrawal_form"):
                continue
            data = block.get("data", {})
            pid = data.get("proposal_id")
            if pid and not data.get("resolved"):
                forms.setdefault(pid, []).append(data)
                ids.add(pid)
    if not ids:
        return
    stamp = now().isoformat()
    stale = set()
    # Only inspect lifecycle metadata for these known application actions.
    for table, field in (
        ("proposals", "claim_id"),
        ("withdrawal_proposals", "outcome"),
        ("commerce_proposals", "outcome"),
    ):
        keys = list(ids)
        for offset in range(0, len(keys), 200):
            batch = keys[offset : offset + 200]
            slots = ",".join("?" for _ in batch)
            rows = c.execute(
                f"SELECT id FROM {table} WHERE customer=? AND id IN ({slots}) AND (expires<=? OR {field} IS NOT NULL)",
                (owner, *batch, stamp),
            )
            stale.update(r["id"] for r in rows)
    for pid in stale:
        for data in forms.get(pid, []):
            data.update(resolved=True, inactive=True)
    if stale:
        from .conversation import clear_pending

        clear_pending(state, stale)


def prepare_withdrawal(store, token, claim_id):
    owner = store.require(token)["id"]
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT payload FROM claims WHERE customer=? AND id=?", (owner, claim_id)).fetchone()
        if not row:
            raise DomainError("Claim not available")
        claim = Claim.model_validate_json(row["payload"])
        if claim.status != "submitted":
            raise DomainError("Claim is no longer awaiting review", "claim_not_active")
        old = c.execute(
            "SELECT id,expires FROM withdrawal_proposals WHERE customer=? AND claim_id=? AND expires>? AND outcome IS NULL",
            (owner, claim_id, now().isoformat()),
        ).fetchone()
        pid = old["id"] if old else uid()
        expires = old["expires"] if old else (now() + timedelta(minutes=10)).isoformat()
        if not old:
            c.execute(
                "INSERT INTO withdrawal_proposals VALUES (?,?,?,?,NULL)", (pid, owner, claim_id, expires)
            )
        return WithdrawalDraft(
            proposal_id=pid, status="withdrawal_confirmation_required", claim=claim, expires_at=expires
        ).model_dump(mode="json")


def confirm_withdrawal(store, token, proposal_id):
    owner = store.require(token)["id"]
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        draft = c.execute(
            "SELECT * FROM withdrawal_proposals WHERE id=? AND customer=?", (proposal_id, owner)
        ).fetchone()
        if not draft:
            raise DomainError("Proposal unavailable")
        if draft["outcome"]:
            return Claim.model_validate_json(draft["outcome"]).model_dump(mode="json")
        if draft["expires"] <= now().isoformat():
            raise DomainError("Proposal expired", "proposal_expired")
        row = c.execute(
            "SELECT payload FROM claims WHERE id=? AND customer=?", (draft["claim_id"], owner)
        ).fetchone()
        if not row:
            raise DomainError("Claim not available")
        claim = Claim.model_validate_json(row["payload"])
        if claim.status != "submitted":
            raise DomainError("Claim is no longer awaiting review", "claim_not_active")
        claim.status = "withdrawn"
        claim.withdrawn_at = now().isoformat()
        result = claim.model_dump(mode="json")
        c.execute(
            "UPDATE claims SET payload=? WHERE id=? AND customer=?",
            (claim.model_dump_json(), claim.id, owner),
        )
        c.execute(
            "UPDATE withdrawal_proposals SET outcome=? WHERE id=?", (claim.model_dump_json(), proposal_id)
        )
        history = store._conversation(c, owner)
        mark_draft(history, proposal_id)
        visible = history.get("visible", [])
        visible.append(
            {"role": "assistant", "text": "", "blocks": [{"type": "confirmation", "data": result}]}
        )
        turns = history.get("turns", [])
        turns.append(
            [{"role": "assistant", "content": "Trusted confirmation outcome: " + claim.model_dump_json()}]
        )
        state = history.get("state", {})
        state.update(
            focused_order_id=claim.order_id, focused_item_id=claim.item_id, last_confirmed_action=result
        )
        history.update(visible=visible[-HISTORY_LIMIT:], turns=turns[-6:], state=state)
        c.execute(
            "INSERT OR REPLACE INTO histories VALUES (?,?)", (owner, json.dumps(history, ensure_ascii=False))
        )
        return result


def discard(store, token, proposal_id, kind):
    owner = store.require(token)["id"]
    # SQL identifiers are fixed trusted values, not request strings.
    table, field = {
        "claim": ("proposals", "claim_id"),
        "commerce": ("commerce_proposals", "outcome"),
        "withdrawal": ("withdrawal_proposals", "outcome"),
    }[kind]
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        stamp = now().isoformat()
        changed = c.execute(
            f"UPDATE {table} SET expires=? WHERE id=? AND customer=? AND {field} IS NULL AND expires>?",
            (stamp, proposal_id, owner, stamp),
        ).rowcount
        if not changed:
            raise DomainError("Draft no longer available")
        history = store._conversation(c, owner)
        mark_draft(history, proposal_id)
        from .conversation import record_event

        record_event(history, {"kind": kind, "status": "draft_discarded", "proposal_id": proposal_id})
        c.execute(
            "INSERT OR REPLACE INTO histories VALUES (?,?)", (owner, json.dumps(history, ensure_ascii=False))
        )
    return {"discarded": True}
