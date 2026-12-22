"""Verification links for AI apps: the customer types the access code on a Voltix page,
never in the chat, so the AI app and its model never see it.

find_customer_orders(mobile) answers verification_required with a one-time link. The page
asks only for the code (the number is already known). On success the link's id becomes a
30-minute verification value for that account, which the model passes back on later calls.
"""

import html
import secrets
import time

from .store import DomainError

LINK_SECONDS = 10 * 60

STYLE = """
:root{color-scheme:light dark;--bg:#f5f7fb;--card:#fff;--fg:#171b24;--muted:#5d6676;--line:#e3e7ee;--accent:#1f4fd1;--bad:#b42318}
@media(prefers-color-scheme:dark){:root{--bg:#121418;--card:#1d1f24;--fg:#f1f2f4;--muted:#a2a8b3;--line:#363a42;--accent:#7aa2ff;--bad:#ff8a80}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;padding:20px}
main{width:100%;max-width:400px;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:28px}
.logo{font-weight:800;font-size:22px;letter-spacing:-.5px}.logo b{color:var(--accent)}
h1{font-size:20px;margin:16px 0 4px}p{margin:0 0 16px;color:var(--muted)}
label{display:block;font-weight:600;margin:14px 0 6px}input{width:100%;font:inherit;padding:11px 12px;border:1px solid var(--line);border-radius:10px;background:transparent;color:inherit}
input:focus{outline:2px solid var(--accent);outline-offset:1px}
button{width:100%;margin-top:20px;padding:12px;border:0;border-radius:10px;background:var(--accent);color:#fff;font:inherit;font-weight:600;cursor:pointer}
.err{color:var(--bad);font-weight:600;margin:12px 0 0}.ar{direction:rtl;text-align:right;font-size:14px;color:var(--muted);margin-top:18px;border-top:1px solid var(--line);padding-top:14px}
small{display:block;color:var(--muted);margin-top:14px}
"""


class VerificationLinks:
    def __init__(self, store, public_url, grants, verified_for, now):
        self.store, self.public_url = store, public_url.rstrip("/")
        self.grants, self.verified_for, self.now = grants, verified_for, now
        self.links: dict[str, dict] = {}

    def new(self, mobile, conversation=None):
        """A one-time link for this mobile number, and the verification value it will unlock.
        conversation: the app's own conversation id when it sends one (ChatGPT), so the
        verification also holds for that conversation without the model passing the value."""
        self._prune()
        value = "vx_" + secrets.token_urlsafe(18)
        self.links[value] = {"mobile": mobile, "until": time.time() + LINK_SECONDS, "conversation": conversation}
        return value, f"{self.public_url}/verify/{value}"

    def _prune(self):
        for key in [k for k, v in self.links.items() if v["until"] <= time.time()]:
            self.links.pop(key, None)

    async def page(self, request):
        value = request.path_params["value"]
        link = self.links.get(value)
        if not link or link["until"] <= time.time():
            done = value in self.grants
            return _html(_done() if done else _expired(), 200 if done else 400)
        if request.method == "GET":
            return _html(_form(value, link["mobile"]))
        code = str((await request.form()).get("code", "")).strip()
        try:
            guest = self.store.guest()
            challenge = self.store.start_recovery(guest, link["mobile"])
            token, account = self.store.verify_recovery(guest, challenge, code)
        except DomainError:
            # Same message whether or not the number has an account.
            return _html(_form(value, link["mobile"], error=True), 400)
        self.links.pop(value, None)
        self.grants[value] = {"token": token, "mobile": account["mobile"], "until": self.now() + self.verified_for,
                              "conversation": link["conversation"]}
        return _html(_done())


def _html(body, status=200):
    from starlette.responses import HTMLResponse

    return HTMLResponse(body, status_code=status, headers={
        "Cache-Control": "no-store",
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
        "Referrer-Policy": "no-referrer",
    })


def _page(inner):
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Verify it\'s you · Voltix</title>'
        f"<style>{STYLE}</style></head><body><main><div class=\"logo\">voltix<b>.</b></div>{inner}</main></body></html>"
    )


def _masked(mobile):
    if mobile.startswith("+966"):
        mobile = "0" + mobile[4:]
    return mobile[:2] + "•" * max(len(mobile) - 4, 0) + mobile[-2:] if len(mobile) > 4 else "•" * len(mobile)


def _form(value, mobile, error=False):
    return _page(
        "<h1>Verify it's you</h1>"
        f"<p>Enter the 6-digit access code from your Voltix account for <strong dir=\"ltr\">{html.escape(_masked(mobile))}</strong>.</p>"
        f'<form method="post" action="/verify/{html.escape(value)}" autocomplete="off">'
        '<label for="code">Access code</label>'
        '<input id="code" name="code" inputmode="numeric" required pattern="[0-9]{6}" maxlength="6" placeholder="6 digits" autofocus>'
        + ('<p class="err" role="alert">The access code is incorrect, or too many attempts have been made. Please try again later.</p>' if error else "")
        + '<button type="submit">Verify</button></form>'
        "<small>The code is entered on this page only and is never shared with the AI app.</small>"
        '<div class="ar">يُرجى إدخال رمز الدخول المكوّن من ستة أرقام والمسجّل في حسابك لدى Voltix. يُدخَل الرمز في هذه الصفحة فقط، ولا يُشارَك مع تطبيق الذكاء الاصطناعي.</div>'
    )


def _done():
    return _page(
        "<h1>Verification complete</h1><p>Your identity has been confirmed. You may now return to the conversation to continue with your request.</p>"
        '<div class="ar">تم التحقق من هويتك بنجاح. يمكنك الآن العودة إلى المحادثة لمتابعة طلبك.</div>'
    )


def _expired():
    return _page(
        "<h1>This link has expired</h1><p>Please return to the conversation and request a new verification link.</p>"
        '<div class="ar">انتهت صلاحية رابط التحقق. يُرجى العودة إلى المحادثة وطلب رابط جديد.</div>'
    )
