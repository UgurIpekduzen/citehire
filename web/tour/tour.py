"""Walk through the seven screens of the interface and record a video.

The bot drives a real browser like a person would: it loads the sample
pool, extracts and approves the requirements of a synthetic posting, opens
a candidate card and asks a question, proposes and approves one invitation
(it goes to MailDev only), moves that interview and cancels it, each change
approved as well, and looks at the system screen. It pauses
PAUSE_SECONDS on every screen so the video can be followed, and scrolls a
screen once, when the page changes (see `pause`).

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

from playwright.sync_api import Locator, Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

BASE_URL = os.environ.get("TOUR_URL", "http://127.0.0.1:5173")
API_URL = os.environ.get("TOUR_API", "http://127.0.0.1:8000")
OUT_DIR = Path(os.environ.get("TOUR_OUT", "/out"))
# The pause asked for between two screens.
PAUSE_SECONDS = 5
# Real model calls: requirement extraction takes seconds, the first
# ranking about half a minute.
SLOW_MS = 300_000

POSTING = (
    "Senior Data Engineer\n"
    "We build data pipelines for an e-commerce company.\n"
    "Required: Python, SQL, Apache Spark, at least 3 years of experience.\n"
    "Preferred: AWS, Docker, Kubernetes, fluent English.\n"
)

FAILED: list[str] = []
# The candidate the tour invited, so the interviews step moves that one.
INVITED: list[str] = []
# The start of that invitation, to find its block in the calendar.
SLOT: list[datetime] = []


# The page is taller than the 720 pixel window, so a still picture hides its
# lower part. The first pause on a page scrolls down, holds the bottom, and
# scrolls back up; the next pauses on the same page only hold it.
# A short page takes two seconds each way and one second of rest, which add
# up to the five seconds; a long page (the approval list grows with every
# tour) is scrolled at a speed the eye can follow, up to eight seconds each
# way, so it takes longer than the five.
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


def step(page: Page, name: str, action) -> None:
    """Run one step; note a failure and go on so the video continues."""
    print(f"> {name}", flush=True)
    try:
        action(page)
    except Exception as error:  # noqa: BLE001 - the tour must go on
        FAILED.append(name)
        print(f"  FAILED: {str(error).splitlines()[0]}", flush=True)
        page.screenshot(path=str(OUT_DIR / f"failed-{len(FAILED)}.png"))


def go_to(page: Page, label: str) -> None:
    """Click one entry of the main menu."""
    nav = page.get_by_role("navigation", name="Ana menü")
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


def watch_animations(page: Page) -> None:
    """Start recording the names of the animations that begin on the page.

    A closing animation ends and its element leaves the page within a
    fifth of a second, so the computed style cannot be read afterwards;
    the start event can.
    """
    page.evaluate(
        "window.__started = [];"
        "document.addEventListener('animationstart',"
        " event => window.__started.push(event.animationName), true)"
    )


def expect_started(page: Page, name: str) -> None:
    """Fail the step when the named animation did not begin since the watch."""
    try:
        page.wait_for_function(
            "name => window.__started.includes(name)", arg=name, timeout=2000
        )
    except PlaywrightTimeoutError:
        found = page.evaluate("window.__started")
        raise AssertionError(
            f"animation {name!r} did not start: {found}"
        ) from None


def pool(page: Page) -> None:
    """Screen 1: load the sample pool."""
    page.goto(f"{BASE_URL}/?lang=tr")
    pause(page)
    page.get_by_role("button", name="Örnek havuzu yükleyin").click()
    page.wait_for_timeout(2000)
    pause(page)
    # The output window: what the agent reads of one CV, zoomed in and back.
    # The last sample CV is the long one: its text scrolls and the zoom shows.
    page.get_by_role("button", name="adayının çıktısını incele").last.click()
    page.get_by_role("dialog").wait_for()
    pause(page)
    page.get_by_role("button", name="Yakınlaştırın").click()
    page.get_by_role("button", name="Yakınlaştırın").click()
    pause(page)
    page.get_by_role("button", name="Özgün boyuta dönün").click()
    page.get_by_role("button", name="Kapatın").click()
    page.get_by_role("dialog").wait_for(state="detached")


def job(page: Page) -> None:
    """Screen 2: extract, look at and approve the requirements."""
    go_to(page, "İlan")
    page.get_by_label("İş tanımı", exact=True).fill(POSTING)
    pause(page)
    page.get_by_role("button", name="Gereksinimleri çıkarın").click()
    approve = page.get_by_role(
        "button", name="Onaylayın ve kısa listeyi oluşturun"
    )
    page.get_by_text("Çıkarılan gereksinimler").wait_for(timeout=SLOW_MS)
    pause(page)
    approve.click()


def shortlist(page: Page) -> None:
    """Screen 3: wait for the ranking, then look at the list."""
    # The wait: a counter of judged CVs, and a bar that starts to fill
    # once the first CV is done (a new posting is judged from the start).
    count = page.locator(".waiting-count")
    count.wait_for(timeout=60_000)
    print(f"  counter: {count.inner_text()}", flush=True)
    page.locator('[role="progressbar"]').wait_for(timeout=SLOW_MS)
    # The best candidates so far, as pseudonyms (never an identity).
    page.locator(".waiting-best-row").first.wait_for(timeout=SLOW_MS)
    rows = page.locator(".waiting-best-row").all_inner_texts()
    print(f"  best so far: {len(rows)} rows", flush=True)
    print(f"  counter: {count.inner_text()}", flush=True)
    first = page.locator('a[href^="/candidate/"]').first
    first.wait_for(timeout=SLOW_MS)
    pause(page)


def candidate(page: Page) -> None:
    """Screen 4: open the first card and ask one question."""
    page.locator('a[href^="/candidate/"]').first.click()
    page.get_by_label("Soru", exact=True).wait_for(timeout=SLOW_MS)
    pause(page)
    page.get_by_label("Soru", exact=True).fill("Adayın AWS deneyimi var mı?")
    page.get_by_role("button", name="Sorun", exact=True).click()
    page.locator(".bubble.agent").wait_for(timeout=SLOW_MS)
    expect_animation(page, ".bubble.you", "bubble-you")
    expect_animation(page, ".bubble.agent", "bubble-agent")
    pause(page)
    # The question panel in its large view, then back.
    page.get_by_role("button", name="Büyütün").click()
    expect_animation(page, ".backdrop", "ask-fade")
    expect_animation(page, ".ask-panel.expanded", "ask-open")
    pause(page)
    watch_animations(page)
    page.get_by_role("button", name="Küçültün").click()
    expect_started(page, "ask-close")
    expect_started(page, "ask-fade-out")
    page.locator(".ask-panel.expanded").wait_for(
        state="detached", timeout=2000
    )
    page.wait_for_timeout(1000)
    # The card's own button opens the proposal form with this candidate
    # chosen, as a person would: the best candidate of the list.
    page.get_by_role("link", name="Görüşme önerin").click()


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


def approvals(page: Page) -> None:
    """Screen 5: key, new proposal, approval and sending."""
    page.wait_for_url("**/approvals?candidate=*")
    pause(page)
    # The dev server fills the key by itself; the gate shows only when it
    # does not (a server started another way), so it is filled when it is
    # there after a moment.
    page.wait_for_timeout(1500)
    key = page.locator("#token-input")
    if key.is_visible():
        key.fill(os.environ["API_TOKEN"])
        page.get_by_role("button", name="Kaydedin").click()
    page.get_by_label("Onaylayan", exact=True).fill("Deneme")
    # A quarter-hour slot of the afternoon, chosen at random: earlier tours
    # left meetings on the same day and a free slot keeps this one in view.
    start = datetime.combine(next_open_day(), clock(14, 0)) + timedelta(
        minutes=15 * random.randrange(9)
    )
    SLOT.append(start)
    page.get_by_label("Başlangıç", exact=True).fill(
        start.strftime("%Y-%m-%dT%H:%M")
    )
    page.get_by_role("button", name="Öneriyi kuyruğa ekleyin").click()
    page.get_by_role("button", name="Onaylayın ve gönderin").first.wait_for(
        timeout=60_000
    )
    INVITED.append(page.locator("article").first.get_attribute("aria-label"))
    pause(page)
    page.get_by_role("button", name="Onaylayın ve gönderin").first.click()
    page.wait_for_timeout(3000)
    pause(page)


def approve_first(page: Page) -> None:
    """Approve and send the newest request of the approval queue."""
    go_to(page, "Onay")
    button = page.get_by_role("button", name="Onaylayın ve gönderin").first
    button.wait_for(timeout=60_000)
    button.click()
    page.wait_for_timeout(3000)


def open_card(page: Page, invited: str, minutes: int) -> Locator:
    """Pick the invited candidate's interview in the calendar; give its card.

    The calendar opens on the week of the next interview, which may not be
    this one: go to today's week and on to the week of the meeting, then
    click the block with the time of the meeting (the length changes when it
    is moved, so the end time is given).
    """
    go_to(page, "Görüşmeler")
    start = SLOT[0]
    monday = lambda d: d.date() - timedelta(days=d.weekday())  # noqa: E731
    weeks = (monday(start) - monday(datetime.now())).days // 7
    page.get_by_role("button", name="Bugün").click()
    for _ in range(weeks):
        page.get_by_role("button", name="Sonraki hafta").click()
    end = start + timedelta(minutes=minutes)
    block = page.get_by_role(
        "button",
        name=re.compile(rf"^{invited}, {start:%H:%M}.{end:%H:%M}, "),
    ).first
    block.scroll_into_view_if_needed()
    pause(page)
    block.click()
    return page.locator(f'article[aria-label="{invited}"]')


def interviews(page: Page) -> None:
    """Screen 6: move the sent invitation, then cancel it, each approved."""
    invited = INVITED[0]
    go_to(page, "Görüşmeler")
    pause(page)

    card = open_card(page, invited, 45)
    card.get_by_role("button", name="Yeniden planlayın").click()
    # The card no longer matches once its form is open (the button is
    # hidden), so the form is found on the page: only one is ever open.
    form = page.locator('form[aria-labelledby^="time-"]')
    form.get_by_label("Süre (dakika)").fill("30")
    pause(page)
    form.get_by_role("button", name="Değişikliği kuyruğa ekleyin").click()
    page.get_by_text("onay kuyruğunda").first.wait_for(timeout=SLOW_MS)
    pause(page)
    approve_first(page)
    # The queue names the change; then the interview shows it was sent.
    page.get_by_text("Yeniden planlama", exact=True).first.wait_for()
    pause(page)
    card = open_card(page, invited, 30)
    card.get_by_text("Gönderilen değişiklik: 1").wait_for()
    pause(page)
    card.get_by_role("button", name="İptal önerin").click()
    page.get_by_role("button", name="Evet, iptal önerin").click()
    page.get_by_text("onay kuyruğunda").first.wait_for(timeout=SLOW_MS)
    approve_first(page)
    card = open_card(page, invited, 30)
    card.get_by_text("İptal edildi", exact=True).first.wait_for()
    pause(page)


def status(page: Page) -> None:
    """Screen 7: the system status."""
    go_to(page, "Sistem")
    pause(page)


def name_video(page: Page) -> Path:
    """Rename the video to record_ggaayyyyssddss.webm (the end time).

    Playwright names the file with a random id; day, month, year, hour,
    minute and second make the name readable and sortable by the day.
    """
    target = OUT_DIR / f"record_{datetime.now():%d%m%Y%H%M%S}.webm"
    return Path(page.video.path()).rename(target)


def main() -> int:
    """Run the tour and save the video; return 1 when a step failed."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1280, "height": 720},
            locale="tr-TR",
            # The browser in the container reads UTC whatever /etc/localtime
            # says, while the API judges the working day in the machine's
            # zone: a form start of 15:30 became 18:30 and was refused. The
            # zone name comes from the task; without it the browser keeps
            # its own.
            timezone_id=os.environ.get("TOUR_TZ") or None,
            record_video_dir=str(OUT_DIR),
            record_video_size={"width": 1280, "height": 720},
        )
        page = context.new_page()
        page.set_default_timeout(30_000)
        for name, action in (
            ("CV havuzu", pool),
            ("İlan", job),
            ("Kısa liste", shortlist),
            ("Aday kartı", candidate),
            ("Onay", approvals),
            ("Görüşmeler", interviews),
            ("Sistem", status),
        ):
            step(page, name, action)
        context.close()
        browser.close()
        saved = name_video(page)
    minutes = (time.monotonic() - started) / 60
    print(f"video: {saved}")
    print(f"done in {minutes:.1f} min, failed steps: {FAILED or 'none'}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
