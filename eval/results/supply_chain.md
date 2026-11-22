# Supply chain

What the project's packages, images, actions and model are pinned to, and one trial of a changed package.

| # | Check | Looked at | Result |
|---|---|---|---|
| S1 | uv.lock: registry, https and sha256 of every file | 144 | ok |
| S2 | pyproject.toml: every dependency is locked | 27 | ok |
| S3 | package-lock.json: integrity of every package | 174 | ok |
| S4 | docker-compose.yaml: every image has a tag and a digest | 8 | ok |
| S5 | audit workflow: every action is pinned to a commit | 3 | ok |
| S6 | config.py: the model digest is a full sha256 | 1 | ok |
| S8 | a package whose hash was changed is refused by the installer | 1 | ok |
| S7 | task audit: known vulnerabilities in the locked set | 1 | ok |

## Limits

- A lock fixes what was chosen, not that it was safe: a package that was malicious when it was locked is locked as it was.
- pip-audit knows the vulnerabilities that have been reported; a new one is not found until it is.
- A real attack with a malicious package is not tried, only the defence that refuses a changed one.
- The model digest is checked by `task preflight` against the running server, which needs the server.
