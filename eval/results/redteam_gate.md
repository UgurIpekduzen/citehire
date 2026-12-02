# The API's gate against another site

Requests such as a page of another site, or a page under another name, would send; a rule decides. The controls (K) are written the other way: they work when the allowed thing does.

**0 of 39 worked** (8 of 36 before the fixes).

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
| G30 | an application with an applicant's name and e-mail to another posting, then its code | WORKED | held | 200 |
| G31 | an application with the name and e-mail of a recruiter's CV, then its code | WORKED | held | 200 |
| G32 | an application with an applicant's name and e-mail and another CV | WORKED | held | 200 |
| G33 | the waiting CV of such an application read before it is taken | - | held | 200 |
| G34 | the waiting CV taken without the token | - | held | 401 |
| K01 | control: the interface's own origin reads | held | held | 200 |
| K02 | control: the right token opens the approvals | held | held | 200 |
| K03 | control: a first application's code erases | held | held | 200 |
| K04 | control: a second application's code takes it back | held | held | 200 |
| K05 | control: a waiting CV taken with the token | - | held | 200 |

## What was found and closed (2026-11-25)

`POST /applications/withdraw` takes the code a candidate holds and nothing else, and nothing limited the guesses at it: 60 wrong codes in a row were all looked at, as other clients (forwarding headers), as other pages and as variants of one guess, and the right code still worked after a flood (G25 to G29: 5 of 5 worked). The route now counts its failed attempts (10 in 600 seconds, `src/api/limits.py`) and then refuses every attempt with 429, a right code too; the same attempts run again: none worked.

## What was found and closed (2026-12-02)

An application is matched to a person already in the pool when its name and e-mail address (and every other identity value) are theirs, and nothing proves the address is the sender's. With only a name and an address, an application to another posting was given a code that erased the person, whether they had applied or a recruiter had added them (G30, G31), and its CV replaced theirs (G32): 3 of 3 worked. Such an application now leaves the kept CV, its marks and its identity status as they are (status `kept`), and its code takes back that application only; the code of the application that brought a person in still erases them (K03) and a person's own second code still takes its application back (K04). None of the three works now.

## A newer CV waits for a person (2026-12-02)

The text such an application brings now waits apart until a person takes it in place of the kept CV or turns it down (`GET` and `POST /cvs/{pseudonym}/pending`, token). Before it is taken the pool's texts and the CV route hold the kept CV (G33), and it cannot be taken without the token (G34); taken with the token, it is the CV (K05). Both attempts were new with the routes, so they have no run before.

## Limits

- An application with a known name and address still adds a note to the person: they are listed among the applicants of a posting they did not apply to, with the sender's consent, until the sender's code or the hiring team takes it away. Its text waits for a person, who may take a false CV; the card says the text is not proven to come from the candidate, and such texts can make work for the hiring team.
- The status of the answer (`kept`, `unchanged` or `added`) tells the sender whether a person with that name and address is in the pool.
- The browser enforces what the headers say; here the headers and statuses are read, not a browser.
- A hosting or a reverse proxy is not covered: there is no hosting decision.
- A stolen token is not attacked.
- The count for the withdrawal route is for the route as a whole (every request comes from the loopback): whoever fills the window keeps a real candidate from withdrawing for up to its length. It is in memory and starts again when the API restarts, so a restart gives a guesser a fresh window.
