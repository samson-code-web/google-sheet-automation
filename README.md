# Automated REST API to Google Sheets Pipeline (Python + Polars vs. n8n)

An automated data integration project that extracts paginated movie data from the **OMDb REST API**, cleans and deduplicates the records, and syncs them into **Google Sheets**—implemented in **two interchangeable versions** inside a containerized **Docker Compose** stack:

1. **Code-First Pipeline (`Python` + `httpx` + `Polars` + `gspread`):** High-speed vectorized data transformation with exponential backoff retry logic.
2. **Low-Code Workflow (`n8n` + External Python Task Runner):** Visual scheduled workflow with dynamic pagination, request batching, and automated **Gmail error alerts**.

---

## Architecture

### Version 1: Python + Polars Pipeline (`main.py`)

    OMDb REST API (Paginated JSON) → httpx (Pooled Client) → Polars (Clean & Deduplicate) → gspread (Bulk Update) → Google Sheets

### Version 2: n8n Workflow (`n8n` + `task-runners`)

    Schedule Trigger → Python Code Node (Page Generator) → HTTP Request (Batched) → IF & Split Out → Google Sheets (Upsert) → Gmail Notification
                                                                                                     ↳ Error Workflow → Gmail Alert

---

## Key Engineering Features

- **Dynamic API Pagination:** Fetches multi-page REST API results cleanly (`page=1..N`) and stops early if the API signals end-of-results (`Response: False`).
- **Vectorized Cleaning with Polars:** Drops null IDs, deduplicates records by `imdbID`, regex-extracts 4-digit release years (`\d{4}`), filters missing posters, and sorts descending.
- **Resilience & Rate-Limit Protection:** Implements **exponential backoff with random jitter** (`min(2**attempt, 32) + jitter`) across both `httpx` network errors and Google Sheets `APIError` quotas.
- **Container Security & Isolation:**
  - Runs the Python service as a **non-root user** (`user:appgroup`) with `PYTHONUNBUFFERED=1` for real-time console logs.
  - Mounts `service-account.json` **read-only (`:ro`)** at runtime and excludes secrets via `.dockerignore` and `.gitignore`.
  - Runs **n8n** with isolated **external task runners** (`n8nio/runners`).

---

## Project Structure

    ├── main.py                  # Python + Polars + gspread sync pipeline
    ├── requirements.txt         # Python dependencies (httpx, polars, gspread)
    ├── Dockerfile               # Hardened non-root Python 3.14 image
    ├── docker-compose.yaml      # Multi-container stack (sheet + n8n + task-runners)
    ├── .dockerignore            # Excludes secrets, venv, and host files from image
    ├── .gitignore               # Prevents credentials and caches from entering Git
    └── README.md                # Project documentation

---

## Getting Started (Docker Compose)

### 1. Prerequisites
- Docker & Docker Compose installed
- An [OMDb API key](https://omdbapi.com)
- A Google Cloud **Service Account** JSON key (`service-account.json`) with **Google Sheets API** enabled and Editor access shared to your target spreadsheet

### 2. Configure Environment Variables
Create a `.env` file in the project root:

    API_KEY=your_omdb_api_key
    SHEET_ID=your_google_sheet_id
    N8N_RUNNERS_AUTH_TOKEN=your_secure_random_token

Place your Google Cloud credentials file in the root directory as `service-account.json`.

### 3. Run the Python Pipeline
Build and execute the containerized Python + Polars sync:

    docker compose up --build sheet

Example console output:

    2026-12-10 22:15:01 - INFO - Page 1 fetched
    2026-12-10 22:15:02 - INFO - Page 2 fetched
    ...
    2026-12-10 22:15:04 - INFO - Fetched 50 -> Cleaned 46 rows
    2026-12-10 22:15:05 - INFO - Google Sheet updated successfully

### 4. Run the n8n Visual Workflow
Start n8n and the external Python task runner:

    docker compose up -d n8n task-runners

Open **`http://localhost:5678`** in your browser to inspect, test, or schedule the workflow.

---

## Author

**Samson** — Data Engineering & Workflow Automation (`Python • SQL • Polars • n8n • Docker • AWS • Snowflake • dbt`)
