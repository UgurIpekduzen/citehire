"""Walk through the screens of the interface and record a video.

The bot drives a real browser like a person would: it extracts and approves
the requirements of a synthetic posting, applies to it as a made-up
candidate on the job site simulation (`apply_sim/`, not a part of the
product; only when TOUR_SITE names one over the same API), adds six CV
files (PDFs the OCR model reads), opens a candidate card and asks a
question, proposes
and approves one invitation (it goes to MailDev only), opens that e-mail in
MailDev's own page (only when TOUR_MAIL names it), moves that
interview and cancels it, each change approved as well, and looks at the
system screen. At the end it erases the CVs it added, through the API's own
erasure (`DELETE /cvs/{pseudonym}`), so the next tour adds them afresh and
the video shows a first upload, not "already in the pool", and the pool
does not grow by six a run. It pauses PAUSE_SECONDS on every screen so
the video can be followed, and scrolls a screen once, when the page
changes (see `pause`).

What it does not do: judge whether a screen looks right. It reports only
steps that failed to run; a person watches the video for the rest.
"""

import json
import os
import random
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta
from datetime import time as clock
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import (
    Locator,
    Page,
    Route,
    expect,
    sync_playwright,
)

BASE_URL = os.environ.get("TOUR_URL", "http://127.0.0.1:5173")
API_URL = os.environ.get("TOUR_API", "http://127.0.0.1:8000")
# The job site simulation, which must send to the same API; empty leaves
# its step out.
SITE_URL = os.environ.get("TOUR_SITE", "")
# MailDev's page, where the sent invitation is shown; empty leaves its step
# out. The meeting room itself is not shown: its link opens only in the
# window of the meeting, and the tour's meeting is days ahead.
MAIL_URL = os.environ.get("TOUR_MAIL", "")
OUT_DIR = Path(os.environ.get("TOUR_OUT", "/out"))
# The CV files the bot adds (`task web:tour` writes them first).
CV_DIR = Path(os.environ.get("TOUR_CVS", "/cvs"))
# The pause asked for between two screens.
PAUSE_SECONDS = 5
# Real model calls: requirement extraction takes seconds, the first
# ranking about half a minute.
SLOW_MS = 300_000

# The language of the interface: "tr" (the default) or "en". The bot finds
# buttons and fields by their visible words, so each Turkish word it uses has
# its English text in the table below, taken from web/src/locales/en. A
# partial text is enough where the button's name is longer (a name is matched
# as a part of the label unless the call says exact).
LANG = os.environ.get("TOUR_LANG", "tr")
EN = {
    "Ana menü": "Main menu",
    "Dosya seçin (.pdf, .png, .jpg)": "Choose files (.pdf, .png, .jpg)",
    "+ CV ekleyin": "+ Add CVs",
    "CV’yi ekleyin": "CVs",
    "adayının anonim metnini inceleyin": (
        "Inspect the anonymous text of candidate"
    ),
    "Yakınlaştırın": "Zoom in",
    "Özgün boyuta dönün": "Back to the original size",
    "Kapatın": "Close",
    "İlan": "Job",
    "İş tanımı": "Job description",
    "Gereksinimleri çıkarın": "Extract requirements",
    "Onaylayın ve kısa listeyi oluşturun": "Approve and create the shortlist",
    "Soru": "Question",
    "Adayın Docker deneyimi var mı?": (
        "Does the candidate have Docker experience?"
    ),
    "Kısa Liste": "Shortlist",
    "Sorun": "Ask",
    "Soru sorun": "Ask a question",
    "Görüşme önerin": "Propose an interview",
    "İşe Alım Uzmanı": "Recruiter",
    "İşe Alan Yönetici": "Hiring Manager",
    "Uzman olarak devam edin": "Continue as recruiter",
    "Yönetici olarak devam edin": "Continue as hiring manager",
    "Başlangıç": "Start",
    "Tarih": "Date",
    "Saat": "Time",
    "Öneriyi kuyruğa ekleyin": "Add the proposal to the queue",
    "Onaylayın ve gönderin": "Approve and send",
    "Karşılıyor say": "Count as met",
    "Görüşmeler": "Interviews",
    "Bugün": "Today",
    "Sonraki hafta": "Next week",
    "Süre (dakika)": "Length (minutes)",
    "Yeniden planlayın": "Reschedule",
    "Değişikliği kuyruğa ekleyin": "Add the change to the queue",
    "onay kuyruğunda": "in the approval queue",
    "Yeniden planlama": "Reschedule",
    "Gönderilen değişiklik: 1": "Changes sent: 1",
    "İptal önerin": "Propose cancellation",
    "Evet, iptal önerin": "Yes, propose cancellation",
    "Görüşmeler yükleniyor…": "Loading the interviews…",
    "Onay": "Approvals",
    "Sistem": "System",
}


