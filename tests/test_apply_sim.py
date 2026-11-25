"""The application simulation: a job site outside the product."""

import ast
import json
import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from apply_sim import app as sim
from apply_sim import pages, render, texts
from apply_sim.store import Store

ROOT = Path(__file__).resolve().parent.parent
POSTING_TEXT = (
    "Backend Developer\n\nAbout the job:\nWe build <b>APIs</b>.\n\n"
    "Requirements:\n- Python\n- SQL\n"
)


class FakeApi:
    """A stand-in for the API of the application, answering the three
    endpoints the simulation uses and keeping what it was asked."""

    def __init__(self) -> None:
        self.postings = {
            "P-1": {
                "posting_id": "P-1",
                "title": "Backend Developer",
                "text": POSTING_TEXT,
                "approved": True,
                "requirements": [{"skill": "SECRET-SKILL"}],
            },
            "P-2": {
                "posting_id": "P-2",
                "title": "A draft",
                "text": "A draft",
                "approved": False,
                "requirements": [],
            },
        }
        self.pseudonym = "C-1000"
        self.cv_status = 200
        self.withdraw_status = 200
        self.down = False
        self.uploads: list[tuple[str, int]] = []
        self.queries: list[dict[str, str]] = []
        self.withdrawn: list[str] = []
        self.requests: list[tuple[str, str]] = []
        # The codes the API gave, to the person they belong to.
        self.codes: dict[str, str] = {}
        self.noted: set[tuple[str, str]] = set()
        self.credentials: list[str] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        """Answer one request of the simulation."""
        if self.down:
            raise httpx.ConnectError("down", request=request)
        path = request.url.path
        self.requests.append((request.method, path))
        if "authorization" in request.headers:
            self.credentials.append(request.headers["authorization"])
        if request.method == "GET" and path == "/postings":
            return httpx.Response(
                200,
                json=[
                    {
                        "posting_id": p["posting_id"],
                        "title": p["title"],
                        "requirements": 0,
                        "approved": p["approved"],
                    }
                    for p in self.postings.values()
                ],
            )
        if request.method == "GET" and path.startswith("/postings/"):
            found = self.postings.get(path.rsplit("/", 1)[1])
            if not found:
                return httpx.Response(404, json={"detail": "no"})
            return httpx.Response(200, json=found)
        if request.method == "POST" and path == "/cvs/file":
            kind = request.headers["content-type"]
            self.uploads.append((kind, len(request.content)))
            self.queries.append(dict(request.url.params))
            if self.cv_status != 200:
                return httpx.Response(
                    self.cv_status, json={"detail": "refused"}
                )
            key = (self.pseudonym, request.url.params["posting_id"])
            code = ""
            if key not in self.noted:
                self.noted.add(key)
                code = f"CODE{len(self.codes) + 1:08d}"
                self.codes[code] = self.pseudonym
            return httpx.Response(
                200,
                json={
                    "pseudonym": self.pseudonym,
                    "status": "added",
                    "pages": 1,
                    "withdraw_code": code,
                },
            )
        if request.method == "POST" and path == "/applications/withdraw":
            code = json.loads(request.content)["code"]
            if self.withdraw_status != 200:
                return httpx.Response(self.withdraw_status, json={})
            if code not in self.codes:
                return httpx.Response(404, json={"detail": "no"})
            person = self.codes[code]
            self.withdrawn.append(code)
            self.codes = {c: p for c, p in self.codes.items() if p != person}
            return httpx.Response(200, json={"withdrawn": True})
        return httpx.Response(404, json={"detail": "unknown"})


class Site:
    """The simulated site over a fake API and a store in memory."""

    def __init__(self) -> None:
        self.api = FakeApi()
        self.store = Store(":memory:")
        client = httpx.Client(
            base_url="http://api",
            transport=httpx.MockTransport(self.api.handle),
        )
        self.http = TestClient(
            sim.create_app(client, self.store),
            base_url="http://127.0.0.1",
        )

    def apply(self, job: str = "P-1", consent: str | None = "2-tr", **kwargs):
        """Send a PDF the way the page's script does."""
        headers = {"Content-Type": kwargs.pop("kind", "application/pdf")}
        if consent is not None:
            headers["X-Consent"] = consent
        return self.http.post(
            f"/jobs/{job}/apply",
            content=kwargs.pop("data", b"%PDF-1"),
            headers=headers,
        )

    def withdraw(self, code: str):
        """Withdraw with a code."""
        return self.http.post("/withdraw", json={"code": code})


