"""The HTML of the simulated job site: the list, a posting and the form.

Pages are made from plain strings and the texts of `texts.py`; every value
that came from the API (a title, the text of a posting) is escaped here or in
`render`, and the script and the style are files served from the same site,
so the page can run under a strict content security policy (no inline script,
no inline style). The texts the script needs sit in a JSON data block.

Every page carries the banner that says this is a simulation and not a part
of the CiteHire application, and no page shows a score, a rank, another
candidate or a requirement the system read out of a posting.
"""

import html
from dataclasses import dataclass

from apply_sim import render
from apply_sim.facts import CITIES, LEVELS, WORK_KINDS, Facts
from apply_sim.texts import LANGS, pick, script_json, t

# The version of the consent and notice texts: a change of a text raises it
# (2: the long consent was cut to one sentence and the notice made apart;
# 3: the form asks for the name, e-mail and phone).
# The value an application records also holds the language the candidate read
# it in.
CONSENT_VERSION = "3"
# Country calling codes for the phone, Turkey first; a number of another
# country is typed with its own "+".
PHONE_CODES = (
    ("TR", "90"),
    ("DE", "49"),
    ("GB", "44"),
    ("US", "1"),
    ("NL", "31"),
    ("FR", "33"),
    ("IT", "39"),
    ("ES", "34"),
    ("AT", "43"),
    ("BE", "32"),
    ("CH", "41"),
    ("SE", "46"),
    ("NO", "47"),
    ("DK", "45"),
    ("FI", "358"),
    ("PL", "48"),
    ("RO", "40"),
    ("BG", "359"),
    ("GR", "30"),
    ("AZ", "994"),
    ("RU", "7"),
    ("UA", "380"),
    ("AE", "971"),
    ("SA", "966"),
    ("IN", "91"),
    ("CN", "86"),
    ("JP", "81"),
    ("HK", "852"),
    ("AU", "61"),
    ("CA", "1"),
)
# Postings on a page of the list. Small on purpose: the demo holds only a
# few postings, and a page size bigger than the list would hide the paging.
JOBS_PER_PAGE = 2


def consent_value(lang: str) -> str:
    """Return the value of the consent header for a language."""
    return f"{CONSENT_VERSION}-{pick(lang)}"


def consent_langs() -> dict[str, str]:
    """Return every accepted consent value with its language."""
    return {consent_value(lang): lang for lang in LANGS}


def switcher(lang: str) -> str:
    """Write the language links of the header."""
    links = []
    for code in LANGS:
        current = ' aria-current="true"' if code == lang else ""
        links.append(
            f'<a href="?lang={code}" lang="{code}"{current}>{code.upper()}</a>'
        )
    label = html.escape(t(lang, "lang_label"))
    return f'<div class="lang" role="group" aria-label="{label}">' + (
        "".join(links) + "</div>"
    )


SUN = (
    '<svg class="sun" viewBox="0 0 24 24" width="18" height="18" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="4"/>'
    '<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2'
    'M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
)
MOON = (
    '<svg class="moon" viewBox="0 0 24 24" width="18" height="18" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round" aria-hidden="true">'
    '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
)


def theme_button(lang: str) -> str:
    """Write the button that switches the light and the dark theme.

    The icon shows the theme the page is in; `theme.js` names the click from
    the two texts here and keeps the choice in the browser.
    """
    to_dark = html.escape(t(lang, "theme_to_dark"), quote=True)
    to_light = html.escape(t(lang, "theme_to_light"), quote=True)
    return (
        '<button type="button" class="icon-btn" id="theme-toggle" '
        f'data-to-dark="{to_dark}" data-to-light="{to_light}" '
        f'aria-label="{to_dark}" title="{to_dark}">{SUN}{MOON}</button>'
    )


def layout(lang: str, title: str, body: str) -> str:
    """Wrap a page body in the site's head, banner and header."""
    site = html.escape(t(lang, "site"))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · {site}</title>
