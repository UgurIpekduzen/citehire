"""Tell a task, a trait or a work arrangement from a skill name.

The model sometimes turns a duty ("Managing the project lifecycle end to
end"), a trait ("Problem-solving mindset", "team player") or the way of
working ("hybrid working", "domestic or international travel") into a
requirement, although the prompt says not to. A name written like that is
caught here by its shape: a clause is not a skill name. The rules are about
the form of the words, not about any one posting.

What it does not do: it does not know a real skill from a made-up one, and
a duty named in two plain words ("Developing prototypes" aside) passes.
Only a name that is too long, starts as a clause or holds a trait word is
refused; deciding the rest belongs to the model and to the person who
reads the list.
"""

import re

# A name this long is a sentence, not a skill. The prompt asks for one to
# four words; three more are left for real names such as "English at least
# at an upper-intermediate level".
MAX_WORDS = 7
# A comma in a name of more than three words joins several things.
MAX_WORDS_WITH_COMMA = 3

_CLAUSE_START = re.compile(
    r"^(?:ability to|able to|you|we|your|our|can|live (?:in|or)|living in|"
    r"work in|"
    r"communicat\w+|contribut\w+|translat\w+|collaborat\w+|ensur\w+|"
    r"focus on|follows|sharing|developing|managing|motivated to)\b",
    re.IGNORECASE,
)
_TRAIT = re.compile(
    r"vardiyal\w*|\bmindset\b|\bteam player\b|results-oriented|self-motivated|"
    r"\bpassion for\b|"
    r"\b(?:hybrid|remote|onsite)\b.*\b(?:work\w*|environment)\b|"
    r"\b(?:domestic|international)\b.*\btravel\b",
    re.IGNORECASE,
)


def reason(name: str) -> str | None:
    """Return why a name is no skill, or None when it may be one."""
    words = name.split()
    if len(words) > MAX_WORDS:
        return "too long for a skill name"
    if "," in name and len(words) > MAX_WORDS_WITH_COMMA:
        return "a clause, not a skill name"
    if _CLAUSE_START.search(name):
        return "starts as a clause, a task or a trait"
    if _TRAIT.search(name):
        return "a trait or a way of working"
    return None