def t(turkish: str) -> str:
    """Return the text of the interface in the language of the tour."""
    return EN[turkish] if LANG == "en" else turkish


POSTING = (
    "Senior Data Engineer\n"
    "We build data pipelines for an e-commerce company.\n"
    "Required: Python, SQL, Apache Spark, at least 3 years of experience.\n"
    "Preferred: AWS, Docker, Kubernetes, fluent English.\n"
)

FAILED: list[str] = []
# The pseudonyms of the CVs the tour's files became, erased at the end.
PSEUDONYMS: list[str] = []
# The candidate the tour invited, so the interviews step moves that one.
INVITED: list[str] = []
# The start of that invitation, to find its block in the calendar.
SLOT: list[datetime] = []


# The page is taller than the 720 pixel window, so a still picture hides its
# lower part. The first pause on a page scrolls down, holds the bottom, and
# scrolls back up; the next pauses on the same page only hold it.
# A short page takes two seconds each way and one second of rest, which add
# up to the five seconds; a long page is scrolled at a speed the eye can
# follow, up to eight seconds each way, so it takes longer than the five.
MIN_SCROLL_SECONDS = 2
MAX_SCROLL_SECONDS = 8
SCROLL_PIXELS_PER_SECOND = 700
REST_SECONDS = 1

SCROLL_JS = """
async ([least, most, speed, rest]) => {
  const root = document.scrollingElement;
  const far = root.scrollHeight - window.innerHeight;
  if (far <= 8) return 0;
  const seconds = Math.min(most, Math.max(least, far / speed));
  const ease = t => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
  const move = (from, to) => new Promise(done => {
    const start = performance.now();
    const tick = now => {
      const t = Math.min(1, (now - start) / (seconds * 1000));
      root.scrollTop = from + (to - from) * ease(t);
      if (t < 1) requestAnimationFrame(tick); else done();
    };
    requestAnimationFrame(tick);
  });
  const from = root.scrollTop;
  await move(from, far);
  await new Promise(resolve => setTimeout(resolve, rest * 1000));
  await move(far, 0);
  return far;
}
"""


# The path of the page the last pause was on: a pause scrolls only when the
# page is another one (the video would go up and down all the time otherwise).
LAST_PAGE: list[str] = []


def pause(page: Page) -> None:
    """Hold the current screen so it can be seen in the video.

    A page longer than the window is scrolled down and back up once, in the
    first pause after the page changed (another screen or another card), so
    the whole screen is shown; the pauses that follow on the same page only
    hold it. A large view that covers the page (the enlarged question panel)
    is only held.
    """
    here = urlparse(page.url).path
    changed = not LAST_PAGE or LAST_PAGE[-1] != here
    LAST_PAGE[:] = [here]
    if changed and page.locator(".backdrop").count() == 0:
        far = page.evaluate(
            SCROLL_JS,
            [
                MIN_SCROLL_SECONDS,
                MAX_SCROLL_SECONDS,
                SCROLL_PIXELS_PER_SECOND,
                REST_SECONDS,
            ],
        )
        if far:
            print(f"  scrolled {far} px down and back", flush=True)
            return
    page.wait_for_timeout(PAUSE_SECONDS * 1000)


