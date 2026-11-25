# Application simulation (`apply_sim/`), outside the product

A small job site that plays the candidate's side: it lists the approved
postings of the demo API, shows one like a job site, takes a CV file after a
consent box and gives a receipt. Since 2026-11-25 it has no withdrawal (a real job site gives no code; the rows below that withdraw describe the earlier version). It is a simulation and not a
part of the CiteHire application: it imports nothing of `src/`, `config.py` or
`eval/` (a test checks this), changes nothing in `src/`, `web/` or the
databases of the application, and uses two endpoints of the demo API
(`GET /postings`, `POST /cvs/file`; the earlier version also used
`POST /applications/withdraw`; the first run of 2026-11-23 below withdrew
through `DELETE /cvs/{pseudonym}` with the API token, which the site no longer
holds). Its own database is `data/apply-sim`.

Run on 2026-11-23 with the demo API (port 8001, `data/demo`) and the real OCR
model, in a real Chrome for the pictures and with `curl` for the requests.

## One application from the first request to the withdrawal

| Step | Result |
|---|---|
| a made-up CV (a name, an e-mail, a phone, a job history) drawn as an image-only PDF, sent to `/jobs/<posting>/apply` with the consent header | 200, a code of 12 characters, 17.6 s (the OCR of one page); the answer holds the code and a message, no pseudonym |
| the pool of the API | 16 CVs before, 17 after |
| the stored text of that CV | 201 characters, first line `[NAME]`; the name, the e-mail and the phone are not in it |
| the application table of the simulation | one row: code, posting, pseudonym, time, consent version `1`; no identity column |
| withdrawal with the code | 200, "verileriniz silindi"; the pool is back at 16; the same code again gives 404 |

## Attempts against the site (no change was needed)

| Attempt | Answer |
|---|---|
| a file of 11 MB | 413, not sent on |
| a text/plain body | 415 |
| no consent header | 422 |
| a posting that does not exist | 404 |
| a posting id that walks up the path (`..%2Fapprovals`) | 404, not forwarded |
| another Host name | 400 |
| GET on the apply address | 405 |
| the API's own documentation addresses | 404 (switched off) |
| a script as the withdrawal code | 404, the answer does not repeat it |
| any file of the site other than the style and the script | 404 |

The pages carry a content security policy that allows the site's own style
and script only (no inline script, no inline style, no frame, no form to
another site); a test checks it. The draft postings, the requirements the
system read out of a posting and every score or rank stay out of the pages (a
test puts a marker in a requirement and looks for it).

47 tests in `tests/test_apply_sim.py` with a stand-in API; `task check:offline`
runs them.

## Adding a posting

The site has no page to add a posting: that is the work of the people who use
the application (employers, recruiters), in the application. For the demo the
interface runs against the demo API (`task web-demo`: the same interface with
`VITE_API_URL` set to the demo API on 8001; checked on 2026-11-23: the Job
screen then shows the 16 candidates of the demo pool, not the working pool), a
posting is pasted, read, corrected and approved on the Job screen, and the site
lists it. The posting was not pasted through that screen in this trial (no
browser driver); the file route below was used instead. For a file,
`task demo-post -- FILE` (`eval/demo.py post`) uploads the text through the
same endpoints the interface uses, lets the model read its requirements and
prints them; the posting stays a draft, which the site does not list, until a
person has read the list and runs `task demo-approve -- ID`. Tried on
2026-11-23 with the real model: a posting with headings and lists was read
into 5 requirements (the model kept "SQL and Excel" as one item: the rule that
splits two skills joined by "and" is for Turkish "ve" and "veya" only, which is
what the person's reading before the approval is for), the draft was not on the
site, and after the approval it was, with its headings and lists drawn. The
demo data now holds that third posting.

## Turkish and English

The site has a TR | EN switch in the header (`?lang=en` in the address, kept in
a `lang` cookie; Turkish by default and for any unknown value). All the texts
are in one dictionary for each language (`apply_sim/texts.py`); a test checks
that both have the same keys and the same fields, that no page shows a raw key
and that the pages of both languages carry the banner. The consent the
candidate ticks is recorded with its version and its language (`1-tr`,
`1-en`) and the answers of the server are in that language. Tried with the
real model on 2026-11-23: an English application (consent `1-en`) was answered
in English, the application row holds `1-en`, the withdrawal with the English
cookie was answered in English and the pool was back at 16; the old consent
value `1` (no language) is refused with 422. The posting text is shown in the
language it was written in (the demo postings are English): it is not
translated.

## Limits

- It is a simulation on the loopback: no rate limit, no bot protection, no
  TLS, no hosting. Putting a site like this on the internet is a decision the
  project has not made.
- The ranking of the application covers the whole pool of the API the
  simulation talks to; a posting has no list of its own applicants in the
  application (that would be a change of the product, and this is not one).
- A withdrawal erases the person, not one application: every application that
  shares the pseudonym ends with it (the API erases the person).
- The pictures were taken from pages with fake API data or the demo data, in
  a headless Chrome; the receipt and error pictures are the real page with
  the state set by hand, because no browser driver was at hand to click.
  A click through the real form was not made; the same requests were made with
  `curl`.
- Only one CV through the OCR model was tried end to end; a hidden
  instruction in a CV is the concern of the main pipeline (its red team) and
  was not repeated here.
- The demo data now holds one more erasure record from this trial.