@pytest.fixture
def site():
    """A site over a fake API."""
    built = Site()
    yield built
    built.http.close()


def test_the_list_shows_approved_postings_only(site) -> None:
    page = site.http.get("/").text
    assert "Backend Developer" in page and "A draft" not in page
    assert "/jobs/P-1" in page


def test_every_page_says_it_is_a_simulation(site) -> None:
    for path in ("/", "/jobs/P-1", "/jobs/NOPE"):
        text = site.http.get(path).text
        assert "simülasyondur" in text and "parçası değildir" in text


def test_a_posting_page_shows_the_text_like_a_job_site(site) -> None:
    page = site.http.get("/jobs/P-1").text
    assert "<h3>About the job</h3>" in page
    assert "<li>Python</li>" in page and "<li>SQL</li>" in page
    assert "&lt;b&gt;APIs&lt;/b&gt;" in page and "<b>APIs</b>" not in page


def test_no_page_shows_what_the_system_read_from_a_posting(site) -> None:
    for path in ("/", "/jobs/P-1"):
        assert "SECRET-SKILL" not in site.http.get(path).text


def test_a_draft_or_unknown_or_odd_id_is_not_found(site) -> None:
    for job in ("P-2", "P-99", "..%2Fapprovals", "a b"):
        assert site.http.get(f"/jobs/{job}").status_code == 404
    assert ("GET", "/postings/P-2") in site.api.requests


def test_an_api_that_is_down_gives_a_page_not_a_crash(site) -> None:
    site.api.down = True
    assert site.http.get("/").status_code == 503
    assert site.http.get("/jobs/P-1").status_code == 503
    assert site.apply().status_code == 503


def test_an_application_gets_a_code_and_no_pseudonym(site) -> None:
    reply = site.apply()
    assert reply.status_code == 200
    body = reply.json()
    assert set(body) == {"code", "message"} and len(body["code"]) >= 12
    assert "C-1000" not in reply.text
    assert site.api.uploads == [("application/pdf", 6)]
    assert site.store.count() == 1


def test_an_application_tells_the_api_where_it_came_from(site) -> None:
    site.apply()
    assert site.api.queries == [
        {"source": "application", "posting_id": "P-1", "consent": "2-tr"}
    ]


def test_a_posting_closed_meanwhile_is_told_as_gone(site) -> None:
    site.api.cv_status = 404
    reply = site.apply()
    assert reply.status_code == 404
    assert site.store.count() == 0


def test_the_same_person_applying_again_keeps_the_code(site) -> None:
    first = site.apply().json()["code"]
    again = site.apply().json()["code"]
    assert first == again and site.store.count() == 1


def test_an_application_without_consent_is_refused(site) -> None:
    assert site.apply(consent=None).status_code == 422
    assert site.apply(consent="0").status_code == 422
    assert site.api.uploads == []


def test_a_wrong_type_and_a_foreign_posting_are_refused(site) -> None:
    assert site.apply(kind="text/plain").status_code == 415
    assert site.apply(job="P-2").status_code == 404
    assert site.apply(job="P-99").status_code == 404
    assert site.api.uploads == []


def test_a_file_over_the_ceiling_is_not_sent_on(site, monkeypatch) -> None:
    monkeypatch.setattr(sim, "MAX_FILE_BYTES", 5)
    assert site.apply(data=b"123456789").status_code == 413
    assert site.api.uploads == []


@pytest.mark.parametrize("code", [413, 415, 422, 503, 409, 500])
def test_a_refusal_of_the_api_is_said_in_plain_words(site, code) -> None:
    site.api.cv_status = code
    reply = site.apply()
    assert reply.status_code in (code, 502)
    assert "refused" not in reply.text and "detail" not in reply.text
    assert site.store.count() == 0


