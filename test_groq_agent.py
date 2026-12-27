import json

import pytest

import groq_agent


class FakeWorksheet:
    def __init__(self, rows):
        self.rows = rows

    def get_all_records(self):
        return self.rows


class FakeGoogleClient:
    def __init__(self, worksheet):
        self.worksheet = worksheet

    def open_by_key(self, sheet_id):
        return self

    @property
    def sheet1(self):
        return self.worksheet


def run_agent(monkeypatch, question, rows, groq_responses):
    calls = []
    worksheet = FakeWorksheet(rows)
    monkeypatch.setenv("SHEET_ID", "test-sheet-id")
    monkeypatch.setattr(
        groq_agent.gspread,
        "service_account",
        lambda **kwargs: FakeGoogleClient(worksheet),
    )
    monkeypatch.setattr("builtins.input", lambda _: question)

    def fake_ask_groq(prompt):
        calls.append(prompt)
        return groq_responses.pop(0)

    monkeypatch.setattr(groq_agent, "ask_groq", fake_ask_groq)
    groq_agent.handling_with_polars()
    return calls


def make_rows(count):
    return [
        {
            "Title": f"Movie {i}",
            "Year": 2000 + i % 20,
            "imdbID": f"tt{i:07d}",
            "Type": "movie",
            "Poster": f"https://example.test/poster/{i}",
        }
        for i in range(count)
    ]


def test_final_groq_prompt_is_limited_to_twenty_rows(monkeypatch, capsys):
    calls = run_agent(
        monkeypatch,
        "Recommend a movie",
        make_rows(100),
        ['{"Title":null}', "Here are some options."],
    )

    prompt = calls[1]
    rows_start = prompt.index("Matching records: ") + len("Matching records: ")
    sent_rows = json.loads(prompt[rows_start:])

    assert len(sent_rows) == 20
    assert "Total matching records: 100." in prompt


def test_type_filter_uses_sheet_header_key_case_insensitively(monkeypatch):
    rows = make_rows(2)
    rows[0]["Type"] = "movie"
    rows[1]["Type"] = "series"
    calls = run_agent(
        monkeypatch,
        "Show series",
        rows,
        ['{"Type":"SERIES"}', "Found one series."],
    )

    assert '"Title": "Movie 1"' in calls[1]
    assert '"Title": "Movie 0"' not in calls[1]


def test_year_range_filter_includes_both_bounds(monkeypatch):
    rows = make_rows(4)
    for row, year in zip(rows, (2004, 2005, 2010, 2011)):
        row["Year"] = year

    calls = run_agent(
        monkeypatch,
        "Show movies from 2005 through 2010",
        rows,
        ['{"year_min":2005,"year_max":2010}', "Two matches."],
    )

    assert '"Title": "Movie 1"' in calls[1]
    assert '"Title": "Movie 2"' in calls[1]
    assert '"Title": "Movie 0"' not in calls[1]
    assert '"Title": "Movie 3"' not in calls[1]


def test_title_filter_is_case_insensitive(monkeypatch):
    calls = run_agent(
        monkeypatch,
        "Find movie 1",
        make_rows(3),
        ['{"Title":"mOvIe 1"}', "Found it."],
    )

    assert '"Title": "Movie 1"' in calls[1]
    assert '"Title": "Movie 0"' not in calls[1]
    assert '"Title": "Movie 2"' not in calls[1]


def test_imdb_id_filter_matches_exactly(monkeypatch):
    calls = run_agent(
        monkeypatch,
        "Find IMDb ID tt0000001",
        make_rows(3),
        ['{"imdbID":"tt0000001"}', "Found it."],
    )

    assert '"imdbID": "tt0000001"' in calls[1]
    assert '"imdbID": "tt0000000"' not in calls[1]
    assert '"imdbID": "tt0000002"' not in calls[1]


def test_poster_filter_treats_empty_and_na_as_missing(monkeypatch):
    rows = make_rows(3)
    rows[0]["Poster"] = ""
    rows[1]["Poster"] = "N/A"

    calls = run_agent(
        monkeypatch,
        "Show movies without a poster",
        rows,
        ['{"Poster":false}', "Two movies have no poster."],
    )

    assert '"Title": "Movie 0"' in calls[1]
    assert '"Title": "Movie 1"' in calls[1]
    assert '"Title": "Movie 2"' not in calls[1]


def test_count_question_sends_count_without_movie_rows(monkeypatch):
    calls = run_agent(
        monkeypatch,
        "How many movies are there?",
        make_rows(3),
        ['{}', "There are 3 movies."],
    )

    assert "Total matching records: 3." in calls[1]
    assert "Matching records: []" in calls[1]


def test_missing_sheet_id_fails_before_accessing_google(monkeypatch):
    monkeypatch.delenv("SHEET_ID", raising=False)

    with pytest.raises(RuntimeError, match="SHEET_ID"):
        groq_agent.handling_with_polars()


def test_filter_response_without_json_is_rejected(monkeypatch):
    with pytest.raises(ValueError, match="did not return a JSON filter object"):
        run_agent(monkeypatch, "Find a movie", make_rows(1), ["No filters here."])


def test_unsupported_filter_key_is_rejected(monkeypatch):
    with pytest.raises(ValueError, match="unsupported filter fields"):
        run_agent(
            monkeypatch,
            "Find a sci-fi movie",
            make_rows(1),
            ['{"Genre":"Sci-Fi"}'],
        )