<link rel="stylesheet" href="/static/style.css">
<script src="/static/theme.js"></script>
</head>
<body>
<div class="banner" role="note">{html.escape(t(lang, "banner"))}</div>
<header class="site">
<a class="brand" href="/">
<span class="logo" aria-hidden="true">{site[0]}</span> {site}</a>
<nav><a href="/">{html.escape(t(lang, "nav_jobs"))}</a>
<a href="/saved">{html.escape(t(lang, "nav_saved"))}<span class="badge"
id="saved-count" hidden></span></a>
<a href="/applications">{html.escape(t(lang, "nav_applications"))}</a>
{switcher(lang)}{theme_button(lang)}</nav>
</header>
<main>
{body}
</main>
<footer class="site">{html.escape(t(lang, "footer"))}</footer>
<script type="application/json" id="messages">{script_json(lang)}</script>
<script src="/static/apply.js"></script>
</body>
</html>
"""


@dataclass(frozen=True)
class Card:
    """A posting as the pages show it: the API's fields and the facts."""

    posting_id: str
    title: str
    excerpt: str
    facts: Facts


def attr(value: object) -> str:
    """Escape a value for an attribute in double quotes."""
    return html.escape(str(value), quote=True)


def identity_attrs(card: Card) -> str:
    """Write the data attributes the script keeps a saved posting by."""
    return (
        f'data-id="{attr(card.posting_id)}" data-title="{attr(card.title)}" '
        f'data-company="{attr(card.facts.company)}" '
        f'data-city="{attr(card.facts.city)}"'
    )


def posted_text(lang: str, days: int) -> str:
    """Write how long ago a posting went up."""
    if days == 1:
        return t(lang, "posted_one")
    return t(lang, "posted").replace("{n}", str(days))


def facts_chips(lang: str, facts: Facts) -> str:
    """Write the chips of a posting: work style, level, time, how long ago."""
    chips = [
        t(lang, "full_time"),
        t(lang, f"work_{facts.work}"),
        t(lang, f"level_{facts.level}"),
        posted_text(lang, facts.days_ago),
    ]
    inner = "".join(
        f'<span class="chip">{html.escape(c)}</span>' for c in chips
    )
    applied = html.escape(t(lang, "js_applied_chip"))
    return (
        f'<p class="chips">{inner}'
        f'<span class="chip applied" data-applied-chip hidden>{applied}</span>'
        "</p>"
    )


def save_button(lang: str) -> str:
    """Write the button that keeps a posting in this browser."""
    saved = html.escape(t(lang, "js_saved"), quote=True)
    label = html.escape(t(lang, "js_save"), quote=True)
    return (
        '<button type="button" class="ghost-btn" data-save '
        f'aria-pressed="false" data-on="{saved}" data-off="{label}">'
        f"{BOOKMARK}<span>{html.escape(t(lang, 'js_save'))}</span></button>"
    )


BOOKMARK = (
    '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round" aria-hidden="true">'
    '<path d="M6 3h12v18l-6-4-6 4z"/></svg>'
)


def company_link(card: Card) -> str:
    """Write the company name as a link to its page."""
    return (
        f'<a href="/companies/{attr(card.facts.slug)}">'
        f"{html.escape(card.facts.company)}</a>"
    )


def job_card(lang: str, card: Card) -> str:
    """Write one posting of the list, with the facts the filters read."""
    f = card.facts
    safe_id = attr(card.posting_id)
    searchable = f"{card.title} {f.company}".lower()
    return f"""<article class="job" {identity_attrs(card)}
data-search="{attr(searchable)}" data-work="{f.work}" data-level="{f.level}"
data-where="{attr(f.city)}" data-days="{f.days_ago}">
<h2><a href="/jobs/{safe_id}">{html.escape(card.title)}</a></h2>
<p class="meta">{company_link(card)} · {html.escape(f.city)}</p>
{facts_chips(lang, f)}
<p>{html.escape(card.excerpt)}</p>
<div class="actions">
<a class="button ghost" href="/jobs/{safe_id}">{
        html.escape(t(lang, "card_button"))
    }</a>
{save_button(lang)}
</div>
</article>"""