def test_a_withdrawal_erases_through_the_api(site) -> None:
    code = site.apply().json()["code"]
    reply = site.withdraw(code)
    assert reply.status_code == 200 and "silindi" in reply.json()["message"]
    assert site.api.withdrawn == [code]
    assert site.store.count() == 0
    assert site.withdraw(code).status_code == 404


def test_a_withdrawal_ends_every_application_of_the_person(site) -> None:
    first = site.apply(job="P-1").json()["code"]
    site.api.postings["P-3"] = dict(site.api.postings["P-1"], posting_id="P-3")
    second = site.apply(job="P-3").json()["code"]
    assert first != second and site.store.count() == 2
    site.withdraw(first)
    assert site.store.count() == 0
    assert site.withdraw(second).status_code == 404


@pytest.mark.parametrize("bad", ["", "x" * 100, "nope", None, 5])
def test_a_bad_code_finds_nothing(site, bad) -> None:
    assert site.withdraw(bad).status_code == 404
    assert site.api.withdrawn == []


def test_a_failed_erasure_keeps_the_application_open(site) -> None:
    code = site.apply().json()["code"]
    site.api.withdraw_status = 500
    assert site.withdraw(code).status_code == 502
    assert site.store.count() == 1


def test_a_withdrawal_with_the_api_down_is_a_503(site) -> None:
    code = site.apply().json()["code"]
    site.api.down = True
    assert site.withdraw(code).status_code == 503
    assert site.store.count() == 1


def test_the_site_never_sends_a_token(site) -> None:
    code = site.apply().json()["code"]
    site.withdraw(code)
    assert site.api.credentials == []


def test_the_code_is_the_one_the_api_gave(site) -> None:
    code = site.apply().json()["code"]
    assert code in site.api.codes
    assert site.store.find(code) is not None


def test_an_application_the_api_knew_but_the_site_lost(site) -> None:
    """The API gives a code once; with no note here there is none to show."""
    site.apply()
    site.store.db.execute("DELETE FROM application")
    again = site.apply()
    assert again.status_code == 200
    assert again.json()["code"] == ""
    assert "ilk başvurunuzun kodu" in again.json()["message"]
    assert site.store.count() == 0


def test_a_withdrawal_with_a_broken_body_finds_nothing(site) -> None:
    reply = site.http.post("/withdraw", content=b"{not json")
    assert reply.status_code == 404


def test_pages_carry_the_security_headers(site) -> None:
    headers = site.http.get("/").headers
    assert "script-src 'self'" in headers["content-security-policy"]
    assert "'unsafe-inline'" not in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"


def test_a_foreign_host_name_is_refused(site) -> None:
    reply = site.http.get("/", headers={"Host": "evil.example"})
    assert reply.status_code == 400


def test_the_style_and_script_are_served_and_nothing_else(site) -> None:
    assert site.http.get("/static/style.css").status_code == 200
    assert site.http.get("/static/apply.js").status_code == 200
    assert site.http.get("/static/app.py").status_code == 404
    assert site.http.get("/static/..%2Fapp.py").status_code == 404


def test_no_inline_script_or_style_in_a_page(site) -> None:
    text = site.http.get("/jobs/P-1").text
    assert "<script>" not in text and "style=" not in text


def test_the_simulation_imports_nothing_of_the_product() -> None:
    """It must not reach into `src`, `web` or the settings of the product."""
    for path in (ROOT / "apply_sim").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                assert name.split(".")[0] not in ("src", "config", "eval")


def test_headings_lists_and_paragraphs_are_read() -> None:
    text = "Title\n\nIntro line one\nline two\n\nSkills:\n* A\n1. B\n"
    out = render.posting_html(text, "Title")
    assert "<p>Intro line one<br>line two</p>" in out
    assert "<h3>Skills</h3>" in out and "<li>A</li><li>B</li>" in out
    assert "Title" not in out


def test_a_script_in_a_posting_stays_text() -> None:
    out = render.posting_html("<script>alert(1)</script>\n- <img src=x>")
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert "<img" not in out


