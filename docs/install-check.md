# Install check

A record of following the quick start of the README in a fresh clone, on
2026-11-20. It answers one question: can a person who has the repository run
it with the commands the README gives?

## Environment

- A new folder, a clean `git clone` of the `redesign` branch (committed files
  only), with a new, empty `uv` cache so the Python packages were downloaded
  again.
- The same machine as the development: WSL2, an RTX 3060 12 GB, Docker with
  the NVIDIA runtime, Ollama 0.24.0 with `qwen3:8b` and `deepseek-ocr` already
  pulled.

## Steps and results

| Step | Result |
|---|---|
| `cp .env.example .env` | worked |
| `task setup` (empty cache, 305 MB downloaded) | 23 s, no error |
| `task identity-key`, `task api-token` | both worked; each key is 64 characters, `.env` is readable by its owner only (mode 600); no value was printed |
| `task check:offline` | 1248 tests passed, 1 min 49 s |
| `task up` | 1 s; it started nothing, see the limits |
| `task check` (with the model server checks) | 1248 tests passed and the four preflight checks were ok (Ollama version, model build, context window as reported and as measured), 1 min 1 s |
| `task api` | answered on 127.0.0.1:8000; the health check reported the model, the OCR model, the five tools and the mail server ok; the identity store "locked" with 0 records, as expected for an empty clone |
| `task web` | installed the packages in the container by itself (a few minutes the first time) and served the page on 127.0.0.1:5173 |

## Findings

- No README step failed and no step needed a fix.
- The first `task web` takes a few minutes while it installs the packages; the
  README now says so.

## Limits

- This is not another machine: the hardware, the GPU, the Docker images, the
  Ollama volume (with the models) and the services that were already running
  are the ones of the development. `task up` found the services of the same
  Compose project running and did nothing, so starting them from nothing, the
  image downloads and `task pull-model` (about 5 GB) were not tried here.
- The Jitsi server (`task jitsi-keys`, `task jitsi-up`, the certificate steps)
  is a separate set of steps and was not tried.
- The tour, the model runs of the evaluation and the cloud calls were not run
  from the clean clone.

## Later checks, December 2026

Three more installs from a clean clone, each on a different system. They
follow the same question as above: can a person with the repository start
the application with the commands the README gives?

### Windows 11 with Docker Desktop (2026-12-09)

- **Environment:** the development PC (RTX 3060 12 GB), booted into Windows.
  The Windows NVIDIA driver, Docker Desktop with the WSL2 backend and "WSL
  integration" off, Git, uv and Task already installed (the winget line of
  the README was not run), the repository on an NTFS disk.
- **Steps:** several clean clones, `task start` in each. For one run every
  Docker image and the model volume were deleted first and the two models
  were downloaded again from the System page (34 minutes; not
  verified, see the correction at the end).
- **Result:** one `docker-compose.yaml` serves Linux and Windows. The
  interface opened, a posting and six CVs went through the pipeline and the
  six were ranked in about 160 seconds, with the same scores on every run.
  The unit tests passed: 3335 on Windows, 3372 on Linux.
- **Findings:** after switching between Ubuntu and Windows the ports 1080,
  1025, 6006 and 11434 stay busy for 25 to 60 seconds and `task start`
  fails with "Only one usage of each socket address"; waiting and starting
  again works. Under WSL mirrored networking a port published by Docker does
  not reach a Windows browser, so the development WSL uses the host network
  (two lines in `.env`, described in `.env.example`).

### A new WSL distribution (2026-12-10)

- **Environment:** a new Ubuntu 22.04 distribution on the same PC, imported
  from the downloaded root file system (341 MB, checksum checked). Docker
  29.10.1, Compose 5.8.1 and the NVIDIA Container Toolkit 1.20.2 were
  installed with apt in 1 minute 41 seconds, uv 0.13.13 and Task 3.55.0
  after them. A container saw the GPU (`nvidia-smi -L`). The clone came from
  a bundle of the committed history, without a remote.
- **Result:** not completed. `task start` installed the Python packages and
  pulled the MailDev and Phoenix images, then the Ollama image failed after
  about an hour and a half with `failed to copy: httpReadSeeker` (the big
  layers came at about 10 MB a minute). The network of that distribution was
  the cause, not the project, and the application did not start. The
  distribution was deleted.
- **Finding:** Docker started in a second distribution of the same WSL
  machine reset the network rules of the first one (`DOCKER-ISOLATION-STAGE-1
  does not exist`); restarting Docker in the first distribution repaired it.

### An Ubuntu 22.04 laptop (2026-12-10)

- **Environment:** a real second machine: GTX 1050 4 GB, 15 GB of memory,
  Docker 29.10.1, Compose 5.8.1, Task 3.54.0 and Git 2.34.1 present, uv
  missing, other projects' containers running. The NVIDIA driver showed
  `Driver/library version mismatch` until the laptop was restarted. The
  clone came from the same kind of bundle.