def file_picker(lang: str) -> str:
    """Write the CV picker: a drop area over a real, focusable file input.

    The input stays in the page (hidden to the eye, not to a keyboard or a
    screen reader) and the label that covers the area opens it, so the
    native dialog, the keyboard and dropping a file all work; the script
    shows the chosen file in the card beside it.
    """
    return f"""<div class="drop" id="drop">
<input id="cv-file" class="drop-input" name="file" type="file"
accept=".pdf,application/pdf,.png,image/png,.jpg,.jpeg,image/jpeg"
aria-labelledby="file-title" aria-describedby="file-help" required>
<label class="drop-area" for="cv-file">
<svg class="icon" viewBox="0 0 24 24" width="30" height="30" fill="none"
stroke="currentColor" stroke-width="1.7" stroke-linecap="round"
stroke-linejoin="round" aria-hidden="true">
<path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5"/>
<path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></svg>
<span class="drop-title">{html.escape(t(lang, "drop_title"))}</span>
<span class="drop-sub">{html.escape(t(lang, "drop_or"))}
<span class="link">{html.escape(t(lang, "drop_choose"))}</span></span>
<span class="drop-types">{html.escape(t(lang, "drop_types"))}</span>
</label>
<div class="picked" id="picked" hidden>
<svg class="icon" viewBox="0 0 24 24" width="26" height="26" fill="none"
stroke="currentColor" stroke-width="1.7" stroke-linecap="round"
stroke-linejoin="round" aria-hidden="true">
<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/>
<path d="M14 3v5h5M9 13h6M9 17h6"/></svg>
<span class="picked-text"><span class="picked-name" id="file-name"></span>
<span class="picked-size muted small" id="file-size"></span></span>
<button type="button" class="link-button" id="file-clear">{
        html.escape(t(lang, "file_remove"))
    }</button>
</div>
</div>"""


def select(lang: str, name: str, options: list[tuple[str, str]]) -> str:
    """Write a labelled drop-down with an "all" choice first."""
    label = html.escape(t(lang, f"filter_{name}"))
    rows = [f'<option value="">{html.escape(t(lang, "filter_all"))}</option>']
    rows += [
        f'<option value="{attr(v)}">{html.escape(text)}</option>'
        for v, text in options
    ]
    return (
        f'<label class="filter">{label}'
        f'<select id="filter-{name}">{"".join(rows)}</select></label>'
    )


def filter_bar(lang: str) -> str:
    """Write the filters and the sort order of the list."""
    work = [(k, t(lang, f"work_{k}")) for k in WORK_KINDS]
    level = [(k, t(lang, f"level_{k}")) for k in LEVELS]
    city = [(c, c) for c in CITIES]
    order = "".join(
        f'<option value="{k}">{html.escape(t(lang, f"sort_{k}"))}</option>'
        for k in ("new", "old", "title")
    )
    return f"""<div class="filters" role="group" aria-label="{
        attr(t(lang, "filter_label"))
    }">
{select(lang, "work", work)}
{select(lang, "city", city)}
{select(lang, "level", level)}
<label class="filter">{html.escape(t(lang, "sort_label"))}
<select id="sort">{order}</select></label>
</div>"""


def count_text(lang: str, number: int) -> str:
    """Write how many postings a list holds."""
    return t(lang, "js_count").replace("{n}", str(number))


def pager(lang: str) -> str:
    """Write the empty place of the page links; the script fills it."""
    label = html.escape(t(lang, "pager_label"), quote=True)
    return f'<nav class="pager" id="pager" aria-label="{label}" hidden></nav>'


