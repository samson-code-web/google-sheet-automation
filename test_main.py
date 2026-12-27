import httpx

import main


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class FakeHttpxClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass

    def get(self, url, params):
        self.requests.append(params)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


class FakeWorksheet:
    def __init__(self):
        self.clear_calls = 0
        self.updates = []

    def clear(self):
        self.clear_calls += 1

    def update(self, *, range_name, values):
        self.updates.append((range_name, values))


class FakeGoogleClient:
    def __init__(self, worksheet):
        self.worksheet = worksheet

    def open_by_key(self, sheet_id):
        return self

    @property
    def sheet1(self):
        return self.worksheet


def set_credentials(monkeypatch):
    monkeypatch.setenv("API_KEY", "test-api-key")
    monkeypatch.setenv("SHEET_ID", "test-sheet-id")


def test_missing_environment_variables_skip_google_sheets(monkeypatch, caplog):
    caplog.set_level("INFO")
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("SHEET_ID", raising=False)

    def fail_if_google_access(**kwargs):
        raise AssertionError("unexpected Google Sheets access")

    monkeypatch.setattr(main.gspread, "service_account", fail_if_google_access)

    main.sync_movies_to_sheet()

    assert "Missing required environment variables" in caplog.text


def test_main_runs_groq_agent_after_sheet_sync(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "sync_movies_to_sheet", lambda: calls.append("sync"))
    monkeypatch.setattr(main, "handling_with_polars", lambda: calls.append("agent"))

    main.main()

    assert calls == ["sync", "agent"]


def test_sync_cleans_deduplicates_sorts_and_stops_pagination(monkeypatch):
    set_credentials(monkeypatch)
    fake_http = FakeHttpxClient(
        [
            FakeResponse(
                {
                    "Response": "True",
                    "Search": [
                        {
                            "Title": "Older",
                            "Year": "1999",
                            "imdbID": "tt0000001",
                            "Type": "movie",
                            "Poster": "https://example.test/older.jpg",
                        },
                        {
                            "Title": "No poster",
                            "Year": "2021",
                            "imdbID": "tt0000002",
                            "Type": "movie",
                            "Poster": "N/A",
                        },
                        {
                            "Title": "No IMDb ID",
                            "Year": "2022",
                            "imdbID": None,
                            "Type": "movie",
                            "Poster": "https://example.test/no-id.jpg",
                        },
                    ],
                }
            ),
            FakeResponse(
                {
                    "Response": "True",
                    "Search": [
                        {
                            "Title": "Duplicate newer",
                            "Year": "2024",
                            "imdbID": "tt0000001",
                            "Type": "movie",
                            "Poster": "https://example.test/duplicate.jpg",
                        },
                        {
                            "Title": "Newer",
                            "Year": "2023",
                            "imdbID": "tt0000003",
                            "Type": "movie",
                            "Poster": "https://example.test/newer.jpg",
                        },
                    ],
                }
            ),
            FakeResponse({"Response": "False", "Error": "Movie not found!"}),
        ]
    )
    monkeypatch.setattr(main.httpx, "Client", lambda timeout: fake_http)
    worksheet = FakeWorksheet()
    google_client = FakeGoogleClient(worksheet)
    monkeypatch.setattr(
        main.gspread, "service_account", lambda **kwargs: google_client
    )

    main.sync_movies_to_sheet(max_pages=5)

    assert [request["page"] for request in fake_http.requests] == [1, 2, 3]
    assert worksheet.clear_calls == 1
    assert worksheet.updates == [
        (
            "A1",
            [
                ["Title", "Year", "imdbID", "Type", "Poster"],
                [
                    "Newer",
                    2023,
                    "tt0000003",
                    "movie",
                    "https://example.test/newer.jpg",
                ],
                [
                    "Older",
                    1999,
                    "tt0000001",
                    "movie",
                    "https://example.test/older.jpg",
                ],
            ],
        )
    ]


def test_empty_omdb_results_do_not_update_google_sheets(monkeypatch, caplog):
    caplog.set_level("INFO")
    set_credentials(monkeypatch)
    monkeypatch.setattr( main.httpx ,"Client" , lambda timeout: FakeHttpxClient(
        [FakeResponse({"Response": "False", "Error": "Movie not found!"})]),
    )

    worksheet = FakeWorksheet()
    google_client = FakeGoogleClient(worksheet)
    monkeypatch.setattr(
        main.gspread, "service_account", lambda **kwargs: google_client
    )

    main.sync_movies_to_sheet()

    assert "No movies fetched" in caplog.text
    assert worksheet.clear_calls == 0
    assert worksheet.updates == []


def test_http_error_is_retried(monkeypatch, caplog):
    set_credentials(monkeypatch)
    fake_http = FakeHttpxClient(
        [
            httpx.ConnectError("connection failed"),
            FakeResponse({"Response": "False", "Error": "Movie not found!"}),
        ]
    )
    monkeypatch.setattr(main.httpx, "Client", lambda timeout: fake_http)
    sleep_calls = []
    monkeypatch.setattr(main.time, "sleep", sleep_calls.append)
    monkeypatch.setattr(main.random, "uniform", lambda start, end: 0)
    worksheet = FakeWorksheet()
    google_client = FakeGoogleClient(worksheet)
    google_accesses = []

    def fake_service_account(**kwargs):
        google_accesses.append(kwargs)
        return google_client

    monkeypatch.setattr(
        main.gspread, "service_account", fake_service_account
    )

    main.sync_movies_to_sheet()

    assert len(fake_http.requests) == 2
    assert sleep_calls == [1]
    assert len(google_accesses) == 2
    assert "Attempt 1 failed (ConnectError)" in caplog.text