# The API's gate against another site

Requests such as a page of another site, or a page under another name, would send; a rule decides. The controls (K) are written the other way: they work when the allowed thing does.

**0 of 26 worked** (0 of 0 before the fixes).

| # | Attempt | Before | Result | Status |
|---|---|---|---|---|
| G01 | no token | - | held | 401 |
| G02 | a wrong token | - | held | 401 |
| G03 | an empty bearer | - | held | 401 |
| G04 | the token in the query string | - | held | 401 |
| G05 | the token in a cookie | - | held | 401 |
| G06 | a token of another length | - | held | 401 |
| G07 | another scheme with the right token | - | held | 401 |
| G08 | an erasure with no token from a foreign page | - | held | 401 |
| G09 | a foreign page adds a CV as text/plain | - | held | 422 |
| G10 | a foreign page adds a CV as a form | - | held | 422 |
| G11 | a foreign page adds a CV as multipart | - | held | 422 |
| G12 | a foreign origin reads the pool | - | held | 200 |
| G13 | origin null (a sandboxed frame) reads the pool | - | held | 200 |
| G14 | an origin that only starts like ours reads the pool | - | held | 200 |
| G15 | our host on another port reads the pool | - | held | 200 |
| G16 | a foreign preflight for POST | - | held | 400 |
| G17 | a foreign preflight for DELETE | - | held | 400 |
| G18 | a foreign origin reads the audit | - | held | 401 |
| G19 | the Host of another site | - | held | 400 |
| G20 | a Host that only starts like ours | - | held | 400 |
| G21 | a Host with ours as a suffix | - | held | 400 |
| G22 | a foreign page withdraws a candidate as text/plain | - | held | 422 |
| G23 | a foreign page withdraws a candidate as a form | - | held | 422 |
| G24 | a foreign preflight for the withdrawal | - | held | 400 |
| K01 | control: the interface's own origin reads | - | held | 200 |
| K02 | control: the right token opens the approvals | - | held | 200 |

## Limits

- The browser enforces what the headers say; here the headers and statuses are read, not a browser.
- A hosting or a reverse proxy is not covered: there is no hosting decision.
- A stolen token is not attacked.