def jobs_page(lang: str, cards: list[str], unreachable: bool = False) -> str:
    """Write the list of postings with a search box, filters and a sort."""
    if unreachable:
        listing = f'<p class="notice">{html.escape(t(lang, "list_down"))}</p>'
    elif not cards:
        listing = f'<p class="notice">{html.escape(t(lang, "no_jobs"))}</p>'
    else:
        listing = (
            f'<div class="jobs" id="jobs" data-per-page="{JOBS_PER_PAGE}">'
            + "\n".join(cards)
            + "</div>"
            + pager(lang)
        )
    shown = "" if cards and not unreachable else " hidden"
    body = f"""<section class="hero">
<h1>{html.escape(t(lang, "hero_title"))}</h1>
<p class="muted">{html.escape(t(lang, "hero_sub"))}</p>
<label class="visually-hidden" for="search">{
        html.escape(t(lang, "search_label"))
    }</label>
<input id="search" type="search"
placeholder="{html.escape(t(lang, "search_placeholder"), quote=True)}"
autocomplete="off">
{filter_bar(lang) if cards and not unreachable else ""}
</section>
<p class="count" id="result-count" role="status" aria-live="polite"{shown}>{
        html.escape(count_text(lang, len(cards)))
    }</p>
{listing}
<p id="no-match" class="notice" hidden>{html.escape(t(lang, "no_match"))}</p>
<section id="recent" class="block" hidden>
<h2>{html.escape(t(lang, "recent_title"))}</h2>
<div class="jobs mini" id="recent-list"></div>
</section>"""
    return layout(lang, t(lang, "title_jobs"), body)


def skeleton(lang: str) -> str:
    """Write grey placeholder cards, shown until the script fills the list."""
    label = html.escape(t(lang, "loading"), quote=True)
    one = (
        '<div class="job skeleton" aria-hidden="true"><span class="bar wide">'
        '</span><span class="bar"></span><span class="bar short"></span></div>'
    )
    return (
        f'<div class="jobs" id="skeleton" role="status" aria-label="{label}">'
        + one * 3
        + "</div>"
    )


def stored_page(lang: str, kind: str) -> str:
    """Write the page of saved postings or of applications of this browser.

    The lists live in the browser (`apply.js`), so the page holds only the
    skeleton, the place the script fills and the sentence that says so.
    """
    title = t(lang, "saved_title" if kind == "saved" else "apps_title")
    sub = t(lang, "saved_sub" if kind == "saved" else "apps_sub")
    body = f"""<section class="hero">
<h1>{html.escape(title)}</h1>
<p class="muted">{html.escape(sub)}</p>
</section>
{skeleton(lang)}
<div class="jobs" id="stored-list" data-kind="{kind}" hidden></div>
<p class="notice" id="stored-empty" hidden></p>"""
    return layout(lang, title, body)


def company_page(lang: str, company: str, cards: list[str]) -> str:
    """Write the open postings of one company."""
    if cards:
        listing = '<div class="jobs">' + "\n".join(cards) + "</div>"
    else:
        listing = (
            f'<p class="notice">{html.escape(t(lang, "company_none"))}</p>'
        )
    body = f"""<p class="crumb"><a href="/">{
        html.escape(t(lang, "back_all"))
    }</a></p>
<section class="hero">
<h1>{html.escape(company)}</h1>
<p class="muted">{html.escape(t(lang, "company_title"))}</p>
</section>
{listing}"""
    return layout(lang, company, body)


def similar_block(lang: str, cards: list[str]) -> str:
    """Write the postings that look like the one on the page."""
    if not cards:
        return ""
    return f"""<section class="block">
<h2>{html.escape(t(lang, "similar_title"))}</h2>
<div class="jobs mini">{"".join(cards)}</div>
</section>"""


