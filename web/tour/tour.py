"""Walk through the six screens of the interface and record a video.

The bot drives a real browser like a person would: it loads the sample
pool, extracts and approves the requirements of a synthetic posting, opens
a candidate card and asks a question, proposes and approves one invitation
(it goes to MailDev only) and looks at the system screen. It pauses
PAUSE_SECONDS on every screen so the video can be followed.

What it does not do: judge whether a screen looks right. It reports only
steps that failed to run; a person watches the video for the rest.
"""

import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

BASE_URL = os.environ.get("TOUR_URL", "http://127.0.0.1:5173")
OUT_DIR = Path(os.environ.get("TOUR_OUT", "/out"))
# The pause the owner asked for between two screens.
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


def pause(page: Page) -> None:
    """Hold the current screen so it can be seen in the video."""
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


def approvals(page: Page) -> None:
    """Screen 5: key, new proposal, approval and sending."""
    page.wait_for_url("**/approvals?candidate=*")
    pause(page)
    key = page.locator("#token-input")
    key.fill(os.environ["API_TOKEN"])
    page.get_by_role("button", name="Kaydedin").click()
    page.get_by_label("Onaylayan", exact=True).fill("Deneme")
    start = datetime.now() + timedelta(days=2)
    page.get_by_label("Başlangıç", exact=True).fill(
        start.strftime("%Y-%m-%dT10:00")
    )
    page.get_by_role("button", name="Öneriyi kuyruğa ekleyin").click()
    page.get_by_role("button", name="Onaylayın ve gönderin").first.wait_for(
        timeout=60_000
    )
    pause(page)
    page.get_by_role("button", name="Onaylayın ve gönderin").first.click()
    page.wait_for_timeout(3000)
    pause(page)


def status(page: Page) -> None:
    """Screen 6: the system status."""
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
