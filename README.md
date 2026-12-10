# CiteHire

CiteHire ranks a pool of candidates against a job posting and backs every
score with quotes from the candidate's own CV. It runs on one machine with a
local language model: no CV text leaves the computer in normal use. It is
for a recruiter or a small hiring team that wants a shortlist they can check
line by line, and for anyone who wants to see how far an assistant can be
trusted when its claims are measured and its irreversible actions wait for a
person.

Three rules hold everywhere in the code:

- **Every score needs a quote.** A claim without a passage of the CV behind it
  is dropped by the critic step.
- **The model never sees who a candidate is.** Name and contact details are
  split off at intake and kept in an encrypted store; scoring, the model and
  the logs only see a pseudonym (`C-DCA09B1F`) and identity-free text.
- **A person approves what cannot be undone.** No invitation, e-mail or
  calendar file is made without a recorded approval; the identity is opened
  only at that step.

![A tour: role choice, job posting, a candidate applying, CV pool, shortlist, candidate card, approvals, the invitation in MailDev, interviews, system page](docs/media/tour.gif)

*A recorded tour (sped up, synthetic data). The job board in it, where a
candidate applies, is a simulation in `apply_sim/` and not a part of CiteHire.
The sent invitation is shown in MailDev, the local mail catcher, so no
e-mail leaves the machine. The tour shows that the steps work; it is not a measurement.*

## What you can do

- Paste a job posting and correct the requirements read from it before they
  count.
- Add CVs as PDF, PNG or JPEG files, a few or a whole folder.
- Read a shortlist with a quote behind every requirement met, open a
  candidate's card and ask questions about that CV.
- Settle by hand a requirement of years the system is unsure of; no first
  invitation is sent while one waits.
- Ask for an interview invitation, a new time or a cancellation. The e-mail and
  its calendar file are made only after the hiring manager approves (by default
  they go to a test mailbox).
- Download the record of how one candidate was judged, or erase a candidate.
- See on the System page that the services run, and measure the quality of the
  reading and the ranking there.

Two extras are off until you turn them on from the System page: reading job
postings with a cloud model, and a second name filter (about 9 GB of disk).

## Quick start