def test_the_excerpt_is_plain_and_cut_short() -> None:
    text = "Title\n\nHeading:\n- one\n- two\n" + "word " * 100
    out = render.excerpt(text, "Title", 40)
    assert len(out) <= 40 and out.endswith("…") and "<" not in out


def test_the_store_keeps_no_identity_column() -> None:
    columns = [
        row[1]
        for row in Store(":memory:").db.execute(
            "PRAGMA table_info(application)"
        )
    ]
    assert columns == [
        "code",
        "posting_id",
        "pseudonym",
        "received_at",
        "consent_version",
        "withdrawn_at",
    ]


def test_a_json_body_of_the_page_script_is_what_withdraw_reads(site) -> None:
    code = site.apply().json()["code"]
    reply = site.http.post(
        "/withdraw", content=json.dumps({"code": f"  {code} "}).encode()
    )
    assert reply.status_code == 200


def test_the_consent_value_holds_the_version_and_the_language() -> None:
    assert pages.consent_value("tr") == "2-tr"
    assert pages.consent_value("en") == "2-en"
    assert pages.consent_value("xx") == "2-tr"


def test_both_languages_have_the_same_keys_and_fields() -> None:
    assert set(texts.TR) == set(texts.EN)
    for key in texts.TR:
        assert re.findall(r"\{\w+\}", texts.TR[key]) == re.findall(
            r"\{\w+\}", texts.EN[key]
        )
        assert texts.TR[key].strip() and texts.EN[key].strip()


def test_a_language_in_the_address_is_remembered(site) -> None:
    first = site.http.get("/?lang=en")
    assert 'lang="en"' in first.text and "Find the job" in first.text
    assert "lang=en" in first.headers["set-cookie"]
    later = site.http.get("/jobs/P-1")
    assert "Apply for this job" in later.text


def test_an_unknown_language_falls_back_to_turkish(site) -> None:
    reply = site.http.get("/?lang=de")
    assert "Size uygun işi bulun" in reply.text
    assert "set-cookie" not in reply.headers


def test_the_english_pages_carry_the_banner_and_no_raw_key(site) -> None:
    keys = "|".join(re.escape(k) for k in texts.EN)
    raw = re.compile(rf">\s*(?:{keys})\s*<")
    for path in ("/?lang=en", "/jobs/P-1?lang=en", "/jobs/NOPE?lang=en"):
        text = site.http.get(path).text
        assert "this is a simulation" in text.lower()
        assert "not a part of the CiteHire" in text
        assert raw.search(text) is None and "{seconds}" not in text.replace(
            'js_reading": "Reading your CV… {seconds} s"', ""
        )


def test_the_switcher_marks_the_current_language(site) -> None:
    text = site.http.get("/?lang=en").text
    assert 'lang="en" aria-current="true"' in text
    assert 'href="?lang=tr"' in text


def test_the_script_gets_its_texts_in_a_json_block(site) -> None:
    text = site.http.get("/jobs/P-1?lang=en").text
    block = re.search(
        r'<script type="application/json" id="messages">(.*?)</script>', text
    )
    data = json.loads(block.group(1))
    assert data["js_no_file"] == "Choose a CV file first."
    assert all(key.startswith("js_") for key in data)


def test_an_english_application_is_answered_in_english(site) -> None:
    reply = site.apply(consent="2-en")
    assert reply.status_code == 200
    assert reply.json()["message"] == "Your application was received."
    row = site.store.db.execute(
        "SELECT consent_version FROM application"
    ).fetchone()
    assert row[0] == "2-en"
    refused = site.apply(consent="2-en", kind="text/plain")
    assert "not supported" in refused.json()["message"]


def test_a_consent_without_a_language_is_refused(site) -> None:
    assert site.apply(consent="2").status_code == 422
    assert site.apply(consent="2-de").status_code == 422
    # The first version of the text (one long consent) is no longer taken.
    assert site.apply(consent="1-tr").status_code == 422
    assert site.api.uploads == []


def test_the_withdrawal_answers_in_the_language_of_the_cookie(site) -> None:
    code = site.apply().json()["code"]
    site.http.cookies.set("lang", "en")
    reply = site.withdraw(code)
    assert reply.json()["message"].startswith("Your application was withdrawn")