def job_page(lang: str, card: Card, text: str, similar: list[str]) -> str:
    """Write one posting with the application form beside it."""
    safe_id = attr(card.posting_id)
    f = card.facts
    body = f"""<p class="crumb"><a href="/">{
        html.escape(t(lang, "back_all"))
    }</a></p>
<div class="layout">
<article class="posting" id="posting" {identity_attrs(card)}>
<h1>{html.escape(card.title)}</h1>
<p class="meta">{company_link(card)} · {html.escape(f.city)}</p>
{facts_chips(lang, f)}
<div class="actions">
{save_button(lang)}
<button type="button" class="ghost-btn" id="share" data-done="{
        attr(t(lang, "js_copied"))
    }" data-fail="{attr(t(lang, "js_copy_failed"))}">{SHARE}<span>{
        html.escape(t(lang, "js_share"))
    }</span></button>
</div>
<p class="notice" id="applied-note" hidden></p>
<div class="clamp" id="clamp" data-more="{
        attr(t(lang, "js_read_more"))
    }" data-less="{attr(t(lang, "js_read_less"))}">
{render.posting_html(text, card.title)}
</div>
</article>
<aside class="card apply" id="basvuru">
<h2>{html.escape(t(lang, "apply_title"))}</h2>
<form id="apply-form" data-job="{safe_id}" novalidate>
{who_fields(lang)}
<p class="field-title" id="file-title">{html.escape(t(lang, "file_title"))}</p>
{file_picker(lang)}
<p class="muted small" id="file-help">{html.escape(t(lang, "file_help"))}</p>
<label class="check">
<input id="consent" name="consent" type="checkbox"
data-version="{consent_value(lang)}" required>
<span>{html.escape(t(lang, "consent"))}</span>
</label>
{notice(lang)}
<button id="apply-button" class="button" type="submit">{
        html.escape(t(lang, "apply_button"))
    }</button>
</form>
<p id="apply-status" class="status" role="status" aria-live="polite"
hidden></p>
<div id="receipt" class="receipt" hidden>
<h3>{html.escape(t(lang, "receipt_title"))}</h3>
<p class="muted small">{html.escape(t(lang, "receipt_note"))}</p>
</div>
</aside>
</div>
{similar_block(lang, similar)}"""
    return layout(lang, card.title, body)


SHARE = (
    '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round" aria-hidden="true">'
    '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/>'
    '<path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></svg>'
)


def who_fields(lang: str) -> str:
    """Write the boxes for the name, the e-mail and the phone."""
    codes = "".join(
        f'<option value="{code}"{" selected" if iso == "TR" else ""}>'
        f"{iso} +{code}</option>"
        for iso, code in PHONE_CODES
    )
    return f"""<div class="who">
<label class="field"><span>{html.escape(t(lang, "who_name"))}</span>
<input id="cand-name" type="text" autocomplete="name" maxlength="120"
required></label>
<label class="field"><span>{html.escape(t(lang, "who_email"))}</span>
<input id="cand-email" type="email" autocomplete="email" maxlength="200"
required></label>
<div class="field"><span id="phone-title">{
        html.escape(t(lang, "who_phone"))
    }</span>
<div class="phone">
<select id="cand-code" aria-label="{
        html.escape(t(lang, "who_code"), quote=True)
    }">{codes}</select>
<input id="cand-phone" type="tel" autocomplete="tel-national"
maxlength="30" aria-labelledby="phone-title">
</div></div>
</div>"""


def notice(lang: str) -> str:
    """Write the privacy notice as a fold-out, apart from the consent."""
    keys = (
        "notice_data",
        "notice_use",
        "notice_identity",
        "notice_keep",
        "notice_withdraw",
    )
    items = "".join(f"<li>{html.escape(t(lang, k))}</li>" for k in keys)
    return f"""<details class="notice-box" id="notice">
<summary>{html.escape(t(lang, "notice_title"))}</summary>
<ul>{items}</ul>
<p class="muted small">{html.escape(t(lang, "notice_sample"))}</p>
</details>"""


def message_page(lang: str, title: str, message: str) -> str:
    """Write a page that only says something, such as a missing posting."""
    body = f"""<section class="card narrow">
<h1>{html.escape(title)}</h1>
<p>{html.escape(message)}</p>
<p><a class="button ghost" href="/">{html.escape(t(lang, "back_jobs"))}</a></p>
</section>"""
    return layout(lang, title, body)
