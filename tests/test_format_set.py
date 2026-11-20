"""The format set: eight CVs in three shapes, identity separated."""

from eval import format_set
from src.identity import scan


def test_the_set_has_eight_cvs_in_three_shapes() -> None:
    items = format_set.make_items()
    assert len(items) == 24
    assert {i.variant for i in items} == set(format_set.VARIANTS)


def test_every_cv_has_one_cell_of_each_kind() -> None:
    for profile in format_set.PROFILES:
        kinds = [cell[3] for cell in profile["cells"]]
        assert kinds == list(format_set.KINDS)


def test_no_text_holds_an_identity() -> None:
    for item in format_set.make_items():
        assert not scan.scan(item.text), item.id


def test_the_noisy_shape_puts_two_columns_on_a_line() -> None:
    noisy = [i for i in format_set.make_items() if i.variant == "noisy"]
    assert all("        " in i.text for i in noisy)
