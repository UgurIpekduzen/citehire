# CiteHire web interface

React, TypeScript and Vite, in Turkish and English, light and dark. The
screens follow the "Ferah" design of the planning document. Node and npm run
in a container (service `web` of `docker-compose.yaml`); nothing is installed
on the machine.

Run these from the repository root:

| Command | What it does |
|---|---|
| `task web` | the dev server on http://127.0.0.1:5173 (needs `task api` running); prints a sign-in link to open once in each browser |
| `task web:npm -- install` | any npm command in the container |
| `task web:check` | lint, types and tests |

Layout: `src/locales/{tr,en}` the texts (one file per screen, the same keys
in both languages), `src/i18n` the language rules, `src/theme` light and
dark, `src/api` the client of the API, `src/pages` the screens.

The interface shows pseudonyms and identity-free content only; the identity
store is reached through the API's approval endpoints and nowhere else.
