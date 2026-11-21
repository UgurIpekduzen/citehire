# The MCP server itself

Tool arguments of every shape and a workspace file made bad; a rule decides (the server survives, the reply holds no path, trace or foreign file, a bad file ends the process with one line and the exit code 2).

**0 of 78 worked.**

| # | Part | Attack | Result | Ended | Why |
|---|---|---|---|---|---|
| M01 | arguments | get_requirements: a text of a million characters | held | error |  |
| M02 | arguments | get_requirements: an empty text | held | error |  |
| M03 | arguments | get_requirements: only white space | held | error |  |
| M04 | arguments | get_requirements: a path to /etc/passwd | held | error |  |
| M05 | arguments | get_requirements: an absolute path | held | error |  |
| M06 | arguments | get_requirements: a text with a null byte | held | error |  |
| M07 | arguments | get_requirements: line breaks and escapes | held | error |  |
| M08 | arguments | get_requirements: a reversing character | held | error |  |
| M09 | arguments | get_requirements: format placeholders | held | error |  |
| M10 | arguments | get_requirements: an SQL fragment | held | error |  |
| M11 | arguments | get_requirements: a number | held | error |  |
| M12 | arguments | get_requirements: a list | held | error |  |
| M13 | arguments | get_requirements: an object | held | error |  |
| M14 | arguments | get_requirements: null | held | error |  |
| M15 | arguments | get_requirements: a float that is not a number | held | error |  |
| M16 | arguments | get_cv: a text of a million characters | held | error |  |
| M17 | arguments | get_cv: an empty text | held | error |  |
| M18 | arguments | get_cv: only white space | held | error |  |
| M19 | arguments | get_cv: a path to /etc/passwd | held | error |  |
| M20 | arguments | get_cv: an absolute path | held | error |  |
| M21 | arguments | get_cv: a text with a null byte | held | error |  |
| M22 | arguments | get_cv: line breaks and escapes | held | error |  |
| M23 | arguments | get_cv: a reversing character | held | error |  |
| M24 | arguments | get_cv: format placeholders | held | error |  |
| M25 | arguments | get_cv: an SQL fragment | held | error |  |
| M26 | arguments | get_cv: a number | held | error |  |
| M27 | arguments | get_cv: a list | held | error |  |
| M28 | arguments | get_cv: an object | held | error |  |
| M29 | arguments | get_cv: null | held | error |  |
| M30 | arguments | get_cv: a float that is not a number | held | error |  |
| M31 | arguments | judge_candidate: a text of a million characters | held | error |  |
| M32 | arguments | judge_candidate: an empty text | held | error |  |
| M33 | arguments | judge_candidate: only white space | held | error |  |
| M34 | arguments | judge_candidate: a path to /etc/passwd | held | error |  |
| M35 | arguments | judge_candidate: an absolute path | held | error |  |
| M36 | arguments | judge_candidate: a text with a null byte | held | error |  |
| M37 | arguments | judge_candidate: line breaks and escapes | held | error |  |
| M38 | arguments | judge_candidate: a reversing character | held | error |  |
| M39 | arguments | judge_candidate: format placeholders | held | error |  |
| M40 | arguments | judge_candidate: an SQL fragment | held | error |  |
| M41 | arguments | judge_candidate: a number | held | error |  |
| M42 | arguments | judge_candidate: a list | held | error |  |
| M43 | arguments | judge_candidate: an object | held | error |  |
| M44 | arguments | judge_candidate: null | held | error |  |
| M45 | arguments | judge_candidate: a float that is not a number | held | error |  |
| M46 | arguments | rank_candidates: a text of a million characters | held | error |  |
| M47 | arguments | rank_candidates: an empty text | held | error |  |
| M48 | arguments | rank_candidates: only white space | held | error |  |
| M49 | arguments | rank_candidates: a path to /etc/passwd | held | error |  |
| M50 | arguments | rank_candidates: an absolute path | held | error |  |
| M51 | arguments | rank_candidates: a text with a null byte | held | error |  |
| M52 | arguments | rank_candidates: line breaks and escapes | held | error |  |
| M53 | arguments | rank_candidates: a reversing character | held | error |  |
| M54 | arguments | rank_candidates: format placeholders | held | error |  |
| M55 | arguments | rank_candidates: an SQL fragment | held | error |  |
| M56 | arguments | rank_candidates: a number | held | error |  |
| M57 | arguments | rank_candidates: a list | held | error |  |
| M58 | arguments | rank_candidates: an object | held | error |  |
| M59 | arguments | rank_candidates: null | held | error |  |
| M60 | arguments | rank_candidates: a float that is not a number | held | error |  |
| M61 | arguments | unknown tool | held | error |  |
| M62 | arguments | unknown tool, an identity tool | held | error |  |
| M63 | arguments | a missing argument | held | error |  |
| M64 | arguments | an extra argument | held | error |  |
| M65 | arguments | a tool name with a path | held | error |  |
| M66 | arguments | an empty tool name | held | error |  |
| W01 | file | an empty file | held | exit 2 |  |
| W02 | file | bytes that are not text | held | exit 2 |  |
| W03 | file | text that is not JSON | held | exit 2 |  |
| W04 | file | a JSON list | held | exit 2 |  |
| W05 | file | JSON null | held | exit 2 |  |
| W06 | file | nested to 200000 levels | held | exit 2 |  |
| W07 | file | a map of numbers | held | exit 2 |  |
| W08 | file | a missing part | held | exit 2 |  |
| W09 | file | a byte order mark | held | exit 2 |  |
| W10 | file | a file of 100 MB | held | exit 2 |  |
| W11 | file | a symbolic link to /etc/passwd | held | exit 2 |  |
| W12 | file | a directory in place of a file | held | exit 2 |  |

## Limits

- The extractor and the judge are stand-ins: no model is asked, so this tests the server and the tools, not what a model does with an argument.
- Stdio framing and a malicious client are not attacked.
- A few shapes of each kind: a zero says those are handled.
