# OMDb to Google Sheets Movie Pipeline

This project fetches movie search results from the [OMDb API](https://www.omdbapi.com/), cleans them with Polars, and updates a Google Sheet. Running `main.py` then launches a command-line assistant that reads the sheet, uses Groq to translate a question into supported filters, applies those filters locally with Polars, and asks Groq to phrase an answer from the matching records. You can also run `groq_agent.py` on its own to query the existing sheet.

The Python code accesses Google Sheets; Groq does not connect to the sheet directly. For regular answers, at most 20 matching rows are sent to Groq to keep prompts bounded. Count questions use the exact filtered count instead of sending rows. The sheet currently contains `Title`, `Year`, `imdbID`, `Type`, and `Poster`, so it cannot answer questions about fields such as rating, genre, plot, or runtime.


## Demo

![Google Sheet updated by the pipeline](assets/sheet-result.png)

![AI agent answering questions about the sheet](assets/agent-demo.png)

## Components

### ETL (`main.py`)

`main.py` searches OMDb (default term `Love`, movie type, up to 5 pages), removes records without an IMDb ID, deduplicates by `imdbID`, extracts a four-digit year, removes `N/A` posters, sorts newest year first, then clears and rewrites the first worksheet. Clearing and writing are separate requests, so a failed write after the clear can leave the sheet empty. HTTP and Google Sheets API errors are retried up to three times with exponential backoff and jitter.

### Sheet assistant (`groq_agent.py`)

The assistant reads the current worksheet each time it runs. Supported filters are an explicitly mentioned title, an inclusive year range, exact IMDb ID, type, and poster availability. Python validates the filter response and Polars performs the search. Groq receives a bounded set of matching rows to compose the answer; do not send confidential sheet data unless you are comfortable sharing it with the Groq API.

### Optional n8n services

![Google Sheet updated by the pipeline](assets/n8n-version.png)

`docker-compose.yaml` defines n8n and its external task-runner service. This repository does **not** include an exported or preconfigured n8n workflow; create and configure one in the n8n UI if you want to use these services.

## Project files

| File | Purpose |
| --- | --- |
| `main.py` | OMDb extraction, Polars cleanup, and Google Sheets update |
| `groq_agent.py` | Interactive question/filter/answer flow over Google Sheets records |
| `test_main.py` | Tests for the ETL behavior |
| `test_groq_agent.py` | Tests for supported filters, bounded answer context, and invalid/configuration cases |
| `requirements.txt` | Runtime libraries and development/test tools |
| `Dockerfile` | Python 3.14 image; runs `test_main.py` before the ETL |
| `docker-compose.yaml` | ETL, n8n, and external task-runner service definitions |
| `.github/workflows/tests.yml` | CI lint and test workflow |

## Requirements and credentials

- Python 3.14 (or Docker with Docker Compose)
- An [OMDb API key](https://www.omdbapi.com/)
- A Google Cloud service-account JSON file named `service-account.json`, with the Google Sheets API enabled and the service-account email given Editor access to the target spreadsheet
- A Groq API key to use `groq_agent.py`

Keep `service-account.json`, API keys, and `.env` out of source control. The repository ignores JSON credentials and `.env`; rotate any credential that has been exposed.

## Run locally

Create an environment and install dependencies:

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Put `service-account.json` in the project root and export the credentials using the exact environment-variable names the code reads:

```bash
export API_KEY="your_omdb_api_key"
export SHEET_ID="your_google_sheet_id"
export GROQ_API_KEY="your_groq_api_key"
python main.py
```

`main.py` runs the ETL and then launches the interactive Groq assistant, so all three variables are needed. The worksheet is cleared and rewritten after a successful OMDb fetch; see the failure caveat above.

To ask questions about the sheet, also provide your Groq key:

```bash
export GROQ_API_KEY="your_groq_api_key"
# Optional; defaults to openai/gpt-oss-120b
export GROQ_MODEL="your_groq_model"
python groq_agent.py
```

## Run with Docker Compose

Create a root `.env` file for Compose interpolation:

```dotenv
API_KEY=your_omdb_api_key
SHEET_ID=your_google_sheet_id
GROQ_API_KEY=your_groq_api_key
N8N_RUNNERS_AUTH_TOKEN=use_a_long_random_secret
```

Compose passes `API_KEY`, `SHEET_ID`, and `GROQ_API_KEY` under the exact names expected by the Python code. The runner token is required by the Compose configuration even when starting only the `sheet` service. Keep the service-account file at `./service-account.json`; Compose mounts it read-only at runtime. If the non-root container cannot read the file, adjust its ownership/permissions for the container user (UID/GID `1000:1000`) without making the credential world-readable.

Build and run the container interactively:

```bash
docker compose run --build --rm -it sheet
```

The image runs `python -m pytest -q test_main.py` before starting `main.py`. Since `main.py` prompts for a question after syncing, do not start `sheet` with `docker compose up` as a background service; it needs a terminal for input. For unattended scheduling, keep ETL and the interactive assistant as separate commands/services rather than relying on stdin. To start the optional n8n services, use:

```bash
docker compose up -d n8n task-runners
```

Then open `http://localhost:5678`. No workflow is supplied by this repository. The `sheet` service receives `GROQ_API_KEY` from `.env`, so the assistant can run as part of `main.py`.

```bash
docker compose run --rm sheet python groq_agent.py
```

## Checks

Run the same lint and test checks used by CI:

```bash
ruff check .
python -m pytest
```

## License

This project is distributed under the MIT License; see `LICENCE`.
