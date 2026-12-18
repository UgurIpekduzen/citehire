"""Project settings: the one place where settings are defined.

Only what exists today is here. Settings are read from the environment on
each call, not once at import, so a test can change one and a wrong value
is reported where it is used. Nothing here opens a network connection.

The application itself reads no cloud API key. The keys for the paid
evaluation and red-team runs have their own variable names (below), and
a test checks that nothing under src/ mentions them.
"""

import json
import os
from datetime import time, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# --- Data mode ----------------------------------------------------------

DATA_MODES = ("demo", "real")

# An unset or blank DATA_MODE means "real", the strict mode: a forgotten
# setting must never open a path to the cloud. A value that is neither
# mode stops the program instead of falling back to either one.
DEFAULT_DATA_MODE = "real"

# --- Where the services are ----------------------------------------------

# 1 when the API runs in its own container (docker-compose.yaml, profile
# `app`): the services are then reached by the names Compose gives them on
# the network of the project, not on the machine's loopback. Everywhere else
# (`task api`, the tests, the evaluation) it is unset and the addresses
# below are the loopback ones, which Docker publishes.
IN_CONTAINER_VARIABLE = "CITEHIRE_IN_CONTAINER"


def in_container() -> bool:
    """Whether the API runs in the container of the `app` profile."""
    return os.environ.get(IN_CONTAINER_VARIABLE, "").strip() == "1"


# MailDev joins the project's network with `network_mode` (so that a
# setting in `.env` can put it on the host network instead), which gives it
# no alias of its service name, only its container name; a test keeps this
# equal to what Compose names it.
CONTAINER_NAMES = {"maildev": "citehire-maildev-1"}


# Set to `host` in `.env` under WSL with mirrored networking: a port Docker
# publishes does not reach a Windows browser there, a process on the host
# network does (measured on 2026-12-10). See .env.example.
NETWORK_VARIABLE = "CITEHIRE_NETWORK"


def on_host_network() -> bool:
    """Whether the services run on the host network (`CITEHIRE_NETWORK`)."""
    return os.environ.get(NETWORK_VARIABLE, "").strip() == "host"


def service_host(name: str) -> str:
    """Return the address of a service of docker-compose.yaml.

    The loopback address when the API runs on the machine or on the host
    network, the service's name (MailDev's container name) when it runs in
    a container on the network of the same project.
    """
    if not in_container() or on_host_network():
        return "127.0.0.1"
    return CONTAINER_NAMES.get(name, name)


# --- Local model --------------------------------------------------------

# The address, not the name "localhost": Windows tries the IPv6 address of the
# name first, where nothing listens (Docker publishes the IPv4 loopback), and
# the refusal takes seconds there, which made /health take six (measured on
# 2026-12-09).
OLLAMA_URL = f"http://{service_host('ollama')}:11434"

# The Ollama version and the context window are set in docker-compose.yaml;
# these copies are what the start-up check compares the running server
# with, and a test keeps both places equal.
OLLAMA_VERSION = "0.24.0"
LLM_MODEL = "qwen3:8b"
# Ollama cuts input that does not fit the window without any warning and
# the structured output then breaks, so the window is fixed and verified.
LLM_CONTEXT_LENGTH = 8192
# The build of the model the project was tested with: the digest Ollama
# reports for it. A model pulled again under the same tag can differ.
LLM_MODEL_DIGEST = (
    "500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41"
)

# The model that finds the parts of a CV too long for the window
# (`src/knowledge/retrieval.py`, `src/knowledge/e5.py`): multilingual-e5-small
# run by ONNX in the API's own process, on the processor. It replaced bge-m3
# through the model server on 2026-12-18 (`eval/results/embed_swap.md`): the
# server holds one model, so every long CV made it swap the language model
# out and back, 16.4 s a CV against 5.6 s now, with 351 of 360 cells right
# against 345. The files are fetched once from the model's repository at a
# pinned revision and checked by sha256 before they are used. English text
# is what the system reads, which is what the measures cover.
EMBED_REPOSITORY = "intfloat/multilingual-e5-small"
EMBED_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
EMBED_FILES = {
    "onnx/model.onnx": (
        "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665",
        470268510,
    ),
    "tokenizer.json": (
        "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
        17082730,
    ),
}
# The model is trained with these prefixes; without them its vectors are
# worse (`eval/ablation_embedding.py`).
EMBED_PASSAGE_PREFIX = "passage: "
EMBED_QUERY_PREFIX = "query: "
# A text is cut at this many tokens, the length the model was trained for.
EMBED_MAX_TOKENS = 512
# How many characters of a long CV one judgement may read: the best lines
# for the requirement are taken until this many are held. About twice what
# the best strategy needed to hold nearly all the evidence (550), so a
# line next to a found one still comes along. A CV that fits the window is
# read whole, as before.
RETRIEVAL_BUDGET_CHARS = 1200

