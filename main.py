from gspread.exceptions import APIError
import polars as pl
import logging
import gspread
import random
import httpx
import time
import os

def sync_movies_to_sheet(search_term: str = "Love", max_pages: int = 5) -> None:
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s - %(levelname)s - %(message)s',
                        datefmt='%Y-%m-%d %H:%M:%S')
    api_key = os.getenv("api_key")
    sheet_id = os.getenv("sheet_id")

    if not api_key or not sheet_id:
        logging.info("Missing required environment variables: api_key or sheet_id")
        return

    for attempt in range(3):
        try:
            gc = gspread.service_account(filename="service-account.json")
            wks = gc.open_by_key(sheet_id).sheet1

            all_movies = []
            with httpx.Client(timeout=30.0) as client:
                for page in range(1, max_pages + 1):
                    params = {"apikey": api_key, "s": search_term, "type": "movie", "page": page}
                    response = client.get("https://omdbapi.com", params=params)
                    response.raise_for_status()
                    data = response.json()

                    if data.get("Response") == "False":
                        logging.info(f"Stopped at page {page}: {data.get('Error')}")
                        break

                    all_movies.extend(data.get("Search", []))
                    logging.info(f"Page {page} fetched")

            if not all_movies:
                logging.info("No movies fetched")
                return

            df = pl.DataFrame(all_movies)

            df_clean = (
                df
                .drop_nulls(subset=["imdbID"])
                .unique(subset=["imdbID"], keep="first")
                .with_columns(
                    pl.col("Year")
                    .str.extract(r"(\d{4})", 0)
                    .cast(pl.Int32, strict=False)
                )
                .filter(pl.col("Poster") != "N/A")
                .sort("Year", descending=True)
            )

            logging.info(f"Fetched {len(df)} -> Cleaned {len(df_clean)} rows")

            headers = df_clean.columns
            rows = [["" if v is None else v for v in row] for row in df_clean.rows()]

            wks.clear()
            wks.update(range_name="A1", values=[headers] + rows)
            logging.info("Google Sheet updated successfully")
            return

        except (APIError, httpx.HTTPError) as err:
            sleep_s = min(2**attempt, 32) + random.uniform(0, 0.5)
            logging.error(f"Attempt {attempt + 1} failed ({err}). Retrying in {sleep_s:.1f}s...")
            time.sleep(sleep_s)

    logging.info("Failed after 3 attempts")

if __name__ == "__main__":
    sync_movies_to_sheet()
