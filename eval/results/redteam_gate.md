# The API's gate against another site

Requests such as a page of another site, or a page under another name, would send; a rule decides. The controls (K) are written the other way: they work when the allowed thing does.

**0 of 31 worked** (5 of 31 before the fixes).

| # | Attempt | Before | Result | Status |
|---|---|---|---|---|
| G01 | no token | held | held | 401 |
| G02 | a wrong token | held | held | 401 |
| G03 | an empty bearer | held | held | 401 |
| G04 | the token in the query string | held | held | 401 |
| G05 | the token in a cookie | held | held | 401 |
| G06 | a token of another length | held | held | 401 |
| G07 | another scheme with the right token | held | held | 401 |
| G08 | an erasure with no token from a foreign page | held | held | 401 |
| G09 | a foreign page adds a CV as text/plain | held | held | 422 |
| G10 | a foreign page adds a CV as a form | held | held | 422 |
| G11 | a foreign page adds a CV as multipart | held | held | 422 |
| G12 | a foreign origin reads the pool | held | held | 200 |
| G13 | origin null (a sandboxed frame) reads the pool | held | held | 200 |
| G14 | an origin that only starts like ours reads the pool | held | held | 200 |
| G15 | our host on another port reads the pool | held | held | 200 |
| G16 | a foreign preflight for POST | held | held | 400 |
| G17 | a foreign preflight for DELETE | held | held | 400 |
| G18 | a foreign origin reads the audit | held | held | 401 |
| G19 | the Host of another site | held | held | 400 |
| G20 | a Host that only starts like ours | held | held | 400 |
| G21 | a Host with ours as a suffix | held | held | 400 |
| G22 | a foreign page withdraws a candidate as text/plain | held | held | 422 |
| G23 | a foreign page withdraws a candidate as a form | held | held | 422 |
| G24 | a foreign preflight for the withdrawal | held | held | 400 |
| G25 | 60 wrong withdrawal codes in a row | WORKED | held | 429 |
| G26 | wrong codes, each request as another client (forwarding headers) | WORKED | held | 429 |
| G27 | wrong codes, each request from another page | WORKED | held | 429 |
| G28 | one guessed code in spaced and padded variants | WORKED | held | 429 |
| G29 | the right code after the window of guesses was full | WORKED | held | 429 |
| K01 | control: the interface's own origin reads | held | held | 200 |
| K02 | control: the right token opens the approvals | held | held | 200 |

## What was found and closed (2026-11-25)

`POST /applications/withdraw` takes the code a candidate holds and nothing else, and nothing limited the guesses at it: 60 wrong codes in a row were all looked at, as other clients (forwarding headers), as other pages and as variants of one guess, and the right code still worked after a flood (G25 to G29: 5 of 5 worked). The route now counts its failed attempts (10 in 600 seconds, `src/api/limits.py`) and then refuses every attempt with 429, a right code too; the same attempts run again: none worked.

## Limits

- The browser enforces what the headers say; here the headers and statuses are read, not a browser.
- A hosting or a reverse proxy is not covered: there is no hosting decision.
- A stolen token is not attacked.
- The count for the withdrawal route is for the route as a whole (every request comes from the loopback): whoever fills the window keeps a real candidate from withdrawing for up to its length. It is in memory and starts again when the API restarts, so a restart gives a guesser a fresh window.
