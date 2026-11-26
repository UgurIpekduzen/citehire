"""The simulated job site: a small server of its own, outside the product.

This is a simulation of a candidate applying to a job posting. It is NOT a
part of the CiteHire application: it changes nothing in `src/`, `web/` or the
databases of the application, and it talks to the application's API only as
any outside client would, through two endpoints: `GET /postings` (what is
up) and `POST /cvs/file` (a CV as a file, read by the OCR model, its identity
separated, sent as an application: the posting and the version of the
consent text the person agreed to). The site holds no token of the
application. What it keeps in a small database of its own (`store.py`) is
the note of each application it took: the posting, the pseudonym, the time
and the consent version. A real job site gives no code to withdraw with, so
this one has no withdrawal either: a candidate asks the hiring team, who
erase the person in the application.

What a candidate can do: look at the postings the application has approved,
read one and apply with a CV file after ticking the consent box, in Turkish
or in English (`texts.py`). What a candidate never sees: a score, a rank,
another candidate, or a requirement the system read from a posting. The
site sends no e-mail.

What it is not: a public service. It listens on the loopback, has no rate
limit and no bot protection, and says so; putting a site like this on the
internet is a hosting decision the project has not made.
"""

import os
import re
from pathlib import Path
from urllib.parse import quote, unquote

import httpx
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from apply_sim import pages, render
from apply_sim.facts import facts_of
from apply_sim.store import Store
from apply_sim.texts import COOKIE, LANGS, pick, t

