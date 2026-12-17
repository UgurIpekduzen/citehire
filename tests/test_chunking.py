"""Tests for the chunking strategies and their gold lines (no model)."""

from eval import chunk_gold, chunk_retrieval, chunking

CV = """HEAD

EXPERIENCE
Dev, Acme Ltd    2020 - present
- Built things in Python
- Wrote docs

EDUCATION
BSc Maths, Some University, 2012 - 2016
"""


def test_fixed_windows_overlap():
    """Windows hold the size and share words with the next one."""
    chunks = chunking.fixed(" ".join(str(i) for i in range(100)), 40, 30)
    assert len(chunks) == 3
    assert chunks[0].split()[30:] == chunks[1].split()[:10]


def test_section_chunks():
    """Each heading starts a chunk and the top lines are kept."""
    chunks = chunking.by_section(CV)
    assert len(chunks) == 3 and chunks[0] == "HEAD"


def test_item_title_carries_the_job():
    """A bullet under a job brings the job's heading line."""
    chunks = chunking.by_item(CV, titled=True)
    assert "Dev, Acme Ltd    2020 - present\n- Wrote docs" in chunks
    assert "- Wrote docs" in chunking.by_item(CV)


def test_education_dates_are_no_job():
    """A study's dates outside the experience part start no job."""
    chunks = chunking.by_item(CV, titled=True)
    assert "BSc Maths, Some University, 2012 - 2016" in chunks


def test_gold_needs_every_group():
    """A cell is reached only when every group has a line inside."""
    found = [["Built things in Python"], ["Dev, Acme Ltd 2020 - present"]]
    assert chunk_gold.reached(found, ["- Built things in Python"]) is False
    assert chunk_gold.reached(
        found,
        ["Dev, Acme Ltd    2020 - present\n- Built things in Python"],
    )


def test_order_breaks_ties_early():
    """Equal scores keep the earlier chunk first."""
    assert chunk_retrieval.order_of([1.0, 2.0, 2.0]) == [1, 2, 0]