def note(text: str) -> None:
    """Say what the tour waits for, with the time, before a long wait.

    `task follow` shows the tail of the tour's log; without these lines a
    step that waits minutes for the model looks the same as a stuck one.
    """
    print(f"  ... {text} ({datetime.now():%H:%M:%S})", flush=True)


def step(page: Page, place: str, name: str, action) -> None:
    """Run one step; note a failure and go on so the video continues.

    Args:
        page: The browser page the tour drives.
        place: Where the step stands in the tour, as `2/7`.
        name: The screen's name, printed in the log.
        action: The function that walks the screen.
    """
    print(f"> [{place}] {name} ({datetime.now():%H:%M:%S})", flush=True)
    started = time.monotonic()
    try:
        action(page)
    except Exception as error:  # noqa: BLE001 - the tour must go on
        FAILED.append(name)
        print(f"  FAILED: {str(error).splitlines()[0]}", flush=True)
        page.screenshot(path=str(OUT_DIR / f"failed-{len(FAILED)}.png"))
        return
    print(f"  ok in {time.monotonic() - started:.0f} s", flush=True)


def go_to(page: Page, label: str) -> None:
    """Click one entry of the main menu."""
    nav = page.get_by_role("navigation", name=t("Ana menü"))
    nav.get_by_role("link", name=label, exact=True).click()


def expect_animation(page: Page, selector: str, name: str) -> None:
    """Fail the step when an element does not run the named animation.

    The computed style keeps the animation name after it ends, so the
    check is not a race with the 0.3 second the animation lasts.
    """
    found = page.locator(selector).first.evaluate(
        "element => getComputedStyle(element).animationName"
    )
    if found != name:
        raise AssertionError(f"{selector}: animation {found!r}, not {name!r}")


def pool(page: Page) -> None:
    """Add six CV files; the OCR model reads each page.

    The files are chosen in the side panel, listed, and sent with the
    panel's add button; a batch where every file went in closes the panel.
    """
    # A load of its own: the tour may come from the job site.
    page.goto(f"{BASE_URL}/pool?lang={LANG}")
    pause(page)
    files = sorted(str(p) for p in CV_DIR.glob("*.pdf"))
    page.get_by_role("button", name=t("+ CV ekleyin")).click()
    panel = page.get_by_role("dialog")
    panel.get_by_label(
        t("Dosya seçin (.pdf, .png, .jpg)"), exact=True
    ).set_input_files(files)
    pause(page)
    page.route("**/cvs/file*", keep_upload)
    panel.get_by_role("button", name=t("CV’yi ekleyin")).click()
    note(f"the OCR model reads {len(files)} CVs")
    # The panel closes when every file went in, whether added, updated or
    # already in the pool. Waiting for the words "CV added" failed on
    # 2026-12-05 when the six CVs of an earlier tour were already there.
    panel.wait_for(state="detached", timeout=SLOW_MS)
    page.unroute("**/cvs/file*", keep_upload)
    print(f"  {len(PSEUDONYMS)} CVs kept for the erasure", flush=True)
    pause(page)
    # The output window: what the agent reads of one CV, zoomed in and back.
    page.get_by_role(
        "button", name=t("adayının anonim metnini inceleyin")
    ).last.click()
    page.get_by_role("dialog").wait_for()
    pause(page)
    page.get_by_role("button", name=t("Yakınlaştırın")).click()
    page.get_by_role("button", name=t("Yakınlaştırın")).click()
    pause(page)
    page.get_by_role("button", name=t("Özgün boyuta dönün")).click()
    page.get_by_role("button", name=t("Kapatın")).click()
    page.get_by_role("dialog").wait_for(state="detached")