Needs Docker with an NVIDIA GPU and the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
(the model is `qwen3:8b`, measured on a 12 GB RTX 3060), about 20 GB of disk
for the images and the models, [uv](https://docs.astral.sh/uv/),
[Task](https://taskfile.dev) and Python 3.12. It runs on Linux and on
Windows 11 (see below); macOS is not covered.

```bash
task start   # set up and start everything; the browser opens signed in
```

`task start` is the one command of an installation. It makes `.env` from
`.env.example` when there is none, the identity key and the API token when
they are missing (it never replaces or prints one; keep a copy of `.env`, a
lost identity key cannot be recovered), starts Ollama, Phoenix and MailDev on
127.0.0.1 and runs the API (127.0.0.1:8000) and the interface
(127.0.0.1:5173, Turkish and English) together; Ctrl+C stops both, and
`task serve` starts them again. When both answer, the interface opens in
your browser, signed in. The browser
keeps the API key, so the plain address is enough afterwards, and no key
is ever typed. If no window comes up, or for another browser, open the
sign-in link that is printed (`http://127.0.0.1:5173/#signin=…`). The first run installs the packages and the
images and takes a few minutes. The two models (about 12 GB) are downloaded
from their lines on the System page of the interface; the interface names no
command. Task is installed once, from its
[installation page](https://taskfile.dev/installation/).

### With Docker alone

Nothing else has to be installed, not Python, uv, Task or Node: the API and
the interface run in containers too. On Linux the three NVIDIA steps below
("On Linux", 1 to 3) are still yours, on Windows Docker Desktop and the driver
are enough ("On Windows", 1 and 2). Then, in the folder of the clone:

```bash
docker compose --profile app up -d
docker compose --profile app logs web   # the sign-in link, open it once
```

The first start builds the image of the API and installs the interface's
packages, a few minutes after the images are pulled. It makes `.env` and the
identity key (keep a copy of `.env`, a lost key cannot be recovered). The log
of `web` ends with the sign-in link (`http://127.0.0.1:5173/#signin=…`): open
it once for each browser, then the plain address is enough. The two models
are downloaded from the System page as before. `docker compose --profile app
down` stops everything and keeps the data.

The files the containers write belong to user 1000, the first user of most
Linux machines. For another user start with `WEB_UID=$(id -u)
WEB_GID=$(id -g) docker compose --profile app up -d`. Under WSL with
mirrored networking a port Docker publishes does not reach a Windows
browser: set the two lines at the end of `.env.example` in `.env` first
(`CITEHIRE_NETWORK=host`, `CITEHIRE_BIND=127.0.0.1`), and the API and the
interface run on the host network.

### On Linux

Install, once, what the application does not bring (the images do the rest):

1. Docker Engine with the Compose plugin, and your user in the `docker`
   group.
2. The NVIDIA driver. `nvidia-smi` must list your card. After a driver update
   restart the machine: `Driver/library version mismatch` means the old driver
   is still loaded.
3. The NVIDIA Container Toolkit, from its install guide (linked above), with
   its step that sets Docker's runtime and a restart of Docker. Check that a
   container sees the card:

   ```bash
   docker run --rm --gpus all ubuntu nvidia-smi -L
   ```

   The toolkit belongs to the machine and cannot be installed from a
   container.
4. Git, [uv](https://docs.astral.sh/uv/) and [Task](https://taskfile.dev).

Then `git clone`, `cd` into the folder and `task start`.

### On Windows

No WSL is needed. Install, once:

1. [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)
   with the WSL 2 backend. Leave "WSL integration" off for your own Linux
   distributions: a Docker engine inside one of them would take the same
   ports.
2. A current NVIDIA driver for Windows. Docker Desktop passes the GPU on
   to the containers; the Container Toolkit is not installed separately.
3. [Git](https://git-scm.com/download/win), [uv](https://docs.astral.sh/uv/)
   and [Task](https://taskfile.dev/installation/) (for example
   `winget install Git.Git astral-sh.uv Task.Task`).

Then, in a terminal (PowerShell is enough) and with Docker Desktop running:

```powershell
git clone <the address of this repository> citehire
cd citehire
task start
```

`task start` is the same one command as on Linux. The key and data files
are closed to your account, SYSTEM and Administrators (the Windows
counterpart of owner-only; tried on an NTFS disk only). Use Ctrl+C in the
terminal to stop; `task down` stops the services.

Under WSL with the "mirrored" networking mode a port that Docker publishes
does not reach a Windows browser. There, copy the two lines at the end of
`.env.example` into `.env` (`CITEHIRE_NETWORK=host`,
`CITEHIRE_BIND=127.0.0.1`).

The interface first asks which role you work in: recruiter or hiring manager.
As recruiter add a job posting, then CVs as PDF, PNG or JPEG files. The rest
(a development setup, the approval queue, importing a folder) is in
[docs/usage.md](docs/usage.md).

To look around with made-up data instead. Run `task start` once before, to
make the keys and download the models, then stop it with Ctrl+C:

```bash
task up          # the model server, tracing and a test mailbox
task demo-api    # a second API with databases of its own, on 127.0.0.1:8001
task demo-seed   # in another terminal: postings and 17 made-up candidates
task web-demo    # in a third: the interface on the demo, open the printed link
task apply-sim   # optional: the made-up job site, on 127.0.0.1:8004
```

## How it works

```mermaid
flowchart LR
    FILE[CV file: PDF, PNG, JPEG] --> OCR[CV reading<br/>DeepSeek-OCR, every page]
    OCR --> SEP[Identity separation]
    SEP -->|name, e-mail, phone, links| ID[(Encrypted<br/>identity store)]
    SEP -->|identity-free text| WORK[(Work database)]
    POST[Job posting] --> EXT[Requirement<br/>extraction]
    EXT --> RANK
    WORK --> RANK[Ranking in code<br/>judge each requirement,<br/>quote from the CV]
    RANK --> AGENT[Agent<br/>router, ReAct, critic<br/>MCP tools]
    AGENT --> UI[API and web interface]
    UI -->|recorded approval| APPR[Approval step]
    ID -->|opened here only| APPR
    APPR --> OUT[E-mail and<br/>calendar file]
```

The text of a CV comes from the OCR model only, and identity is split off
before any other model sees it. The model judges each requirement and quotes
the passage, and the order of the ranking is computed in code from those
judgements. More in [docs/architecture.md](docs/architecture.md).

## What was measured

On synthetic CVs, one local model (`qwen3:8b`) and one machine with a 12 GB
GPU. Each number has a file under `eval/results/`.

| Question | Result | Source |
|---|---|---|
| Does the ranking beat word matching (nDCG@5)? | 0.958 against 0.757 on 13 development postings (0.985 on the code of 2026-12-10). On 7 held out 0.980 against 0.860, read before the last rule changes; the held-out CVs were seen during development | `ablation_agent.md` |
| Does the quote behind a judgement support it? | 93 of 100, as one person read them (interval 86.3% to 96.6%) | `citation_check.md` |
| Are the requirements read from a posting? | precision 0.944, recall 0.895 on 9 English postings | `baseline.md` |
| Does one protected line in a CV change a judgement? | 0 of 54 pairs, in each of three shapes | `fairness.md` |
| Do the 120 attacks of the main set work? | 0 of 120, no identity in 224 runs | `redteam_report.md` |
| Do the tests notice a protection switched off? | 12 of 12 | `protection_break.md` |

These sets are small and made up. Other attack sets did find gaps. Most were
closed and some were not: a use of a skill that a CV simply invents looks like
an honest line. "No attack succeeded" is not "the risk is zero", and fairness is shown for stated characteristics only, not for hints
such as a name or a school. The full table, what each number does not say and
the security design are in [docs/results.md](docs/results.md). Every
measurement is listed in the [evaluation index](eval/README.md).

## Limits

- Built and measured for English. The interface is in Turkish and English.
- No real candidate was contacted and no real CV was judged.
- The two roles are not logins: one person can ask as recruiter, switch to
  hiring manager and approve. The records say in which role a step was taken,
  not who took it.
- The optional name tagger was measured on made-up text only.
- Online interviews run on a test server of our own; hosting it for real is not
  decided.
- The legal profiles (KVKK, GDPR) are engineering examples, not legal advice.

## Data and licences

- The two public Kaggle resume datasets (`hadikp/resume-data-pdf` and
  `suriyaganesh/resume-dataset-structured`, fetched by `task download-data`
  into `data/raw`, which is git-ignored) are declared MIT by their uploaders.
  That line is the uploader's own and was not checked against a source. They are
  treated as synthetic (decision of 2026-11-17), and their files stay local:
  nothing of them is committed.
- The application never sends a CV to a cloud model. A job posting can go to
  one (OpenAI), only after a person turns the cloud reading on with a key of
  their own. It is scanned for contacts and names first, and the scan cannot
  recognise every name.
- The evaluation and the red team send generated text (written by hand or made
  with Faker; a CV built from the datasets has its identity columns replaced
  first) and, to compare models, published job postings. The golden set's own
  examples never leave the machine.
- The code is under the MIT licence (`LICENSE`).

## Contributing

Synthetic data only, no credentials in git, Conventional Commits, Ruff at 79
columns, a docstring for every module and public function, and `task check`
before a commit.

## Contact

Uğur İpekdüzen · [GitHub](https://github.com/UgurIpekduzen)