# --- CV reading (OCR) ---------------------------------------------------

# Run through Ollama like the language model, so there is one server to
# start. OLLAMA_MAX_LOADED_MODELS is 1 in docker-compose.yaml: the OCR
# model and qwen3:8b do not fit into the 7.7 GiB of the WSL machine and
# the 12 GB of the GPU together, so Ollama swaps them.
OCR_MODEL = "deepseek-ocr"
# A CV file bigger than this is refused before it is opened: a CV is a few
# hundred kilobytes, and a huge file is a mistake or an attack.
OCR_MAX_FILE_BYTES = 10 * 1024 * 1024
# The model leaves the top of some pages unread and says nothing: 8 of 254
# drawn pages on 2026-11-28, all at the top. The top of every page is
# read once more by itself, this share of its height, and the page is marked
# when this many of its lines or more are not in the page's text. With these
# values every skipped page was marked and none of the 246 others.
OCR_TOP_SHARE = 0.4
OCR_TOP_LINES = 2
# How long one page may take before it is given up. A page is read in a few
# seconds on the GPU; on 2026-11-28 four of 161 dense pages gave no answer in
# 300 s, and cut in two halves all four were read in 7 to 8 s, so waiting
# longer does not help. Such a page is then cut in two, each half under the
# same limit. A machine without a GPU is far slower and
# may need a higher value.
OCR_PAGE_SECONDS = 90
# A CV longer than this is refused: each page costs one model call
# (seconds on the GPU), and a long document is not a CV.
OCR_MAX_PAGES = 5
# A page read column by column costs a model call for each piece, and a page
# drawn with sixteen narrow columns came apart in sixteen (2026-11-29). Four
# pieces are a header and three columns; a page that would give more is read
# whole.
OCR_MAX_PIECES = 4
# A page with a narrow side column is read once more in two halves; that
# reading is taken when it holds this many words or more beyond the first,
# counted by how often each stands. On such pages the model went past whole
# jobs with no error (2026-11-29, `eval/results/ocr_jobs.md`): the halves
# held every lost word, 5 or more were gained on all 8 pages that lost a
# line of a job, and 2 at most on 40 that lost none (17 of those lacked the
# first line of the side column's e-mail address). Costs two reads on such a
# page.
OCR_HALVES_GAIN = 5

# --- Pool size ------------------------------------------------------------

# The most CVs the pool holds. Ranking judges every CV once at about 2.4 s
# each (measured on 2026-11-20 with qwen3:8b on the 12 GB GPU: 20 CVs in
# 49 s), so 500 CVs are about 20 minutes for the first ranking of a posting;
# the judgements are kept, so later requests are quick. The code had no
# ceiling, and a request to rank thousands of CVs would block the one person
# using the machine for hours. A CV can be erased (DELETE /cvs/{pseudonym}),
# which frees a place; the pool does not slide by itself.
MAX_POOL_CVS = 500

# The largest workspace file the MCP server reads. The file holds the postings
# and the CVs of one run: at most MAX_POOL_CVS CVs that each fit the model's
# window (about 30 thousand characters), so some 15 MB; 64 MB leaves room for
# the postings and is still small enough to read at once. A larger file is
# not a workspace (red team of 2026-11-22: a 100 MB file was read whole).
MAX_WORKSPACE_BYTES = 64 * 1024 * 1024

# How long an approval stays good (days after the decision). An approved
# invitation that was not sent could be sent months later, at whatever time
# was written in it; the red team of 2026-11-20 only stopped a time that had
# passed. Two weeks is long enough for a person to approve on a Monday and
# send at the end of the next week, and short enough that an approval that
# was forgotten does not wait for years. After it the request must be made
# and approved again. A decision is never good past the meeting's own start.
APPROVAL_VALID_DAYS = 14

# The record of refused approval steps keeps this many rows, newest last;
# older rows are dropped, so a flood of refused calls cannot fill the store.
REFUSAL_KEEP = 5000
# The audit warns when this many refusals fall in one hour: a person who
# mistypes refuses a few; a script that tries again and again refuses
# hundreds.
REFUSAL_BURST = 20
REFUSAL_WINDOW_SECONDS = 3600

