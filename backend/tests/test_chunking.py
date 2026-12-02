from app.domain.chunking import PREAMBLE_SECTION, chunk_text

RESUME = """Jane Doe
Senior Engineer, Lisbon

EXPERIENCE
Acme Corp, Staff Engineer, 2021 to Present
- Led a team of five building a retrieval pipeline.
- Cut inference cost by 40%.

Education:
BSc Computer Science, University of Porto

## Skills
Python, TypeScript, Postgres
"""


def test_splits_on_upper_case_labelled_and_markdown_headings() -> None:
    chunks = chunk_text(RESUME)

    assert [chunk.section for chunk in chunks] == [
        PREAMBLE_SECTION,
        "EXPERIENCE",
        "Education",
        "Skills",
    ]


def test_mixed_case_headings_need_section_vocabulary() -> None:
    text = "What You Bring\nFive years of Python.\nAcme Corp\nBuilt things."

    chunks = chunk_text(text)

    assert [chunk.section for chunk in chunks] == ["What You Bring"]
    assert "Acme Corp" in chunks[0].text


def test_text_before_the_first_heading_is_kept() -> None:
    chunks = chunk_text(RESUME)

    assert "Jane Doe" in chunks[0].text


def test_bullets_and_sentences_are_not_mistaken_for_headings() -> None:
    chunks = chunk_text(RESUME)
    experience = chunks[1]

    assert "- Led a team of five building a retrieval pipeline." in experience.text
    assert "Cut inference cost by 40%." in experience.text


def test_long_sections_are_split_on_line_boundaries_under_the_limit() -> None:
    lines = [f"- Responsibility number {number} described in a full line." for number in range(40)]
    text = "REQUIREMENTS\n" + "\n".join(lines)

    chunks = chunk_text(text, max_chars=300)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 300 for chunk in chunks)
    assert all(chunk.section == "REQUIREMENTS" for chunk in chunks)
    assert "\n".join(chunk.text for chunk in chunks) == "\n".join(lines)


def test_a_single_over_long_line_is_split_at_word_boundaries() -> None:
    text = "SUMMARY\n" + " ".join(["word"] * 200)

    chunks = chunk_text(text, max_chars=100)

    assert all(len(chunk.text) <= 100 for chunk in chunks)
    assert sum(chunk.text.count("word") for chunk in chunks) == 200


def test_indexes_are_sequential_across_sections() -> None:
    chunks = chunk_text(RESUME)

    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))


def test_empty_or_whitespace_text_yields_no_chunks() -> None:
    assert chunk_text("") == []
    assert chunk_text("  \n\n  ") == []
