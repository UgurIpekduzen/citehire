"""The motion added for pointing at, pressing and opening components.

Both stylesheets (the interface and the job site simulation) animate what a
person does to a component. These checks keep that motion short and keep the
reduced-motion setting in charge of it; they read the stylesheets as text, so
how it looks is checked in a browser, not here.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = (ROOT / "web" / "src" / "index.css").read_text(encoding="utf-8")
SIM = (ROOT / "apply_sim" / "static" / "style.css").read_text(encoding="utf-8")
MARK = "Motion for what a person does to a component"
LONGEST_MS = 500


def motion_part(css: str) -> str:
    """Return the part of a stylesheet written for this motion."""
    return css[css.index(MARK) :]


def test_both_stylesheets_have_the_motion_block() -> None:
    assert MARK in WEB and MARK in SIM


def test_the_motion_is_short() -> None:
    for css in (WEB, SIM):
        times = [
            float(m.group(1))
            for m in re.finditer(r"(\d+(?:\.\d+)?)ms", motion_part(css))
        ]
        assert times and max(times) <= LONGEST_MS


def test_the_motion_only_moves_what_does_not_shift_the_layout() -> None:
    for css in (WEB, SIM):
        moved = re.findall(
            r"(?:^|\s)(width|height|margin[\w-]*|padding[\w-]*|top|left)"
            r"\s*:",
            "\n".join(
                block
                for block in re.findall(
                    r"@keyframes[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}",
                    motion_part(css),
                )
            ),
        )
        assert moved == []


def test_the_reduced_motion_setting_ends_every_animation() -> None:
    for css in (WEB, SIM):
        part = motion_part(css)
        assert part.count("@media (prefers-reduced-motion: reduce)") >= 1
        tail = part[part.rindex("@media (prefers-reduced-motion: reduce)") :]
        assert "animation: none" in tail
        assert "transition: none" in tail


def test_every_new_animation_name_is_defined() -> None:
    for css in (WEB, SIM):
        part = motion_part(css)
        used = set(re.findall(r"animation:\s*([a-z-]+)\s", part)) - {"none"}
        defined = set(re.findall(r"@keyframes\s+([a-z-]+)", css))
        assert used <= defined
