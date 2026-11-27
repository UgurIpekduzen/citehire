"""The long cases of the hybrid measurement stand where they say."""

import pytest

from eval import identity_hybrid as hybrid


@pytest.mark.parametrize(("name", "offset"), hybrid.LONG)
def test_the_name_starts_at_the_offset(name: str, offset: int) -> None:
    assert hybrid.long_text(offset).index("Murat") == offset


def test_the_new_families_are_not_drawn_as_pages() -> None:
    families = {c["family"] for c in hybrid.page_texts()}
    assert not families & {"disguised", "long", "lookalike"}