def job(page: Page) -> None:
    """Extract, look at and approve the requirements."""
    page.goto(f"{BASE_URL}/?lang={LANG}")
    # The first screen of the tab is the choice of a role.
    pause(page)
    work_as(page, ASKER)
    page.get_by_label(t("İş tanımı"), exact=True).fill(POSTING)
    pause(page)
    page.get_by_role("button", name=t("Gereksinimleri çıkarın")).click()
    approve = page.get_by_role(
        "button", name=t("Onaylayın ve kısa listeyi oluşturun")
    )
    note("the model extracts the requirements")
    # The button stays disabled until there are requirements. The heading of
    # the list is on the page before that, so waiting for it showed them for
    # half a second.
    expect(approve).to_be_enabled(timeout=SLOW_MS)
    # Scroll once more, so the list that just came is seen.
    LAST_PAGE.clear()
    pause(page)
    approve.click()
    page.wait_for_url("**/shortlist*")


def job_site(page: Page) -> None:
    """Apply to the posting on the job site simulation, as a candidate."""
    before = {cv["pseudonym"] for cv in api_call("/cvs")}
    who = json.loads((CV_DIR / "applicant" / "who.json").read_text("utf-8"))
    page.goto(f"{SITE_URL}/?lang={LANG}")
    card = page.locator("article.job", has_text=POSTING.splitlines()[0])
    card.first.wait_for()
    pause(page)
    card.first.locator("h2 a").click()
    page.locator("#cand-name").fill(who["name"])
    page.locator("#cand-email").fill(who["email"])
    page.locator("#cv-file").set_input_files(
        str(CV_DIR / "applicant" / "cv.pdf")
    )
    page.locator("#consent").check()
    page.locator("#apply-form").scroll_into_view_if_needed()
    page.wait_for_timeout(PAUSE_SECONDS * 1000)
    page.locator("#apply-button").click()
    note("the OCR model reads the application")
    receipt = page.locator("#receipt")
    receipt.wait_for(timeout=SLOW_MS)
    receipt.scroll_into_view_if_needed()
    page.wait_for_timeout(PAUSE_SECONDS * 1000)
    # The site sends the file itself, so the pool says what came in.
    after = {cv["pseudonym"] for cv in api_call("/cvs")}
    PSEUDONYMS.extend(sorted(after - before))


def shortlist(page: Page) -> None:
    """Wait for the ranking, then look at the list."""
    go_to(page, t("Kısa Liste"))
    # The wait: a counter of judged CVs, and a bar that starts to fill
    # once the first CV is done (a new posting is judged from the start).
    count = page.locator(".waiting-count")
    count.wait_for(timeout=60_000)
    print(f"  counter: {count.inner_text()}", flush=True)
    note("the model judges the pool for the posting")
    page.locator('[role="progressbar"]').wait_for(timeout=SLOW_MS)
    # The best candidates so far, as pseudonyms (never an identity).
    page.locator(".waiting-best-row").first.wait_for(timeout=SLOW_MS)
    rows = page.locator(".waiting-best-row").all_inner_texts()
    print(f"  best so far: {len(rows)} rows", flush=True)
    print(f"  counter: {count.inner_text()}", flush=True)
    first = page.locator('a[href^="/candidate/"]').first
    first.wait_for(timeout=SLOW_MS)
    pause(page)


def settle_years(page: Page) -> None:
    """Answer the years questions the card waits with, if there are any.

    The first invitation is refused while one waits. The answers are kept
    for the tour's own posting. The buttons stay after an answer (it can be
    changed), so each question is answered once and the server's reply is
    waited for.
    """
    waiting = page.get_by_role("button", name=t("Karşılıyor say"))
    for number in range(waiting.count()):
        with page.expect_response("**/checks") as reply:
            waiting.nth(number).click()
        if not reply.value.ok:
            raise RuntimeError("a years answer was refused")
        pause(page)