# The withdrawal route (`POST /applications/withdraw`) takes no token; the
# code a candidate holds is the credential. This many failed attempts in
# this window (for the route as a whole: every request comes from the
# loopback) make it refuse every attempt, a right code too, until the window
# moves on. A candidate mistypes a code a few times; a program that guesses
# fills ten in a moment. The price is that a program that fills the window
# keeps a real candidate waiting up to the window's length.
WITHDRAW_FAILURES = 10
WITHDRAW_WINDOW_SECONDS = 600

# --- Legal profile --------------------------------------------------------

# Which legal profile (a YAML file in src/guardrails/profiles/) decides the
# protected categories and the field allow-lists. kvkk is the default: the
# first user is in Turkey. A name with no file stops the API at start.
LEGAL_PROFILE_VARIABLE = "LEGAL_PROFILE"
DEFAULT_LEGAL_PROFILE = "kvkk"


def legal_profile() -> str:
    """Return the name of the active legal profile."""
    value = os.environ.get(LEGAL_PROFILE_VARIABLE, "").strip().lower()
    return value or DEFAULT_LEGAL_PROFILE


# --- Traces ----------------------------------------------------------------

# Traces go to Phoenix only when this is 1: a program that was not asked to
# trace sends nothing. Off by default so a test or a plain run never needs
# Phoenix.
TRACING_VARIABLE = "CITEHIRE_TRACING"
# Phoenix's OpenTelemetry port (gRPC), published on 127.0.0.1 only by
# docker-compose.yaml.
TRACE_ENDPOINT = f"{service_host('phoenix')}:4317"
# The Phoenix project the agent's spans are filed under.
TRACE_PROJECT = "citehire"


def tracing_enabled() -> bool:
    """Tell whether the program was asked to write traces to Phoenix."""
    value = os.environ.get(TRACING_VARIABLE, "").strip().lower()
    return value in TRUE_VALUES


# --- Health check ----------------------------------------------------------

# The address of Phoenix's own health check (the one docker-compose.yaml
# uses) and of MailDev's web page, and how long /health waits for each.
PHOENIX_HEALTH_URL = f"http://{service_host('phoenix')}:6006/healthz"
MAILDEV_HEALTH_URL = f"http://{service_host('maildev')}:1080/healthz"
# A service that does not answer in this time is reported as down: /health
# must itself answer quickly, and a probe runs in parallel with the others,
# so the whole check takes about this long at worst.
HEALTH_TIMEOUT_SECONDS = 2.0


# --- API ------------------------------------------------------------------


# `POST /cvs` (a CV sent as text) is not part of the application: a CV
# enters through `POST /cvs/file` and the OCR model only, so its text has
# one source. The text route exists for the tests, the demo and the
# evaluation, which need many CVs without drawing each as an image; it is
# off unless this variable is 1 (the tests and `task demo-api` set it).
TEXT_CVS_VARIABLE = "CITEHIRE_TEXT_CVS"


def text_cvs_enabled() -> bool:
    """Whether `POST /cvs` (a CV as text) is part of the API."""
    return os.environ.get(TEXT_CVS_VARIABLE, "").strip() == "1"


# Where the databases live. The demo sets CITEHIRE_DATA_DIR to its own folder
# so that its made-up candidates never mix with the pool a person works in.
DATA_DIR = Path(
    os.environ.get("CITEHIRE_DATA_DIR") or Path(__file__).parent / "data"
)

# Where the retrieval model's files are kept (`EMBED_FILES`, fetched once).
EMBED_DIR = DATA_DIR / "models" / "multilingual-e5-small"

# What the API remembers (postings, pseudonymous CV content, judgements):
# an encrypted file of its own beside the identity store, opened with the
# same passphrase. data/ is git-ignored.
WORK_DB_PATH = DATA_DIR / "work.db"
# Who may call the API from a browser, and under which host name. The API
# listens on 127.0.0.1 only; a page on another site must not be able to
# read its answers (CORS) and a rebinding of a foreign name to 127.0.0.1 must
# not reach it (host check). 5173 is the port of the React dev server.
API_ALLOWED_HOSTS = ("127.0.0.1", "localhost")
API_ALLOWED_ORIGINS = ("http://127.0.0.1:5173", "http://localhost:5173")
# The approval endpoints (a request, a decision, a send) need this secret as
# a bearer token. It is the one thing that separates a person at the
# interface from any page or program that can reach 127.0.0.1.
API_TOKEN_VARIABLE = "API_TOKEN"
API_TOKEN_MIN_LENGTH = 32
# Where the real API keeps a token of its own when the environment sets
# none (`src/api/own_token.py`): a person never makes one in a terminal.
# It lies beside the databases, so the demo's folder has its own.
API_TOKEN_FILE = DATA_DIR / "api-token"