def test_the_consent_is_one_sentence_and_the_notice_folds_out(site) -> None:
    page = site.http.get("/jobs/P-1?lang=en").text
    assert "I agree that my CV is read and evaluated locally." in page
    assert '<details class="notice-box"' in page and "<summary>Privacy" in page
    assert "not a legal text" in page
    # The notice is outside the label of the checkbox: opening it does not
    # tick the box.
    label = page[
        page.index('<label class="check">') : page.index(
            "</label>", page.index('<label class="check">')
        )
    ]
    assert "details" not in label


def test_both_notices_say_what_the_data_is_and_how_to_leave() -> None:
    for lang in texts.LANGS:
        for key in ("notice_data", "notice_withdraw", "notice_sample"):
            assert len(texts.t(lang, key)) > 30


# The typeface, the theme and the motion of the site.


def test_the_four_font_files_are_served_with_a_cache(site) -> None:
    for name in sim.FONT_FILES:
        reply = site.http.get(f"/static/fonts/{name}")
        assert reply.status_code == 200
        assert reply.headers["content-type"] == "font/woff2"
        assert "max-age" in reply.headers["cache-control"]
        assert reply.content[:4] == b"wOF2"


def test_no_other_file_is_given_out_as_a_font(site) -> None:
    for name in ("LICENSES.txt", "../app.py", "..%2Fapp.py", "nope.woff2"):
        assert site.http.get(f"/static/fonts/{name}").status_code in (404, 400)


def test_the_policy_lets_fonts_come_from_the_site_only(site) -> None:
    policy = site.http.get("/").headers["content-security-policy"]
    assert "font-src 'self'" in policy
    assert "http" not in policy


def test_the_style_names_the_fonts_of_the_interface(site) -> None:
    css = site.http.get("/static/style.css").text
    assert "'Plus Jakarta Sans Variable'" in css
    assert "'JetBrains Mono Variable'" in css
    for name in sim.FONT_FILES:
        assert f"/static/fonts/{name}" in css
    # Nothing is loaded from another site.
    assert "http://" not in css and "https://" not in css


def test_every_page_has_the_theme_button_and_its_script(site) -> None:
    for path in ("/", "/jobs/P-1", "/jobs/NOPE"):
        text = site.http.get(path).text
        assert 'id="theme-toggle"' in text
        assert 'src="/static/theme.js"' in text
        assert text.index("theme.js") < text.index("</head>")


def test_the_theme_button_is_named_in_each_language(site) -> None:
    tr = site.http.get("/?lang=tr").text
    en = site.http.get("/?lang=en").text
    assert 'data-to-dark="Karanlık temaya geçin"' in tr
    assert 'data-to-light="Açık temaya geçin"' in tr
    assert 'data-to-dark="Switch to the dark theme"' in en


def test_the_theme_script_keeps_the_choice_and_the_system(
    site,
) -> None:
    script = site.http.get("/static/theme.js").text
    assert "apply-sim.theme" in script
    assert "prefers-color-scheme: dark" in script
    assert "localStorage" in script
    # The storage can be closed: its reads and writes sit in a try.
    assert script.count("try {") >= 2 and "catch" in script


def test_the_style_has_both_themes_and_the_motion_switch(site) -> None:
    css = site.http.get("/static/style.css").text
    assert ":root[data-theme='dark']" in css
    assert ":root:not([data-theme='light'])" in css
    block = css[css.index("@media (prefers-reduced-motion: reduce)") :]
    assert "animation: none !important" in block
    assert "transition: none !important" in block


def test_every_motion_of_the_style_is_short(site) -> None:
    css = site.http.get("/static/style.css").text
    seconds = [
        float(m.group(1)) for m in re.finditer(r"(\d+(?:\.\d+)?)ms", css)
    ]
    assert seconds and max(seconds) <= 500


def test_the_license_of_the_fonts_is_in_the_folder() -> None:
    text = (
        ROOT / "apply_sim" / "static" / "fonts" / "LICENSES.txt"
    ).read_text()
    assert "SIL Open Font License" in text
    assert "Plus Jakarta Sans" in text and "JetBrains Mono" in text
