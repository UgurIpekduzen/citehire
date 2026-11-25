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

from apply_sim import render
from apply_sim.texts import LANGS, pick, script_json, t

# The version of the consent and notice texts: a change of a text raises it
# (2: the long consent was cut to one sentence and the notice made apart).
# The value an application records also holds the language the candidate read
# it in.
CONSENT_VERSION = "2"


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
<a href="/#geri-cek">{html.escape(t(lang, "nav_withdraw"))}</a>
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


def job_card(lang: str, posting_id: str, title: str, excerpt: str) -> str:
    """Write one posting of the list."""
    safe_id = html.escape(posting_id, quote=True)
    return f"""<article class="job" data-title="{html.escape(title.lower())}">
<h2><a href="/jobs/{safe_id}">{html.escape(title)}</a></h2>
<p class="meta">{html.escape(t(lang, "card_meta"))}</p>
<p>{html.escape(excerpt)}</p>
<a class="button ghost" href="/jobs/{safe_id}">{
        html.escape(t(lang, "card_button"))
    }</a>
</article>"""


def withdraw_form(lang: str) -> str:
    """Write the form that withdraws an application with its code."""
    return f"""<section class="card" id="geri-cek">
<h2>{html.escape(t(lang, "withdraw_title"))}</h2>
<p class="muted">{html.escape(t(lang, "withdraw_note"))}</p>
<form id="withdraw-form" class="inline" novalidate>
<label for="withdraw-code">{html.escape(t(lang, "withdraw_code"))}</label>
<input id="withdraw-code" name="code" autocomplete="off" required>
<button type="submit" class="button danger">{
        html.escape(t(lang, "withdraw_button"))
    }</button>
</form>
<p id="withdraw-result" class="result" role="status" aria-live="polite"></p>
</section>"""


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


def jobs_page(lang: str, cards: list[str], unreachable: bool = False) -> str:
    """Write the list of postings with a search box."""
    if unreachable:
        listing = f'<p class="notice">{html.escape(t(lang, "list_down"))}</p>'
    elif not cards:
        listing = f'<p class="notice">{html.escape(t(lang, "no_jobs"))}</p>'
    else:
        listing = '<div class="jobs" id="jobs">' + "\n".join(cards) + "</div>"
    body = f"""<section class="hero">
<h1>{html.escape(t(lang, "hero_title"))}</h1>
<p class="muted">{html.escape(t(lang, "hero_sub"))}</p>
<label class="visually-hidden" for="search">{
        html.escape(t(lang, "search_label"))
    }</label>
<input id="search" type="search"
placeholder="{html.escape(t(lang, "search_placeholder"), quote=True)}"
autocomplete="off">
</section>
{listing}
<p id="no-match" class="notice" hidden>{html.escape(t(lang, "no_match"))}</p>
{withdraw_form(lang)}"""
    return layout(lang, t(lang, "title_jobs"), body)


def job_page(lang: str, posting_id: str, title: str, text: str) -> str:
    """Write one posting with the application form beside it."""
    safe_id = html.escape(posting_id, quote=True)
    body = f"""<p class="crumb"><a href="/">{
        html.escape(t(lang, "back_all"))
    }</a></p>
<div class="layout">
<article class="posting">
<h1>{html.escape(title)}</h1>
<p class="meta">{html.escape(t(lang, "card_meta"))}</p>
{render.posting_html(text, title)}
</article>
<aside class="card apply" id="basvuru">
<h2>{html.escape(t(lang, "apply_title"))}</h2>
<form id="apply-form" data-job="{safe_id}" novalidate>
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
<p>{html.escape(t(lang, "receipt_code"))}</p>
<p class="code" id="receipt-code"></p>
<p class="muted small">{html.escape(t(lang, "receipt_note"))}
{html.escape(t(lang, "withdraw_note"))}</p>
</div>
</aside>
</div>
{withdraw_form(lang)}"""
    return layout(lang, title, body)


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