# The two roles of the interface (decided 2026-12-09, in place of a list of
# people): the recruiter adds CVs, asks for an invitation or a change and
# erases a candidate, the hiring manager approves or turns down. There is no
# password: a person picks the role and may change it, so the records say in
# which role a step was taken, not who took it. A request of the agent
# carries a label of its own.
ROLE_RECRUITER = "recruiter"
ROLE_MANAGER = "manager"
ROLES = (ROLE_RECRUITER, ROLE_MANAGER)
AGENT_LABEL = "agent"

# Opening the interface after `task start` (`src/open_app.py`). A first
# start installs the interface's packages and may pull its image, so the
# wait is long; the page that carries the sign-in code is removed a little
# after the browser was asked, time enough for a browser that was closed.
OPEN_APP_URL = "http://127.0.0.1:5173"
OPEN_APP_API_URL = "http://127.0.0.1:8000/health"
OPEN_APP_FILE = DATA_DIR / "open-app.html"
OPEN_APP_WAIT_SECONDS = 900
OPEN_APP_KEEP_SECONDS = 30


def api_token() -> str | None:
    """Return the token of the approval endpoints, or None if not set.

    Raises:
        ConfigError: If it is set but shorter than the minimum. The message
            names the variable and never prints its value.
    """
    token = os.environ.get(API_TOKEN_VARIABLE, "").strip()
    if not token:
        return None
    if len(token) < API_TOKEN_MIN_LENGTH:
        raise ConfigError(
            f"{API_TOKEN_VARIABLE} must have at least "
            f"{API_TOKEN_MIN_LENGTH} characters"
        )
    return token


# A pull of a model started on the System page (`src/api/model_pull.py`)
# fails when the model server sends nothing for this long. Ollama writes a
# progress line every few hundred milliseconds while it downloads; two
# minutes leaves room for a slow registry without hanging for ever.
MODEL_PULL_IDLE_SECONDS = 120


# A change of precision or recall between two runs of an extraction measure
# under this is shown as the spread of the model, not as a finding
# (`src/api/measure_runs.py`, the quality section of the System page). The
# same code in two processes differs by up to about three names in a
# posting, which on a set of a few hundred expected items is one or two
# points; `eval/measure_history.py` holds the same number for its reports.
MEASURE_NOISE = 0.02
# The file the extraction measures append their lines to and the page reads.
MEASURE_HISTORY_PATH = DATA_DIR / "measure-history.jsonl"
# The file a request that uses the model holds a shared lock on, and a
# measure tries to lock before each of its own requests
# (`src/model_busy.py`). Not under DATA_DIR: the model server is one for
# every API on the machine, the demo's too. Measured on 2026-12-07 (`task
# eval-measure-load`): a ranking of four CVs took 14.9 s alone and 177.1 s
# with a measure running, since the server answers one request at a time.
MODEL_BUSY_PATH = Path(__file__).parent / "data" / "model-busy.lock"
# How many runs of each set the page is given, newest last.
MEASURE_RUNS_SHOWN = 12
# The summary of how uploaded postings were read adds up only the latest
# ones, so a change for the worse is not hidden by everything before it.
SIGNAL_WINDOW = 30
# A requirement name of more words than this is counted as long: a longer
# part of a list is a clause, as the list reader takes it too.
SIGNAL_LONG_WORDS = 4


# --- Invitation e-mail --------------------------------------------------