def own_card(page: Page) -> Locator:
    """Return the link to the best of the tour's own candidates listed.

    The pool is the person's own and an older CV may lead the list; one
    with a years question open on another posting cannot be invited
    (2026-12-09), and its records are not the tour's to answer. The CVs the
    tour added are fresh, so the first of them in the list is taken.
    """
    links = page.locator('a[href^="/candidate/"]')
    links.first.wait_for()
    for number in range(links.count()):
        address = links.nth(number).get_attribute("href") or ""
        if any(code in address for code in PSEUDONYMS):
            return links.nth(number)
    raise RuntimeError("none of the tour's candidates is on the shortlist")


def candidate(page: Page) -> None:
    """Open a card of the tour's own and ask one question in its panel."""
    own_card(page).click()
    ask = page.get_by_role("button", name=t("Soru sorun"), exact=True)
    ask.wait_for(timeout=SLOW_MS)
    pause(page)
    ask.click()
    expect_animation(page, ".backdrop", "ask-fade")
    # The question opens in a window of the middle, which has no motion
    # of its own: the backdrop's fade is the one checked.
    page.locator(".ask-dialog").wait_for()
    page.get_by_label(t("Soru"), exact=True).fill(
        t("Adayın Docker deneyimi var mı?")
    )
    page.get_by_role("button", name=t("Sorun"), exact=True).click()
    page.locator(".bubble.agent").wait_for(timeout=SLOW_MS)
    expect_animation(page, ".bubble.you", "bubble-you")
    expect_animation(page, ".bubble.agent", "bubble-agent")
    pause(page)
    page.get_by_role("button", name=t("Kapatın"), exact=True).click()
    page.locator(".ask-dialog").wait_for(state="detached", timeout=2000)
    page.wait_for_timeout(1000)
    settle_years(page)
    # The card's own button opens the proposal form with this candidate
    # chosen, as a person would: the tour's best candidate of the list.
    page.get_by_role("link", name=t("Görüşme önerin")).click()


def next_open_day() -> date:
    """Return the next day an interview may be planned on.

    The API refuses a day off or a holiday, so the day is read from its
    schedule: from tomorrow on, a working weekday that is no special day.
    """
    with urllib.request.urlopen(f"{API_URL}/schedule", timeout=10) as reply:
        plan = json.load(reply)
    skipped = {d["day"] for d in plan["special_days"]}
    day = date.today() + timedelta(days=1)
    while (
        day.isoweekday() not in plan["work_days"] or day.isoformat() in skipped
    ):
        day += timedelta(days=1)
    return day


# The tour asks in one role and decides in the other: the recruiter does not
# decide. The values are the ones the API takes.
ASKER, DECIDER = "recruiter", "manager"
ROLE_NAMES = {ASKER: "İşe Alım Uzmanı", DECIDER: "İşe Alan Yönetici"}
ROLE_STARTS = {
    ASKER: "Uzman olarak devam edin",
    DECIDER: "Yönetici olarak devam edin",
}


def api_call(
    path: str, body: dict | None = None, method: str | None = None
) -> object:
    """Call the API with the token; a body makes it a POST."""
    request = urllib.request.Request(
        f"{API_URL}{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ['API_TOKEN']}",
        },
        method=method,
    )
    with urllib.request.urlopen(request, timeout=10) as reply:
        return json.load(reply)


def keep_upload(route: Route) -> None:
    """Send a CV file of the page to the API and keep its pseudonym.

    The tour sends the request itself and hands the answer to the page
    unchanged: the browser drops the body of an answer to a large upload
    from what it keeps for Playwright ("evicted from inspector cache"), so
    listening to the page's answers erased none of six (2026-12-05).
    """
    if route.request.method != "POST":
        route.fallback()
        return
    answer = route.fetch(timeout=SLOW_MS)
    if answer.ok:
        PSEUDONYMS.append(answer.json()["pseudonym"])
    route.fulfill(response=answer)


