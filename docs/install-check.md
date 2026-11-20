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