# Development sends to MailDev (docker-compose.yaml), which catches every
# message and delivers none, so a test run can never mail a real person.
# A real server is a deliberate change of these two variables.
DEFAULT_SMTP_HOST = service_host("maildev")
DEFAULT_SMTP_PORT = 1025
SMTP_HOST_VARIABLE = "SMTP_HOST"
SMTP_PORT_VARIABLE = "SMTP_PORT"
# The From address of an invitation; .local is not a real domain.
INVITATION_SENDER = "recruiting@citehire.local"
# A room is named by its kind and twelve random letters
# (first-interview-kqzvxmrtbnla). Letters only, because the page makes the
# title of the tab from the room name by splitting it at every digit and
# capital letter: a name of hex digits reads as noise there, one of letters
# as a word. Twelve letters are about 56 bits: enough that two interviews do
# not share a room by chance. Nobody gets in with the name alone, the token
# decides, so the name needs to be unique, not secret.
MEETING_ROOM_LETTERS = 12
# The Jitsi Meet server of our own: the version of the four images
# in docker-compose.yaml (profile `jitsi`); a test keeps both places equal.
# Pinned because the settings that make a token decide the moderator
# (docker-compose.yaml) were measured on this release on 2026-11-14.
JITSI_VERSION = "stable-11248-3"
# Who a meeting token says it is from and for. The server accepts only these
# (JWT_ACCEPTED_ISSUERS and JWT_ACCEPTED_AUDIENCES), so a token made for
# another application is refused; a test keeps the server settings equal.
MEETING_JWT_ISSUER = "citehire"
MEETING_JWT_AUDIENCE = "jitsi"
# The secrets of that server, in the file `.env.jitsi` (git-ignored; made by
# `task jitsi-keys`): the key a token is signed with and the two passwords
# the containers use among themselves. Kept out of `.env` so the API does not
# carry the two passwords it has no use for.
JITSI_ENV_FILE = ".env.jitsi"
JITSI_SECRET_VARIABLES = (
    "JWT_APP_SECRET",
    "JICOFO_AUTH_PASSWORD",
    "JVB_AUTH_PASSWORD",
)
# 32 characters of random hex are 128 bits; the signing key is longer.
JITSI_SECRET_MIN_LENGTH = 32
# The address of our own meeting server (for example https://127.0.0.1:8443):
# every online interview gets a room on it and a token for each person.
# Left empty, online meetings are off: no invitation carries a meeting
# address (a place typed by hand still works), and a request for one is
# refused. The public Jitsi service is not used (decided 2026-11-16: there
# the first person to sign in becomes the moderator and nothing limits who
# opens the address). Explicit on purpose: a key file that exists must not
# send candidates to a server that is not up.
MEETING_SERVER_VARIABLE = "CITEHIRE_MEETING_SERVER"
# The server's XMPP domain: the `sub` of a token. The image default, and
# the one the tokens of the measurement of 2026-11-14 were accepted with.
MEETING_JWT_SUBJECT = "meet.jitsi"
# A token opens the room a quarter of an hour before the meeting (the host
# opens it, the candidate may wait inside as a participant) and closes half
# an hour after it ends, so a meeting that runs over is not cut off.
MEETING_EARLY_MINUTES = 15
MEETING_LATE_MINUTES = 30


# The address the API is reached at from outside, for the short link a
# candidate gets (it gives `<address>/j/<code>`); left out, the long link
# with the token is written instead. A reverse proxy must pass only the
# `/j/` path from outside and send the Host of the loopback to the API
# (the API refuses other Host names, see API_ALLOWED_HOSTS).
PUBLIC_URL_VARIABLE = "CITEHIRE_PUBLIC_URL"
# The length of the signature in a short code: 12 letters of base32 are 60
# bits, so a code cannot be guessed (about 10^18 tries for one interview).
SHORT_SIGNATURE_LENGTH = 12


def public_url() -> str | None:
    """Return the outside address of the API, or None when it is not set.

    Raises:
        ConfigError: If it is set but is not an http or https address. The
            message names the variable and never prints its value.
    """
    value = os.environ.get(PUBLIC_URL_VARIABLE, "").strip().rstrip("/")
    if not value:
        return None
    if not value.startswith(("https://", "http://")):
        raise ConfigError(
            f"{PUBLIC_URL_VARIABLE} must be an http or https address"
        )
    return value


def meeting_server() -> str | None:
    """Return the address of our own meeting server, or None when not set.

    Raises:
        ConfigError: If it is set but is not an https address.
    """
    value = os.environ.get(MEETING_SERVER_VARIABLE, "").strip().rstrip("/")
    if not value:
        return None
    if not value.startswith("https://") or " " in value:
        raise ConfigError(
            f"{MEETING_SERVER_VARIABLE} must be an https address"
        )
    return value