def erase_uploaded() -> None:
    """Erase the CVs of the tour's files, each with its identity.

    Every one the tour sent goes, added, updated or already in the pool:
    the files are the tour's own. The erasure is recorded under the
    recruiter's role like any other, closes the requests of that candidate that
    were not carried out and keeps those that were.
    """
    for pseudonym in dict.fromkeys(PSEUDONYMS):
        api_call(f"/cvs/{pseudonym}?erased_by={ASKER}", method="DELETE")
    print(f"  erased {len(set(PSEUDONYMS))} CVs of the tour", flush=True)


def work_as(page: Page, role: str) -> None:
    """Take a role: on the choice screen, or by way of the top bar."""
    page.locator(".role-switch, .role-card").first.wait_for()
    switch = page.locator(".role-switch")
    if switch.count():
        if t(ROLE_NAMES[role]) in switch.inner_text():
            return
        switch.click()
    page.get_by_role("button", name=t(ROLE_STARTS[role])).click()


def free_start(wanted: datetime, minutes: int) -> datetime:
    """Return the free time nearest to a wanted local time, as local time.

    Asks the API (the schedule's own rules and the other interviews), so
    the proposal the tour makes is never refused for a clash.
    """
    body = json.dumps(
        {
            "starts_at": wanted.astimezone().isoformat(),
            "minutes": minutes,
            "min_days": 1,
        }
    ).encode()
    request = urllib.request.Request(
        f"{API_URL}/schedule/suggest",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ['API_TOKEN']}",
        },
    )
    with urllib.request.urlopen(request, timeout=10) as reply:
        found = json.load(reply)["starts_at"]
    if not found:
        raise RuntimeError("no free time was found")
    return datetime.fromisoformat(found).astimezone().replace(tzinfo=None)


def approvals(page: Page) -> None:
    """Key, new proposal, approval and sending."""
    page.wait_for_url("**/approvals?candidate=*")
    pause(page)
    work_as(page, ASKER)
    # A quarter-hour slot of the afternoon, chosen at random and then moved
    # to the nearest free time: earlier tours left meetings on the same day
    # and a free slot keeps this one in view (a clash is refused).
    wanted = datetime.combine(next_open_day(), clock(14, 0)) + timedelta(
        minutes=15 * random.randrange(9)
    )
    start = free_start(wanted, 45)
    SLOT.append(start)
    # The start is a day box and a time box under one name; the day box
    # takes the form YYYY-MM-DD in either language.
    box = page.get_by_role("group", name=t("Başlangıç"), exact=True)
    box.get_by_label(t("Tarih"), exact=True).fill(start.strftime("%Y-%m-%d"))
    box.get_by_label(t("Saat"), exact=True).fill(start.strftime("%H:%M"))
    page.get_by_role("button", name=t("Öneriyi kuyruğa ekleyin")).click()
    # The panel closes once the proposal is in the queue, and the queue then
    # opens it; before that, another waiting request may be the one open.
    page.get_by_role("dialog").wait_for(state="hidden", timeout=60_000)
    page.locator("article").first.wait_for(timeout=60_000)
    INVITED.append(page.locator("article").first.get_attribute("aria-label"))
    pause(page)
    work_as(page, DECIDER)
    page.get_by_role("button", name=t("Onaylayın ve gönderin")).first.click()
    # A refused or failed step fails here, not two screens later.
    page.locator("article .chip.ok").wait_for(timeout=60_000)
    pause(page)


def mail(page: Page) -> None:
    """Show the invitation the approval sent, as MailDev received it.

    The newest message is the tour's invitation: the approval step waits
    until the request is sent. MailDev opens a message by its id in the
    address; the tour then goes back to the application.
    """
    with urllib.request.urlopen(f"{MAIL_URL}/email", timeout=10) as answer:
        messages = json.load(answer)
    if not messages:
        raise RuntimeError("MailDev holds no message")
    newest = max(messages, key=lambda m: m.get("time") or m.get("date") or "")
    page.goto(MAIL_URL)
    page.wait_for_timeout(2000)
    page.goto(f"{MAIL_URL}/#/email/{newest['id']}")
    page.get_by_text(newest["subject"]).first.wait_for()
    page.wait_for_timeout(PAUSE_SECONDS * 2000)
    page.goto(f"{BASE_URL}/approvals?lang={LANG}")
    page.get_by_role("navigation", name=t("Ana menü")).wait_for()


