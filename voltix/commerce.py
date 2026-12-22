"""Demo-only commerce. Drafts never place/cancel orders; confirmation is a separate trusted edge."""

import secrets
import json
from datetime import timedelta
from .contracts import Checkout, Line, Order, CommerceProposal, CommerceOutcome
from .store import DomainError, now, uid
from .payments import collect, reverse

from .assistant.records import CANCELLABLE  # one definition of which orders can be cancelled


def selection(order):
    return [Line(id=l.id, color=l.color, option=l.option, qty=l.qty) for l in order.lines]


def quote_fingerprint(order):
    """Confirm the exact selection, finish, option and price previously displayed."""
    return (
        order.delivery,
        [
            (
                l.id,
                l.color,
                l.option,
                l.qty,
                l.product.name,
                l.product.colors[l.color].en,
                l.product.options[l.option].label,
                l.unitPrice,
            )
            for l in order.lines
        ],
    )


def check_cancel(order):
    if order.status not in CANCELLABLE:
        raise DomainError("Only received or preparing demo orders can be cancelled", "cancel_ineligible")


class Commerce:
    def __init__(self, store):
        self.store = store

    def prepare_checkout(self, token, lines, delivery):
        account = self.store.require(token)
        checkout = Checkout(lines=lines, delivery=delivery, request_id=uid())
        priced = self.store.price_lines(checkout.lines)
        order = Order(
            id="VX-" + secrets.token_hex(6).upper(),
            created=now().isoformat(),
            delivery=delivery,
            status="received",
            lines=priced,
        )
        return self._draft(account["id"], "checkout", order)

    def active_checkouts(self, token):
        customer = self.store.require(token)["id"]
        with self.store.db() as c:
            return self._active_checkouts(c, customer)

    def _active_checkouts(self, c, customer):
        rows = c.execute(
            "SELECT payload FROM commerce_proposals WHERE customer=? AND expires>? AND outcome IS NULL ORDER BY expires DESC",
            (customer, now().isoformat()),
        )
        drafts = [CommerceProposal.model_validate_json(row["payload"]) for row in rows]
        return [d.model_dump(mode="json") for d in drafts if d.kind == "checkout"]

    def revise_checkout(self, token, proposal_id, add_lines=None, remove_lines=None, delivery=None):
        """Apply a delta to an owned, unconfirmed quote; preserve all other lines."""
        from .lifecycle import mark_draft

        owner = self.store.require(token)["id"]
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                "SELECT * FROM commerce_proposals WHERE id=? AND customer=?", (proposal_id, owner)
            ).fetchone()
            if not row or row["outcome"] or row["expires"] <= now().isoformat():
                raise DomainError("Checkout draft unavailable or expired", "proposal_expired")
            old = CommerceProposal.model_validate_json(row["payload"])
            if old.kind != "checkout":
                raise DomainError("Checkout draft unavailable")

            def key(line):
                return (line.id, line.color, line.option)

            quantities = {key(l): l.qty for l in old.order.lines}
            for line in remove_lines or []:
                k = key(line)
                if quantities.get(k, 0) < line.qty:
                    raise DomainError("Item or quantity not in this quote", "selection_unavailable")
                quantities[k] -= line.qty
                if quantities[k] == 0:
                    del quantities[k]
            for line in add_lines or []:
                k = key(line)
                quantities[k] = quantities.get(k, 0) + line.qty
            try:
                lines = [Line(id=k[0], color=k[1], option=k[2], qty=q) for k, q in quantities.items()]
                checkout = Checkout(lines=lines, delivery=delivery or old.order.delivery, request_id=uid())
            except ValueError as exc:
                raise DomainError(
                    "Invalid updated quote; discard it to remove every item", "selection_unavailable"
                ) from exc
            order = old.order.model_copy(
                update={"delivery": checkout.delivery, "lines": self.store.price_lines(checkout.lines)}
            )
            draft = CommerceProposal(
                proposal_id=uid(),
                kind="checkout",
                status="commerce_confirmation_required",
                order=order,
                total=sum(l.unitPrice * l.qty for l in order.lines),
                expires_at=(now() + timedelta(minutes=10)).isoformat(),
                supersedes=proposal_id,
            )
            # Old displayed consent cannot be applied to a changed quote.
            c.execute(
                "UPDATE commerce_proposals SET expires=? WHERE id=? AND customer=?",
                (now().isoformat(), proposal_id, owner),
            )
            c.execute(
                "INSERT INTO commerce_proposals VALUES (?,?,?,?,NULL)",
                (draft.proposal_id, owner, draft.expires_at, draft.model_dump_json()),
            )
            history = self.store._conversation(c, owner)
            mark_draft(history, proposal_id)
            c.execute(
                "INSERT OR REPLACE INTO histories VALUES (?,?)",
                (owner, json.dumps(history, ensure_ascii=False)),
            )
            return draft.model_dump(mode="json")

    def prepare_cancel(self, token, order_id):
        account = self.store.require(token)
        order = Order.model_validate(self.store.order(token, order_id))
        check_cancel(order)
        return self._draft(account["id"], "cancel", order)

    def _draft(self, customer, kind, order):
        expiry = (now() + timedelta(minutes=10)).isoformat()
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            rows = c.execute(
                "SELECT payload FROM commerce_proposals WHERE customer=? AND expires>? AND outcome IS NULL",
                (customer, now().isoformat()),
            )
            for row in rows:
                old = CommerceProposal.model_validate_json(row["payload"])
                same = (
                    quote_fingerprint(old.order) == quote_fingerprint(order)
                    if kind == "checkout"
                    else old.order == order
                )
                if old.kind == kind and same:
                    return old.model_dump(mode="json")
            if kind == "checkout" and self._active_checkouts(c, customer):
                raise DomainError(
                    "An active checkout draft already exists; retrieve and revise or discard it before preparing another.",
                    "checkout_active",
                )
            draft = CommerceProposal(
                proposal_id=uid(),
                kind=kind,
                status="commerce_confirmation_required",
                order=order,
                total=sum(l.unitPrice * l.qty for l in order.lines),
                expires_at=expiry,
            )
            c.execute(
                "INSERT INTO commerce_proposals VALUES (?,?,?,?,NULL)",
                (draft.proposal_id, customer, expiry, draft.model_dump_json()),
            )
            return draft.model_dump(mode="json")

    def confirm(self, token, proposal_id, payment_method=None):
        owner = self.store.require(token)["id"]
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                "SELECT * FROM commerce_proposals WHERE id=? AND customer=?", (proposal_id, owner)
            ).fetchone()
            if not row:
                raise DomainError("Proposal unavailable")
            if row["outcome"]:
                out = CommerceOutcome.model_validate_json(row["outcome"])
                if (
                    out.kind == "checkout"
                    and (out.order.payment.method if out.order.payment else None) != payment_method
                ):
                    raise DomainError("This order was already confirmed using another payment method")
                return out.model_dump(mode="json")
            if row["expires"] <= now().isoformat():
                raise DomainError("Proposal expired", "proposal_expired")
            draft = CommerceProposal.model_validate_json(row["payload"])
            if draft.kind == "checkout":
                fresh = draft.order.model_copy(
                    update={"lines": self.store.price_lines(selection(draft.order))}
                )
                if quote_fingerprint(fresh) != quote_fingerprint(draft.order):
                    raise DomainError("Catalog changed; request a new quote", "quote_changed")
                order = draft.order
                order.created = now().isoformat()
                order.payment = collect(payment_method, order.delivery, draft.total)
                c.execute(
                    "INSERT INTO orders VALUES (?,?,?,?)",
                    (order.id, owner, "commerce:" + proposal_id, order.model_dump_json()),
                )
            else:
                record = c.execute(
                    "SELECT payload FROM orders WHERE id=? AND customer=?", (draft.order.id, owner)
                ).fetchone()
                if not record:
                    raise DomainError("Order unavailable")
                order = Order.model_validate_json(record["payload"])
                check_cancel(order)
                order.status = "cancelled"
                order.cancelled_at = now().isoformat()
                order.estimated_delivery_at = None
                order.payment = reverse(order.payment)
                c.execute(
                    "UPDATE orders SET payload=? WHERE id=? AND customer=?",
                    (order.model_dump_json(), order.id, owner),
                )
            outcome = CommerceOutcome(
                proposal_id=proposal_id, kind=draft.kind, status="commerce_confirmed", order=order
            )
            c.execute(
                "UPDATE commerce_proposals SET outcome=? WHERE id=?", (outcome.model_dump_json(), proposal_id)
            )
            history = self.store._conversation(c, owner)
            visible = history.get("visible", [])
            for message in visible:
                for block in message.get("blocks", []):
                    if block["type"] == "commerce_form" and block["data"].get("proposal_id") == proposal_id:
                        block["data"]["resolved"] = True
            result = outcome.model_dump(mode="json")
            visible.append(
                {
                    "role": "assistant",
                    "text": "",
                    "blocks": [{"type": "commerce_confirmation", "data": result}],
                }
            )
            from .store import HISTORY_LIMIT

            state = history.get("state", {})
            state.update(
                focused_order_id=order.id,
                last_confirmed_action={"kind": draft.kind, "order_id": order.id, "status": order.status},
            )
            from .conversation import clear_pending, record_event

            record_event(history, state["last_confirmed_action"])
            clear_pending(state, {proposal_id})
            state.pop("focused_item_id", None)
            history.update(visible=visible[-HISTORY_LIMIT:], state=state)
            c.execute(
                "INSERT OR REPLACE INTO histories VALUES (?,?)",
                (owner, json.dumps(history, ensure_ascii=False)),
            )
            return result