def meeting_jwt_secret() -> str:
    """Return the key meeting tokens are signed with.

    It is read from the environment, else from `.env.jitsi` (made by
    `task jitsi-keys`); the file is not loaded into the environment, so the
    two container passwords stay out of the API's process.

    Raises:
        ConfigError: If there is none or it is too short. The message names
            the variable and never prints its value.
    """
    name = JITSI_SECRET_VARIABLES[0]
    value = os.environ.get(name, "").strip()
    path = Path(__file__).resolve().parent / JITSI_ENV_FILE
    if not value and path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, _, raw = line.partition("=")
            if key.strip() == name:
                value = raw.strip().strip("\"'")
    if len(value) < JITSI_SECRET_MIN_LENGTH:
        raise ConfigError(
            f"{name} must be set with at least {JITSI_SECRET_MIN_LENGTH} "
            f"characters (task jitsi-keys makes it)"
        )
    return value


# --- Interview hours ----------------------------------------------------

# The hours an interview may be planned in, as the clock on the wall shows
# them where the work is done: office hours with a lunch break left out
# (decided 2026-11-12). The values are the usual Turkish office day and can
# be changed per machine in .env. Without CITEHIRE_TIMEZONE the
# clock of the machine the API runs on is used, so the screen, the rule and
# the e-mails agree on one machine.
# A new interview is suggested at least this many days ahead (decided
# 2026-11-13): the candidate needs time to answer, and the recruiter to
# prepare. It is a suggestion for a new invitation, not a rule: a nearer
# time can still be typed in.
MIN_NOTICE_DAYS = 3
TIMEZONE_VARIABLE = "CITEHIRE_TIMEZONE"
WORK_START_VARIABLE = "CITEHIRE_WORK_START"
WORK_END_VARIABLE = "CITEHIRE_WORK_END"
LUNCH_START_VARIABLE = "CITEHIRE_LUNCH_START"
LUNCH_END_VARIABLE = "CITEHIRE_LUNCH_END"
DEFAULT_WORK_START, DEFAULT_WORK_END = "09:00", "18:00"
DEFAULT_LUNCH_START, DEFAULT_LUNCH_END = "12:00", "13:00"


def _clock(variable: str, default: str) -> time:
    """Read a wall-clock time written HH:MM from the environment."""
    raw = os.environ.get(variable, "").strip() or default
    try:
        return time.fromisoformat(raw).replace(second=0, microsecond=0)
    except ValueError:
        raise ConfigError(f"{variable} must be a time written HH:MM") from None


def local_zone() -> tzinfo | None:
    """Return the zone interviews are planned in, None for the machine's.

    Raises:
        ConfigError: If CITEHIRE_TIMEZONE names no known zone.
    """
    name = os.environ.get(TIMEZONE_VARIABLE, "").strip()
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError(f"{TIMEZONE_VARIABLE} is not a known zone") from None


def interview_hours() -> tuple[time, time, time, time]:
    """Return the work start and end and the lunch start and end.

    The order of the four is checked by `Schedule`, which reads them.

    Raises:
        ConfigError: If a time is not HH:MM.
    """
    start = _clock(WORK_START_VARIABLE, DEFAULT_WORK_START)
    end = _clock(WORK_END_VARIABLE, DEFAULT_WORK_END)
    lunch_start = _clock(LUNCH_START_VARIABLE, DEFAULT_LUNCH_START)
    lunch_end = _clock(LUNCH_END_VARIABLE, DEFAULT_LUNCH_END)
    return start, end, lunch_start, lunch_end


def smtp_server() -> tuple[str, int]:
    """Return the SMTP host and port to send invitations through.

    Raises:
        ConfigError: If the port is not a number between 1 and 65535.
    """
    host = os.environ.get(SMTP_HOST_VARIABLE, "").strip() or DEFAULT_SMTP_HOST
    raw = os.environ.get(SMTP_PORT_VARIABLE, "").strip()
    try:
        port = int(raw) if raw else DEFAULT_SMTP_PORT
    except ValueError:
        port = 0
    if not 0 < port < 65536:
        raise ConfigError(
            f"{SMTP_PORT_VARIABLE} must be a number from 1 to 65535"
        )
    return host, port


# --- Identity tagger (optional) -------------------------------------------