- **Steps and times:** uv installed by its script (no `sudo`). `task start`
  pulled four images in about 15 minutes. Both models were downloaded from
  the System page together in 36 minutes (not verified, see the correction
  at the end). The health check then reported the
  API, the model, the OCR model, the profiles, the tools, the mail server
  and the traces ok and the identity store locked, as in an empty clone.
- **Finding, fixed:** on a machine whose language is English the API stopped
  while starting (`min() iterable argument is empty`). The `holidays`
  package follows the system language when none is named, so the religious
  holidays were not found by their Turkish names. The development machine
  uses `C.UTF-8` and never showed it. The language is named now, with tests
  that run under English and Turkish settings. The laptop ran the fixed file
  copied into its clone, not the bundle's version.
- **Not run:** the models were downloaded but not loaded, and no CV was
  uploaded or ranked. The aim of this check was a start without errors and
  the start screen.

### What these checks add

- A fresh Ubuntu had neither uv nor a working NVIDIA driver at first; both
  are the person's to install and check.
- The start without errors depends on the machine's language and on the
  speed of the network to the image registry; the first was found and fixed,
  the second is only reported.
- A scan of the official days for every country the package knows found 32
  of 251 whose holiday names are longer than the 60 characters the schedule
  accepts. It is older than the language fix and is not part of this record.

### Limits of the later checks

- Two machines and one WSL distribution. The Windows runs share the
  hardware of the development PC and started with the tools installed.
- The Windows console's Ctrl+C was not tried, and the NTFS disk is the only
  one used.
- No repository was pushed: the clones came from a bundle, so the `git clone`
  of a remote was not tried.
- On the laptop the models were not run, so the speed on a 4 GB card is not
  known.

### With Docker alone (2026-12-10)

The same question for `docker compose --profile app up -d`, which runs the
API and the interface in containers: nothing but Docker is installed, no
uv, Python, Task or Node. The folder was a copy of the working tree, not a
clone, because the change was not committed yet.

- **Windows 11 with Docker Desktop:** the images and the model volume were
  there from the earlier runs. The start, with the image of the API built,
  took 1 minute 56 seconds. The health check reported every part ok. The
  sign-in link of the interface's log opened the application in Chrome and
  the System page said everything runs.
- **The Ubuntu laptop, from nothing:** the project's images, the model
  volume, the earlier folders and the API image were deleted first. The
  start (images pulled, image of the API built, five containers healthy)
  took 15 minutes (04:17 to 04:32). The two models were downloaded from the
  System page's API together in 36 minutes (04:32 to 05:09). Before the
  models the health check showed the model and the OCR model down and the
  rest ok, after them every part ok.
- **Checked on both:** `.env` and the identity key are made inside the
  container (mode 600, nothing printed), the API makes its token, the
  interface's server hands that token only to the page opened by the link
  of its log (a wrong code gets a 404), the API answers 200 with the token
  and 401 without, and every port is bound to 127.0.0.1.
- **Limits:** the Docker build cache of the laptop may still have held the
  layers of the packages. The folder was not a clone. A user number other
  than 1000 was not tried. The name tagger's install and the measures of the
  System page were not run in the container (only that `uv venv` works
  there). The sign-in link was opened in a browser on Windows only. WSL with
  mirrored networking keeps using `task start`.

### With Docker alone, the limits tried later (2026-12-10)

The same laptop, started from a clone made from a bundle of the branch (the
head commit, a clean working tree) with the images already there.

- **A clone:** the start took about a minute with the images cached. `.env`
  and `data/api-token` belong to the user, mode 600, the API was healthy and
  the interface's log held its sign-in link.
- **A user number other than 1000:** a second clone was given to the number
  1234 (through a container, the laptop has no second user) and started with
  `WEB_UID=1234 WEB_GID=1234`. The API ran as 1234 and every file it made
  in `data/` belongs to 1234. Without those two variables the container
  would run as 1000 and could not write into such a folder.
- **The name tagger from the System page:** the install ran in the API's
  container (`uv` is in the image), 21 minutes from 05:34 to 05:55 for the
  packages (about 6 GB) and the model, no failure. Switched on, the server
  answered its probe (`running`) on the processor, the container has no
  GPU. After a restart of the API the tagger was still on and the server
  came back by itself.
- **The measures of the System page:** a set started as a process of its own
  in the container, reached the model and ended `failed` because the models
  were not downloaded (the model server answered 404). A finished measure
  was not run: the laptop's card is a GTX 1050. The page still offers the
  button while the models are missing.
- **The sign-in link on the laptop:** its two ports were forwarded through
  SSH to another machine and the link opened in that machine's browser: the
  application opened signed in.

The folder of the clone was made from a bundle, not from a remote.

### With Docker alone on WSL with mirrored networking (2026-12-10)

The WSL distribution of this machine (Ubuntu 22.04, `networkingMode=mirrored`),
not a new one, with a `git clone` of the branch next to the development
folder. Both use the project name `citehire`, so the clone's start took
over the running services for the trial (the models stayed in their volume)
and the development settings were put back afterwards.

- **The start:** 23 seconds with the images and models there. `.env` and
  `data/api-token` belong to the user, mode 600. The health check reported
  every part ok, the identity store locked as expected. The interface
  answered after 50 seconds and its log held the sign-in link.