def approve_waiting(page: Page, code: str) -> None:
    """Approve and send the waiting request of one candidate code.

    The queue opens on the waiting request whose meeting is nearest, which
    may be one an earlier tour left; the tour's own is picked by its code.
    """
    go_to(page, t("Onay"))
    work_as(page, DECIDER)
    page.locator(".queue-item", has_text=code).first.click()
    button = page.get_by_role("button", name=t("Onaylayın ve gönderin")).first
    button.wait_for(timeout=60_000)
    button.click()
    page.wait_for_timeout(3000)


def week_block(page: Page, minutes: int) -> Locator:
    """Find the invited candidate's interview in the calendar on screen.

    The calendar opens on the week of the next interview, which may not be
    this one: go to today's week and on to the week of the meeting, then
    find the block with the time of the meeting (the length changes when it
    is moved, so the end time is given). The block is found by its time
    alone: it is called by the candidate's name, which the tour does not
    know (the tab sees names since 2026-12-06),
    and the tour's slot holds no other meeting.
    """
    start = SLOT[0]
    monday = lambda d: d.date() - timedelta(days=d.weekday())  # noqa: E731
    weeks = (monday(start) - monday(datetime.now())).days // 7
    page.get_by_role("button", name=t("Bugün")).click()
    for _ in range(weeks):
        page.get_by_role("button", name=t("Sonraki hafta")).click()
    end = start + timedelta(minutes=minutes)
    return page.get_by_role(
        "button",
        # Both languages show the 24 hour clock.
        name=re.compile(rf"^.+, {start:%H:%M}.{end:%H:%M}, "),
    ).first


def open_card(page: Page, minutes: int) -> Locator:
    """Pick the invited candidate's interview in the calendar; its box.

    The box opens beside the meeting; its new-time and cancel buttons open
    the full card below the calendar, which the steps find on the page.
    """
    go_to(page, t("Görüşmeler"))
    block = week_block(page, minutes)
    block.scroll_into_view_if_needed()
    pause(page)
    block.click()
    # One box is open at a time; it is named by the candidate's name.
    return page.get_by_role("dialog")


def expect_gone(page: Page, invited: str, minutes: int) -> None:
    """Fail when a cancelled interview is still in the calendar.

    The list is read first, so a calendar still loading is not taken for
    one without the interview.
    """
    go_to(page, t("Görüşmeler"))
    page.get_by_role("heading", name=t("Görüşmeler"), level=1).wait_for()
    page.get_by_text(t("Görüşmeler yükleniyor…")).wait_for(state="detached")
    if week_block(page, minutes).count() > 0:
        raise RuntimeError(f"the cancelled interview of {invited} is shown")


def interviews(page: Page) -> None:
    """Move the sent invitation, then cancel it, each approved."""
    invited = INVITED[0]
    go_to(page, t("Görüşmeler"))
    pause(page)
    work_as(page, ASKER)

    card = open_card(page, 45)
    card.get_by_role("button", name=t("Yeniden planlayın")).click()
    # The change is asked in a window of its own: only one is ever open.
    form = page.get_by_role("dialog").locator("form")
    form.get_by_label(t("Süre (dakika)")).fill("30")
    pause(page)
    form.get_by_role("button", name=t("Değişikliği kuyruğa ekleyin")).click()
    page.get_by_text(t("onay kuyruğunda")).first.wait_for(timeout=SLOW_MS)
    pause(page)
    approve_waiting(page, invited)
    # The queue names the change; then the interview shows it was sent.
    page.get_by_text(t("Yeniden planlama"), exact=True).first.wait_for()
    pause(page)
    go_to(page, t("Görüşmeler"))
    work_as(page, ASKER)
    card = open_card(page, 30)
    card.get_by_text(t("Gönderilen değişiklik: 1")).wait_for()
    pause(page)
    card.get_by_role("button", name=t("İptal önerin")).click()
    page.get_by_role("button", name=t("Evet, iptal önerin")).click()
    page.get_by_text(t("onay kuyruğunda")).first.wait_for(timeout=SLOW_MS)
    approve_waiting(page, invited)
    expect_gone(page, invited, 30)
    pause(page)