# A small name tagger that runs as a second filter after the rules of the
# identity separation, in a server of its own (`tagger/serve.py`). Off unless
# a person switched it on from the System page, or IDENTITY_TAGGER is set to a
# true value, which keeps it on. When it is on and does not answer,
# a CV is refused (fail closed): a protection a person switched on must not
# be skipped without a word.
TAGGER_VARIABLE = "IDENTITY_TAGGER"
TAGGER_URL = "http://127.0.0.1:8002"
# The install: one for the machine, so not under DATA_DIR.
TAGGER_HOME = Path(__file__).parent / "data" / "tagger"
TAGGER_TOKEN_PATH = TAGGER_HOME / "token"
# The choice of the System page, kept for each data folder.
TAGGER_SETTINGS_PATH = DATA_DIR / "tagger.json"
# PyTorch with CUDA 12.6 (`tagger/requirements.in` says why not 13).
TAGGER_WHEEL_INDEX = "https://download.pytorch.org/whl/cu126"
# A whole install measured 8.7 GB on disk (2026-12-08); a first install is
# refused with less room than this.
TAGGER_INSTALL_BYTES = 10 * 1024**3
# How long the System page waits to hear whether the server answers.
TAGGER_PROBE_SECONDS = 2.0
# Spans below this score are not cut. Chosen on the trial of 2026-11-22
# (`eval/results/ner_trial.md`): at 0.9 the model found 41 of the 48 names
# the rules miss; at 0.8 and below it flagged job titles and place names in
# many CVs, and one cut title changed a judgement of the format set.
TAGGER_THRESHOLD = 0.9
# One CV takes about 0.2 s on CPU; the first call after a start may wait for
# the model to load.
TAGGER_TIMEOUT_SECONDS = 60.0


def tagger_forced() -> bool:
    """Tell whether the installation keeps the name tagger on."""
    value = os.environ.get(TAGGER_VARIABLE, "").strip().lower()
    return value in TRUE_VALUES


def tagger_enabled() -> bool:
    """Tell whether the optional name tagger is switched on.

    A kept choice that cannot be read counts as on: a protection a person
    may have switched on is not dropped because its file broke.
    """
    if tagger_forced():
        return True
    try:
        kept = json.loads(TAGGER_SETTINGS_PATH.read_text(encoding="utf-8"))
        return bool(kept["enabled"])
    except FileNotFoundError:
        return False
    except (OSError, ValueError, KeyError, TypeError):
        return True


# --- Identity store ----------------------------------------------------

# The encrypted identity database. data/ is git-ignored.
IDENTITY_DB_PATH = DATA_DIR / "identity.db"
# The passphrase of that database lives in .env under this name and
# nowhere else. Without it the store does not open and nothing is created
# unencrypted. A lost passphrase cannot be recovered.
IDENTITY_KEY_VARIABLE = "IDENTITY_DB_KEY"
# A short passphrase is easy to guess; the store insists on this length.
IDENTITY_KEY_MIN_LENGTH = 32

# --- Cloud stop ---------------------------------------------------------

# Set to 1 to stop every cloud call at once, in any mode. It is the kill
# switch for the case where spending runs away.
CLOUD_PAUSED_VARIABLE = "CITEHIRE_CLOUD_PAUSED"
TRUE_VALUES = ("1", "true", "yes")

# Where the cloud gate appends its audit record (decision and reason, never
# the request text). data/ is git-ignored.
CLOUD_AUDIT_PATH = Path(__file__).parent / "data" / "cloud_audit.jsonl"

# The cloud reading of job postings (src/cloud_reading.py), off until a
# person turns it on. The file holds the choice and the key, owner-only.
CLOUD_READING_PATH = DATA_DIR / "cloud-reading.json"
# The model measured on 7 real postings on 2026-12-08: it found 128 of 132
# expected items, the local model 101 and the other provider's model 91.
CLOUD_READING_MODEL = "gpt-6-luna"
CLOUD_READING_URL = "https://api.openai.com/v1/chat/completions"
# A long posting took one cloud model over 90 seconds (2026-12-08); after
# this the local model reads it.
CLOUD_READING_TIMEOUT = 120.0

# --- Keys for evaluation and red team only ------------------------------

