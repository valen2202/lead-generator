"""
search_maps.py — Step 1 of the Lead Generation Pipeline

Scrapes Google Maps via Apify and writes enriched leads to a Google Sheets tab.
Detects opportunities (no website, amateur platform, low rating, few reviews, etc.)
and extracts review snippets for richer message generation.

Usage:
    python tools/search_maps.py --niche "dentistas" --zone "Palermo, Buenos Aires"
    python tools/search_maps.py --niche "plomeros" --zone "CABA" --max-results 100
"""

import argparse
import os
import sys
from datetime import datetime

from apify_client import ApifyClient
from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

load_dotenv()

APIFY_TOKEN = os.getenv("APIFY_API_TOKEN")
SHEETS_ID = os.getenv("GOOGLE_SHEETS_ID")
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"

HEADERS = [
    "Name", "Category", "Phone", "Website", "Address",
    "Rating", "Reviews", "Maps URL",
    "Description", "Review Snippets", "Opportunity",
    "Scraped Date", "Message",
]

FREE_PLATFORMS = [
    "wix.com", "blogspot.", "wordpress.com", "sites.google.com",
    "weebly.com", "jimdo.com", "webnode.", "freewebsite.",
]


def detect_opportunity(item):
    signals = []
    website = item.get("website") or ""
    rating = item.get("totalScore") or 0
    reviews = item.get("reviewsCount") or 0
    imgs = item.get("imageCount") or 0

    if not website:
        signals.append("sin presencia web")
    elif any(p in website.lower() for p in FREE_PLATFORMS):
        signals.append("web amateur (Wix/Blogspot)")

    if rating and float(rating) < 3.5:
        signals.append("rating bajo - evaluar")

    if reviews < 5:
        signals.append("pocas reseñas")

    if not item.get("description"):
        signals.append("perfil de Maps incompleto")

    if imgs < 3:
        signals.append("pocas fotos en Maps")

    return " | ".join(signals) if signals else "perfil completo"


def get_review_snippets(item):
    reviews = item.get("reviews") or []
    snippets = []
    for r in reviews[:3]:
        text = (r.get("text") or r.get("textTranslated") or "").strip()
        if text:
            snippets.append(text[:150])
    return " / ".join(snippets)


def get_sheets_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                print(f"[ERROR] {CREDENTIALS_FILE} not found.")
                sys.exit(1)
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())
    return build("sheets", "v4", credentials=creds)


def get_or_create_tab(service, spreadsheet_id, tab_name):
    sheet = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    existing = [s["properties"]["title"] for s in sheet["sheets"]]

    if tab_name not in existing:
        body = {"requests": [{"addSheet": {"properties": {"title": tab_name}}}]}
        service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body=body).execute()
        print(f"  → Tab creada: '{tab_name}'")
    else:
        service.spreadsheets().values().clear(
            spreadsheetId=spreadsheet_id,
            range=f"'{tab_name}'"
        ).execute()
        print(f"  → Tab limpiada: '{tab_name}'")


def scrape_maps(niche, zone, max_results):
    if not APIFY_TOKEN:
        print("[ERROR] APIFY_API_TOKEN not set in .env")
        sys.exit(1)

    client = ApifyClient(APIFY_TOKEN)
    search_query = f"{niche} en {zone}"
    print(f"  → Buscando: '{search_query}' (max {max_results} resultados)...")

    run = client.actor("compass/crawler-google-places").call(run_input={
        "searchStringsArray": [search_query],
        "maxCrawledPlacesPerSearch": max_results,
        "maxCrawledPlaces": max_results,
        "maxReviews": 3,
        "language": "es",
        "countryCode": "ar",
    })

    items = list(client.dataset(run["defaultDatasetId"]).iterate_items())
    print(f"  → {len(items)} resultados obtenidos")
    if len(items) < max_results:
        print(f"  → (Menos de {max_results}: probablemente no hay más en Maps para esa zona)")
    return items


def flatten_item(item, scraped_date):
    categories = item.get("categories") or []
    return [
        item.get("title", ""),
        categories[0] if categories else "",
        item.get("phone", ""),
        item.get("website", ""),
        item.get("address", ""),
        item.get("totalScore", ""),
        item.get("reviewsCount", ""),
        item.get("url", ""),
        item.get("description", ""),
        get_review_snippets(item),
        detect_opportunity(item),
        scraped_date,
        "",  # Message — filled by generate_messages.py
    ]


def write_to_sheets(service, spreadsheet_id, tab_name, rows):
    values = [HEADERS] + rows
    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"'{tab_name}'!A1",
        valueInputOption="RAW",
        body={"values": values},
    ).execute()
    print(f"  → {len(rows)} leads escritos en '{tab_name}'")


def main():
    parser = argparse.ArgumentParser(description="Scrape Google Maps leads → Google Sheets")
    parser.add_argument("--niche", required=True, help='Rubro, e.g. "dentistas"')
    parser.add_argument("--zone", required=True, help='Zona, e.g. "Palermo, Buenos Aires"')
    parser.add_argument("--max-results", type=int, default=200, help="Máximo de leads (default: 200)")
    args = parser.parse_args()

    if not SHEETS_ID:
        print("[ERROR] GOOGLE_SHEETS_ID not set in .env")
        sys.exit(1)

    tab_name = f"{args.niche} - {args.zone}"
    scraped_date = datetime.now().strftime("%Y-%m-%d %H:%M")

    print(f"\n[search_maps] Niche: {args.niche} | Zone: {args.zone}")

    print("\n[1/3] Scraping Google Maps via Apify...")
    items = scrape_maps(args.niche, args.zone, args.max_results)

    if not items:
        print("[WARN] Sin resultados. Revisá el rubro/zona o los créditos de Apify.")
        sys.exit(0)

    print("\n[2/3] Conectando con Google Sheets...")
    service = get_sheets_service()
    get_or_create_tab(service, SHEETS_ID, tab_name)

    print("\n[3/3] Escribiendo leads...")
    rows = [flatten_item(item, scraped_date) for item in items]
    write_to_sheets(service, SHEETS_ID, tab_name, rows)

    print(f"\n[DONE] {len(rows)} leads en '{tab_name}'")
    print("  → Siguiente: python tools/generate_messages.py --niche ... --zone ...")


if __name__ == "__main__":
    main()