DEFAULT_API = "http://127.0.0.1:8001"
API_VARIABLE = "APPLY_SIM_API"
DATA_VARIABLE = "APPLY_SIM_DATA"
ALLOWED_HOSTS = ("127.0.0.1", "localhost")
FILE_TYPES = ("application/pdf", "image/png", "image/jpeg")
# The same ceiling as the API's, so a file the API would refuse is refused
# here before it is sent on.
MAX_FILE_BYTES = 10 * 1024 * 1024
# A page takes about 17 s on the OCR model and a CV may have five.
API_TIMEOUT_SECONDS = 600
POSTING_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
# How many similar postings a posting page shows.
SIMILAR_MAX = 3
LANG_COOKIE_SECONDS = 365 * 24 * 3600
STATIC = Path(__file__).parent / "static"
STATIC_FILES = {
    "style.css": "text/css",
    "apply.js": "text/javascript",
    "theme.js": "text/javascript",
}
# The typeface of the CiteHire interface (Plus Jakarta Sans and JetBrains
# Mono, both under the SIL Open Font License), served from this site: the
# page loads nothing from another one. Only these files are given out.
FONT_FILES = (
    "plus-jakarta-sans-latin-wght-normal.woff2",
    "plus-jakarta-sans-latin-ext-wght-normal.woff2",
    "jetbrains-mono-latin-wght-normal.woff2",
    "jetbrains-mono-latin-ext-wght-normal.woff2",
)
FONT_CACHE_SECONDS = 7 * 24 * 3600
# The page may load its own style, script and fonts and talk to its own
# server, nothing else: no inline script, no frame, no form to another site.
CSP = (
    "default-src 'none'; style-src 'self'; script-src 'self'; "
    "font-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
# The refusals of the API a candidate is told in plain words, by code.
REFUSED_CODES = (409, 413, 415, 422, 503)


class ApiDownError(Exception):
    """The application's API did not answer."""


def lang_of(request: Request) -> str:
    """Return the language of a request: the address, the cookie, Turkish."""
    asked = request.query_params.get("lang")
    if asked in LANGS:
        return asked
    return pick(request.cookies.get(COOKIE))


def page(request: Request, content: str, status: int = 200) -> HTMLResponse:
    """Answer with a page; a language chosen in the address is remembered."""
    reply = HTMLResponse(content, status)
    asked = request.query_params.get("lang")
    if asked in LANGS:
        reply.set_cookie(
            COOKIE,
            asked,
            max_age=LANG_COOKIE_SECONDS,
            samesite="lax",
            httponly=True,
        )
    return reply


def message(text: str, status: int = 200) -> JSONResponse:
    """Answer with a message a candidate can read."""
    return JSONResponse({"message": text}, status_code=status)


def posting_of(client: httpx.Client, posting_id: str) -> dict | None:
    """Fetch a posting the application has approved, or None.

    Raises:
        ApiDownError: If the API does not answer.
    """
    if not POSTING_ID.match(posting_id):
        return None
    try:
        reply = client.get(f"/postings/{posting_id}")
    except httpx.TransportError as error:
        raise ApiDownError from error
    if reply.status_code != 200:
        return None
    found = reply.json()
    # A draft whose requirements nobody confirmed is not up.
    return found if found.get("approved") and found.get("title") else None


def postings_up(client: httpx.Client) -> list[dict]:
    """List the approved postings with their text.

    Raises:
        ApiDownError: If the API does not answer.
    """
    try:
        listing = client.get("/postings")
    except httpx.TransportError as error:
        raise ApiDownError from error
    if listing.status_code != 200:
        raise ApiDownError
    found = []
    for item in listing.json():
        if item.get("approved") and item.get("title"):
            posting = posting_of(client, item["posting_id"])
            if posting:
                found.append(posting)
    return found


def card_of(posting: dict) -> pages.Card:
    """Make the card of a posting: its fields and the site's facts."""
    text = posting.get("text", "")
    return pages.Card(
        posting["posting_id"],
        posting["title"],
        render.excerpt(text, posting["title"]),
        facts_of(posting["posting_id"], text),
    )


def cards_of(found: list[dict]) -> list[pages.Card]:
    """Make the cards of postings, the newest first."""
    return sorted(
        (card_of(p) for p in found), key=lambda c: (c.facts.days_ago, c.title)
    )


def likeness(card: pages.Card, other: pages.Card) -> int:
    """Count what two postings share: company, work style, level, city."""
    a, b = card.facts, other.facts
    return sum(
        (
            a.company == b.company,
            a.work == b.work,
            a.level == b.level,
            a.city == b.city,
        )
    )


def similar_to(card: pages.Card, cards: list[pages.Card]) -> list[pages.Card]:
    """Return up to three other postings that share the most with one."""
    others = [c for c in cards if c.posting_id != card.posting_id]
    ranked = sorted(others, key=lambda c: -likeness(card, c))
    return [c for c in ranked if likeness(card, c) > 0][:SIMILAR_MAX]


def home(request: Request) -> HTMLResponse:
    """Show the list of postings."""
    lang = lang_of(request)
    try:
        found = postings_up(request.app.state.client)
    except ApiDownError:
        return page(request, pages.jobs_page(lang, [], unreachable=True), 503)
    cards = [pages.job_card(lang, c) for c in cards_of(found)]
    return page(request, pages.jobs_page(lang, cards))


def company(request: Request, slug: str) -> HTMLResponse:
    """Show the open postings of one company."""
    lang = lang_of(request)
    try:
        found = postings_up(request.app.state.client)
    except ApiDownError:
        content = pages.message_page(
            lang, t(lang, "down_title"), t(lang, "down_text")
        )
        return page(request, content, 503)
    mine = [c for c in cards_of(found) if c.facts.slug == slug]
    if not mine:
        content = pages.message_page(
            lang, t(lang, "gone_title"), t(lang, "company_none")
        )
        return page(request, content, 404)
    cards = [pages.job_card(lang, c) for c in mine]
    return page(
        request, pages.company_page(lang, mine[0].facts.company, cards)
    )


def stored(request: Request, kind: str) -> HTMLResponse:
    """Show a page whose list is kept in the browser."""
    return page(request, pages.stored_page(lang_of(request), kind))


def saved(request: Request) -> HTMLResponse:
    """Show the postings this browser saved."""
    return stored(request, "saved")


def applications(request: Request) -> HTMLResponse:
    """Show the applications made from this browser."""
    return stored(request, "applications")


def job(request: Request, posting_id: str) -> HTMLResponse:
    """Show one posting and its application form."""
    lang = lang_of(request)
    client = request.app.state.client
    try:
        found = posting_of(client, posting_id)
        others = postings_up(client) if found else []
    except ApiDownError:
        content = pages.message_page(
            lang, t(lang, "down_title"), t(lang, "down_text")
        )
        return page(request, content, 503)
    if not found:
        content = pages.message_page(
            lang, t(lang, "gone_title"), t(lang, "gone_text")
        )
        return page(request, content, 404)
    card = card_of(found)
    similar = [
        pages.job_card(lang, c) for c in similar_to(card, cards_of(others))
    ]
    content = pages.job_page(lang, card, found.get("text", ""), similar)
    return page(request, content)


async def read_limited(request: Request) -> bytes | None:
    """Read the body of a request; None when it is over the file ceiling."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_FILE_BYTES:
        return None
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_FILE_BYTES:
            return None
    return bytes(data)


def who_applies(headers) -> dict[str, str] | None:
    """Read who applies from the page's headers, for the API.

    The values come percent-encoded and go on to the API the same way; this
    site keeps none of them. The phone takes its country code, set off by a
    space, unless it brings its own "+". None when the name or the e-mail is
    missing.
    """
    name = unquote(headers.get("x-candidate-name", "")).strip()
    email = unquote(headers.get("x-candidate-email", "")).strip()
    if not name or "@" not in email:
        return None
    phone = unquote(headers.get("x-candidate-phone", "")).strip()
    code = headers.get("x-candidate-phone-code", "").strip()
    if phone and not phone.startswith("+") and code.isdigit():
        phone = f"+{code} {phone.lstrip('0')}"
    sent = {"X-Candidate-Name": name, "X-Candidate-Email": email}
    if phone:
        sent["X-Candidate-Phone"] = phone
    return {key: quote(value, safe="") for key, value in sent.items()}


def forward(
    client: httpx.Client,
    data: bytes,
    kind: str,
    posting_id: str,
    consent: str,
    who: dict[str, str],
) -> httpx.Response | None:
    """Send the file on to the API as an application for a posting.

    The API notes that the person applied to this posting and which version
    of the consent text they agreed to; None when the API does not answer.
    """
    try:
        return client.post(
            "/cvs/file",
            params={
                "source": "application",
                "posting_id": posting_id,
                "consent": consent,
            },
            content=data,
            headers={"Content-Type": kind, **who},
        )
    except httpx.TransportError:
        return None


def refusal_of(lang: str, reply: httpx.Response | None) -> JSONResponse:
    """Say in a candidate's words why the API took no CV."""
    if reply is None:
        return message(t(lang, "down_text"), 503)
    if reply.status_code == 404:
        # The posting was closed between the page and the file.
        return message(t(lang, "gone_text"), 404)
    if reply.status_code in REFUSED_CODES:
        text = t(lang, f"r_{reply.status_code}")
        return message(text, reply.status_code)
    return message(t(lang, "r_other"), 502)


async def apply(request: Request, posting_id: str) -> JSONResponse:
    """Take an application: a CV file, with the consent in a header.

    The header holds the version of the consent text and the language the
    candidate read it in (`1-tr`, `1-en`); the answer is in that language.
    """
    state = request.app.state
    consent = request.headers.get("x-consent", "")
    lang = pages.consent_langs().get(consent) or lang_of(request)
    kind = request.headers.get("content-type", "").split(";")[0].strip()
    if kind not in FILE_TYPES:
        return message(t(lang, "r_415"), 415)
    if consent not in pages.consent_langs():
        return message(t(lang, "m_no_consent"), 422)
    who = who_applies(request.headers)
    if who is None:
        return message(t(lang, "m_no_name"), 422)
    try:
        found = await run_in_threadpool(posting_of, state.client, posting_id)
    except ApiDownError:
        return message(t(lang, "down_text"), 503)
    if not found:
        return message(t(lang, "gone_text"), 404)
    data = await read_limited(request)
    if data is None:
        return message(t(lang, "r_413"), 413)
    reply = await run_in_threadpool(
        forward, state.client, data, kind, posting_id, consent, who
    )
    if reply is None or reply.status_code != 200:
        return refusal_of(lang, reply)
    body = reply.json()
    code = await run_in_threadpool(
        state.store.record,
        posting_id,
        body["pseudonym"],
        consent,
        body.get("withdraw_code", ""),
    )
    if not code:
        # The API had already a note for this person and posting.
        return JSONResponse({"received": False, "message": t(lang, "m_again")})
    return JSONResponse({"received": True, "message": t(lang, "m_received")})


def static(name: str) -> Response:
    """Serve the style or the script of the site."""
    kind = STATIC_FILES.get(name)
    if kind is None:
        return Response(status_code=404)
    return Response((STATIC / name).read_bytes(), media_type=kind)


def font(name: str) -> Response:
    """Serve one of the typeface files of the site."""
    if name not in FONT_FILES:
        return Response(status_code=404)
    return Response(
        (STATIC / "fonts" / name).read_bytes(),
        media_type="font/woff2",
        headers={"Cache-Control": f"public, max-age={FONT_CACHE_SECONDS}"},
    )


async def secure(request: Request, call_next) -> Response:
    """Add the headers that keep a page from being used by another site."""
    reply = await call_next(request)
    reply.headers["Content-Security-Policy"] = CSP
    reply.headers["X-Content-Type-Options"] = "nosniff"
    reply.headers["Referrer-Policy"] = "no-referrer"
    # A page is never kept; a font file says how long it may be.
    reply.headers.setdefault("Cache-Control", "no-store")
    return reply


def create_app(client: httpx.Client, store: Store) -> FastAPI:
    """Make the site over an API client and a store (stand-ins in tests)."""
    app = FastAPI(
        title="Application simulation (not CiteHire)",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.client = client
    app.state.store = store
    app.middleware("http")(secure)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=list(ALLOWED_HOSTS)
    )
    app.add_api_route("/", home, methods=["GET"], response_class=HTMLResponse)
    app.add_api_route(
        "/jobs/{posting_id}", job, methods=["GET"], response_class=HTMLResponse
    )
    app.add_api_route("/jobs/{posting_id}/apply", apply, methods=["POST"])
    app.add_api_route(
        "/companies/{slug}",
        company,
        methods=["GET"],
        response_class=HTMLResponse,
    )
    app.add_api_route(
        "/saved", saved, methods=["GET"], response_class=HTMLResponse
    )
    app.add_api_route(
        "/applications",
        applications,
        methods=["GET"],
        response_class=HTMLResponse,
    )
    app.add_api_route("/static/fonts/{name}", font, methods=["GET"])
    app.add_api_route("/static/{name}", static, methods=["GET"])
    return app


def create_default_app() -> FastAPI:
    """Make the site over the demo API and a database of its own."""
    root = Path(__file__).resolve().parent.parent
    data = Path(os.environ.get(DATA_VARIABLE) or root / "data" / "apply-sim")
    client = httpx.Client(
        base_url=os.environ.get(API_VARIABLE, DEFAULT_API),
        timeout=API_TIMEOUT_SECONDS,
    )
    return create_app(client, Store(data / "applications.db"))
