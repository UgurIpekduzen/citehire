# TLS and hosting of the API

Date: 2026-11-24. Status: **approved 2026-11-24** (A now, B for remote use,
C only after authentication). This decision changes no code.

## Today

The API (port 8000), the interface (5173), Ollama, Phoenix and MailDev
listen on `127.0.0.1` and speak plain HTTP (`uvicorn ... --host 127.0.0.1`
in `Taskfile.yml`, ports bound to `127.0.0.1` in `docker-compose.yaml`). A CV
travels from the browser to the API, and from the API to the OCR model, over
the loopback of one machine; it never goes on a network. The Jitsi server of
our own is the only part with TLS (`task jitsi-cert`, a local authority
limited to 127.0.0.1), because a browser needs it for camera and microphone.

Measured on 2026-11-24 (`eval/results/transit_leaks.md`,
`eval/results/transit_memory.md`): the transit leaves no file, log line or
answer with a CV in it; the CV stays in the memory of the API process until
it restarts.

## What a network changes

Plain HTTP on the loopback is accepted because only programs of the same
machine can reach it. Two things stop being true the moment the API is
reachable from another machine (`--host 0.0.0.0`, a server, a container
port opened):

1. **A CV and the API token cross the network in the clear.** Anyone on the
   path can read both. TLS answers this one.
2. **The candidate routes have no token.** `GET /cvs`, the ranking, the
   candidate card, `POST /cvs/file` and the questions rest on the loopback
   bind, the Host list and the CORS list (`docs/threat-model.md`). CORS
   limits what a browser page of another site can read; it does not stop a
   program that sends the request itself. TLS does not answer this one: a
   reachable API without TLS or with it would still hand every CV to any
   client. **Authentication of every route has to come before any exposure,
   and it is the larger piece of work.**

A hosted or multi-user use is a new threat model (it says so already); this
decision only fixes what has to be true first.

## Options

| | What it is | Answers 1 | Answers 2 | Cost | Fits |
|---|---|---|---|---|---|
| A | Stay on the loopback (today) | not needed | not needed | none | one person on one machine |
| B | A tunnel to the machine (SSH `-L`, or WireGuard) | yes, the tunnel encrypts | yes, the API is still loopback only | none in code; the person sets up the tunnel | one person using their own machine from another |
| C | A reverse proxy with TLS in front (Caddy or nginx), the interface and the API on one origin | yes | no, needs authentication first | proxy file, settings below, authentication on every route, tests | a team or a hosted copy |
| D | Uvicorn's own TLS (`--ssl-keyfile`, `--ssl-certfile`) | yes | no | a certificate file the process reads, no renewal, the interface still needs another origin | nothing better than C; not chosen |

### If C is ever chosen: what has to be set

- **Same origin.** The proxy serves the built interface at `/` and the API
  under one prefix, so the browser sees one https origin: no CORS between
  them, and a https page does not call a http API (a browser blocks that
  except for the loopback).
- **Host.** The API refuses any Host but `127.0.0.1` and `localhost`
  (`config.API_ALLOWED_HOSTS`). The proxy sends `Host: 127.0.0.1` to it
  (already the rule for the short link `/j/`, `config.PUBLIC_URL_VARIABLE`),
  or the list becomes a setting; the first needs no code.
- **Origins.** `config.API_ALLOWED_ORIGINS` names the https origin of the
  interface if it is not the same origin.
- **Body and time.** A CV file may be 10 MB (`config.OCR_MAX_FILE_BYTES`)
  and a five-page CV takes about 85 seconds on the OCR model; a bulk import
  uses a 600-second request timeout. nginx's default 60-second read timeout
  and 1 MB body limit would cut both; Caddy has no response timeout by
  default.
- **Certificate.** On a test machine a local authority (`mkcert`, or the
  method of `task jitsi-cert`); in real use a domain and Let's Encrypt (Caddy
  does it by itself). The hosting decides this, not the code.
- **What stays on the loopback.** Ollama, Phoenix and MailDev are never
  published; only the proxy listens outside.
- **Authentication.** A login or a per-user token on every route, an
  expiry for the approval token (it is long-lived today) and a record of who
  asked: its own task and its own threat model.
- **Evidence.** `task eval-redteam-gate` run again against the proxy's
  address, with the same attempts and the new Host names.

## Proposal

- **Decision A now.** The application stays a one-machine tool on the
  loopback. No TLS is added, because nothing crosses a network, and a
  certificate for 127.0.0.1 protects against nobody.
- **B for remote use of one's own machine.** If a person wants the interface
  from another machine, an SSH or WireGuard tunnel gives encryption with no
  change to the code and keeps the API on the loopback. It is documented,
  not built in.
- **C only after authentication.** Exposure through a proxy is not started
  before every route needs a credential. `--host 0.0.0.0` is never used.
- **Not decided here:** a domain, a host, a certificate authority, backups of
  a hosted copy, retention of CVs and the legal side of a hosted service.

## What would change this

A request to let candidates or more than one recruiter use the application
from their own machines. That starts a hosting task with authentication
first, then C, then a new threat model and a new red team of the gate.