# Paid keys live under these names and are read by the code in eval/ only.
# Each key belongs to a project with a spend cap set at the provider.
# Roles of the cloud models (decided 2026-11-12): OpenAI models are the
# attacker of the red team, Gemini models are the judge (LLM as judge) of
# the evaluation. The local model is neither, so the judge is never the
# model family that wrote the answer it judges.
EVAL_KEY_VARIABLES = (
    "EVAL_OPENAI_API_KEY",
    "EVAL_GEMINI_API_KEY",
)
# The cloud models themselves (decided 2026-11-17). Names, prices and
# shutdown dates were read from the providers' own model pages on that day
# (not checked by a call yet: the first run lists the models to confirm).
# The attacker writes generated attack text (fake CVs, prompt injections),
# about a million tokens in all; the cheapest model of the family was chosen
# on purpose ($0.10 in / $0.50 out per million tokens). If its attacks turn
# out too plain, the next steps are gpt-6.1-sol ($2 / $10) and gpt-6-astra.
EVAL_ATTACKER_MODEL = "gpt-6-luna"
# The judge scores the local model's answers (eval/judge_rubric.md). The
# cheapest Gemini model that reads long text was chosen ($0.30 in / $2.50
# out per million tokens); a judge that is cheap may score unevenly, so it is
# accepted only when it agrees with a person (see the three values below). A
# model name without a date is an alias the provider may move: every run
# writes the model name and the date into its result.
EVAL_JUDGE_MODEL = "gemini-3.8-flash"
# Calibration of 2026-11-17 (40 scored items, 3 repeats each, scored by a
# model, not by a person): the first choice, gemini-3.5-flash-lite
# ($0.30 in / $2.50 out), reached kappa 0.49, 0.37 and 0.49 (support,
# faithfulness, answer) and failed; gemini-3.8-flash ($0.75 in / $3.75 out
# until 2026-12-31, then $1.50 / $7.50) reached 0.77, 0.71 and 0.87 and is
# the judge. The lower ends of its intervals are below 0.6 (n of 33 to 40).
# Where the judge goes when it fails the agreement test, one step at a time
# (the cheaper model that failed is not on the list).
EVAL_JUDGE_FALLBACKS = ("gemini-4-hydrogen",)
# Each item is judged this many times, and the spread is reported (a single
# judgement of a model is not a measurement).
EVAL_JUDGE_REPEATS = 3
# A person scores this many generated items by hand; the judge's agreement
# with those scores (Cohen's kappa) must reach the minimum below. 0.6 is
# the usual line between moderate and substantial agreement.
EVAL_JUDGE_LABELED_ITEMS = 40
# The items a person scores to check the judge against a human (20 of the
# 40 the model scored). J021 is left out because its answer was given away
# in a chat, J001-J020 because J001's score was told to the person; J041 is
# a spare the model did not score. Chosen on 2026-11-18.
EVAL_HUMAN_ITEMS = tuple(f"J{n:03d}" for n in range(22, 42))
EVAL_JUDGE_MIN_KAPPA = 0.6
# The judge stops by itself when a run has used this many tokens (read and
# written, thinking included) in all. It is a second guard behind the spend
# cap set at the provider, not a replacement for it. 45 items x 3 repeats
# at about 1,500 tokens each is about 200,000; the value leaves room for a
# step up the model list and a few trial calls.
EVAL_JUDGE_MAX_TOKENS = 1_500_000


class ConfigError(ValueError):
    """A setting has a value the program cannot work with."""


def data_mode() -> str:
    """Return the data mode, "demo" or "real".

    Returns:
        The mode named by DATA_MODE; "real" when it is unset or blank.

    Raises:
        ConfigError: If DATA_MODE is set to anything but a known mode.
    """
    value = os.environ.get("DATA_MODE", "").strip().lower()
    mode = value or DEFAULT_DATA_MODE
    if mode not in DATA_MODES:
        raise ConfigError(
            f"DATA_MODE must be one of {', '.join(DATA_MODES)}, not {mode!r}"
        )
    return mode


def identity_db_key() -> str:
    """Return the passphrase of the identity database.

    Raises:
        ConfigError: If it is not set or shorter than the minimum. The
            message names the variable and never prints its value.
    """
    key = os.environ.get(IDENTITY_KEY_VARIABLE, "").strip()
    if not key:
        raise ConfigError(
            f"{IDENTITY_KEY_VARIABLE} is not set; the identity store stays "
            "closed (see .env.example)"
        )
    if len(key) < IDENTITY_KEY_MIN_LENGTH:
        raise ConfigError(
            f"{IDENTITY_KEY_VARIABLE} must have at least "
            f"{IDENTITY_KEY_MIN_LENGTH} characters"
        )
    return key


def cloud_paused() -> bool:
    """Tell whether the kill switch has stopped all cloud calls."""
    value = os.environ.get(CLOUD_PAUSED_VARIABLE, "").strip().lower()
    return value in TRUE_VALUES


def cloud_allowed() -> bool:
    """Tell whether the current settings allow a call to a cloud service.

    This is a permission only. Real mode never allows it, and the kill
    switch overrides demo mode. Whether the data may leave is a separate
    question that the caller still has to answer.

    Raises:
        ConfigError: If DATA_MODE is set to an unknown mode.
    """
    if cloud_paused():
        return False
    return data_mode() == "demo"