def status(page: Page) -> None:
    """Show the whole system page, with its folded parts open.

    The services and the developer panel are drawn after the first view, so
    a pause that measured the page before they were there did not scroll at
    all (2026-12-09): wait for them, open every fold, then scroll once.
    """
    go_to(page, t("Sistem"))
    expect(page.locator(".fold-head").first).to_be_visible()
    page.locator(".developer > summary").click()
    expect(page.locator(".quality-set").first).to_be_visible()
    closed = page.locator(".fold-head[aria-expanded=false]")
    while closed.count():
        closed.first.click()
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(PAUSE_SECONDS * 1000)
    LAST_PAGE.clear()
    pause(page)


def name_video(page: Page) -> Path:
    """Rename the video to record_ggaayyyyssddss.webm (the end time).

    Playwright names the file with a random id; day, month, year, hour,
    minute and second make the name readable and sortable by the day.
    """
    suffix = "_en" if LANG == "en" else ""
    target = OUT_DIR / f"record_{datetime.now():%d%m%Y%H%M%S}{suffix}.webm"
    return Path(page.video.path()).rename(target)


def main() -> int:
    """Run the tour and save the video; return 1 when a step failed."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1280, "height": 720},
            locale="en-US" if LANG == "en" else "tr-TR",
            # The browser in the container reads UTC whatever /etc/localtime
            # says, while the API judges the working day in the machine's
            # zone: a form start of 15:30 became 18:30 and was refused. The
            # zone name comes from the task; without it the browser keeps
            # its own.
            timezone_id=os.environ.get("TOUR_TZ") or None,
            record_video_dir=str(OUT_DIR),
            record_video_size={"width": 1280, "height": 720},
        )
        # The tour opens plain addresses and not the sign-in link of the
        # dev server, so the key is put where the interface keeps it, on
        # the application's pages only.
        context.add_init_script(
            f"if (location.origin === {json.dumps(BASE_URL)}) "
            "localStorage.setItem('citehire.token', "
            f"{json.dumps(os.environ['API_TOKEN'])})"
        )
        page = context.new_page()
        page.set_default_timeout(30_000)
        steps = [
            (t("İlan"), job),
            ("CV Havuzu", pool),
            (t("Kısa Liste"), shortlist),
            ("Aday Kartı", candidate),
            (t("Onay"), approvals),
            (t("Görüşmeler"), interviews),
            (t("Sistem"), status),
        ]
        if MAIL_URL:
            after = steps.index((t("Onay"), approvals)) + 1
            steps.insert(after, ("MailDev", mail))
        else:
            print("TOUR_MAIL is not set: no e-mail step", flush=True)
        if SITE_URL:
            steps.insert(1, ("Job site (simulation)", job_site))
        else:
            print("TOUR_SITE is not set: no job site step", flush=True)
        for number, (name, action) in enumerate(steps, start=1):
            step(page, f"{number}/{len(steps)}", name, action)
        print("> erase the tour's CVs", flush=True)
        try:
            erase_uploaded()
        except (OSError, ValueError) as error:
            FAILED.append("erase")
            print(f"  FAILED: {error}", flush=True)
        context.close()
        browser.close()
        saved = name_video(page)
    minutes = (time.monotonic() - started) / 60
    print(f"video: {saved}")
    print(f"done in {minutes:.1f} min, failed steps: {FAILED or 'none'}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
