"""The measure of an address in a side column. Every value is made up."""

from eval import identity_column as column


def test_neither_set_leaves_more_than_five_in_100() -> None:
    for name in column.SETS:
        rows = column.run(name)
        assert sum(bool(r["left"]) for r in rows) * 20 <= len(rows)
        assert not sum(r["removed"] + r["dates"] for r in rows)


def test_a_street_left_behind_is_counted() -> None:
    row = column.judged("Doktor Mustafa Enver Bey Caddesi", "Izmir", 18, True)
    assert "mustafa" in row["left"] and not row["removed"]


def row_of(read: str) -> dict:
    who = column.person(4)
    own = column.contacts(who)
    return {"who": who, "own": own, "drawn": "\n".join(own), "read": read}


def test_a_page_read_whole_leaves_nothing() -> None:
    own = "\n".join(column.contacts(column.person(4)))
    got = column.judged_page(row_of(f"SUMMARY\nOperations work\n\n{own}"))
    assert not (got["street"] or got["given"] or got["seen"])


def test_a_street_on_a_page_is_counted() -> None:
    got = column.judged_page(row_of("SUMMARY\nAtatürk was kept here"))
    assert got["street"]


def test_the_report_holds_both_sets() -> None:
    text = column.report({name: column.run(name) for name in column.SETS})
    assert "| seen | 18 |" in text and "| held | 30 |" in text