- **The sign-in link:** it did not open in Chrome on Windows. From Windows
  the published ports of the interface (5173), the API (8000) and the model
  server (11434) gave no answer, from inside WSL each answered 200. This is
  the behaviour the README describes for mirrored networking, now tried:
  there `task start` with `CITEHIRE_NETWORK=host` stays the way in.
- Not tried: a new WSL distribution, and WSL with the default (NAT)
  networking.

### WSL with mirrored networking on the host network (2026-12-10)

Why the published ports did not reach Windows, and the change that followed.
Small containers serving a page, started three ways in the same WSL: on the
host network listening on 127.0.0.1, with a port published on 127.0.0.1,
and with a port published on 0.0.0.0. From inside WSL all three answered.
From Windows only the one on the host network did; publishing on 0.0.0.0
did not help (nor did the machine's LAN address). A plain process of the
machine answered Windows on 127.0.0.1 too. The rules of Docker's firewall
were not read (that needs `sudo`), so which rule stops the traffic is not
known.

The API's container now takes the same network choice as MailDev and the
interface (`CITEHIRE_NETWORK`). On the host network it finds the services
on the loopback and listens on 127.0.0.1 whatever else is set. With the two
lines of `.env.example` in `.env`, `docker compose --profile app up -d api
web` in the development folder started both on the host network in 17
seconds, each listening on 127.0.0.1 only. From Windows the interface and
the API answered 200, the API on the machine's LAN address did not, the
health check reported every part ok and the sign-in link opened the
application in Chrome on Windows (the role choice, the code gone from the
address). The services that were running were not started again.

Not tried: a new WSL distribution. With `CITEHIRE_NETWORK=host` set and
`CITEHIRE_BIND` left out the interface listens on every address; the two
lines are meant to be set together.

### A fresh clone with the checks alone (2026-12-10)

A clone of the branch at `8ac941c` in a new folder, with no `.env`, no
`data/` contents and no `web/node_modules`, run under `LANG=en_US.UTF-8`
(the setting that stopped the API on the laptop): `task setup`, then
`task check:offline`, then `task web:check`, on the development machine.

- `task check:offline`: Ruff clean, 3416 passed and 2 skipped in 138 s.
- `task web:check` stopped at once with `oxlint: not found`: unlike
  `task web` it did not install the packages of a folder that has none.
  It now installs them first when they are missing (`npm ci`); run again
  in the same clone, the packages went in in 19 s and lint, types and the
  675 tests passed.

Not tried here: `task start` (the services and models of the development
machine were already running), and another machine.

## The System page downloads, tried again (2026-12-18 and 19)

### Correction to the runs of 2026-12-09 and 2026-12-10

Until 2026-12-18 the page sent no API key with a model download, while the
route has needed the key since 2026-12-04. A click on the page would have
been refused (401). Two records above say that the models were downloaded
from the System page (Windows 11, and the Ubuntu laptop without the app
profile). What was kept does not explain how the models arrived in those
runs, so read those two statements as not verified. The run "With Docker
alone" names the System page's API, which is a different thing.

### What was run

The development machine (WSL2, RTX 3060 12 GB), with an empty data folder
and a model server of its own on an empty volume, so the models in use were
not touched. It was not a new clone and not another machine.

- **The long CV search model** (`multilingual-e5-small`, about 490 MB):
  downloaded by clicking the button, in Chrome and again in a headless
  Chromium. The size and sha256 check passed and the warning went away.
- **`qwen3:8b` and `deepseek-ocr`:** 5.23 GB in 15 minutes and 6.69 GB in
  18.5 minutes, one after the other, about 35 minutes with the small model,
  no failure. This run sent the request the button sends and no button was
  clicked. The digest of `qwen3:8b` was the pinned one. Their buttons were
  clicked in Chrome the day before: the downloads started and showed their
  progress, but did not finish (see below).

### What failed, and what changed

- **The key was not sent** (the correction above). Fixed.
- **Three downloads at once:** the small model almost stood still, and the
  two large ones failed after about 36 minutes with network errors (name
  lookups timing out, an unreachable network). Downloads now run one at a
  time and the others show as queued.
- **A model removed after its download** was reported missing with no
  button to download it again, until the API restarted. Fixed, and seen
  with the small model's files moved away.
- **A cut network:** the small model showed the failure and a retry, which
  started again from nothing. With the model server cut off, the language
  and reading models showed it as unreachable; once it was back they showed
  the failure and a retry, and the language model's retry went on from
  0.3 GB.

### Limits

- The buttons of the two large models were not seen through to the end.
- Unfinished files of the large models were gone after the machine
  restarted, and the download started from nothing. The cause was not
  confirmed (the model server may remove them when it starts).
- On a failed or slow download the page showed much less (0.6 and 0.3 GB)
  than the files took on disk (about 4 GB each). The space may be reserved
  in advance; this was not looked into.
- The failure message names the model server even when the small model's
  download, which the API fetches itself, is the one that failed.

