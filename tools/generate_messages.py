"""
generate_messages.py — Step 2 of the Lead Generation Pipeline

Reads leads from a Google Sheets tab and generates a personalized cold message
for each lead using Claude. Writes messages back to the 'Message' column.

Sender info (name, role, offer, tone) is read from .env — configure once, use always.

Usage:
    python tools/generate_messages.py --niche "dentistas" --zone "Palermo, Buenos Aires"
    python tools/generate_messages.py --niche "plomeros" --zone "CABA" --force

Optional .env vars (override the defaults):
    SENDER_NAME   — your name        (default: "Valentín")
    SENDER_ROLE   — your role        (default: "diseñador web freelance")
    SENDER_OFFER  — what you offer   (default: "sitios web modernos y posicionamiento en Google")
    SENDER_TONE   — message tone     (default: "casual y directo, sin ser informal en exceso")
    SENDER_EXAMPLE_MSG — example message that worked well (optional)
"""

import argparse
import os
import sys
import time

import anthropic
from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

load_dotenv()

ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY")
SHEETS_ID = os.getenv("GOOGLE_SHEETS_ID")
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"

# Sender defaults — override in .env
SENDER_NAME = os.getenv("SENDER_NAME", "Valentín")
SENDER_ROLE = os.getenv("SENDER_ROLE", "diseñador web freelance")
SENDER_OFFER = os.getenv("SENDER_OFFER", "sitios web modernos y posicionamiento en Google para negocios locales")
SENDER_TONE = os.getenv("SENDER_TONE", "casual y directo, como hablando con un conocido, sin ser informal en exceso")
SENDER_EXAMPLE_MSG = os.getenv("SENDER_EXAMPLE_MSG", "")

# Column indices (0-based) — must match HEADERS in search_maps.py
COL_NAME = 0
COL_CATEGORY = 1
COL_WEBSITE = 3
COL_RATING = 5
COL_REVIEWS = 6
COL_DESCRIPTION = 8
COL_SNIPPETS = 9
COL_OPPORTUNITY = 10
COL_MESSAGE = 12  # column M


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


def read_tab(service, spreadsheet_id, tab_name):
    result = service.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=f"'{tab_name}'"
    ).execute()
    rows = result.get("values", [])
    if not rows:
        print(f"[ERROR] Tab '{tab_name}' vacía o no encontrada.")
        sys.exit(1)
    return rows  # rows[0] = headers, rows[1:] = data


def build_system_prompt():
    example_block = (
        f"\nEjemplo de mensaje que funcionó bien:\n\"{SENDER_EXAMPLE_MSG}\"\n"
        if SENDER_EXAMPLE_MSG else ""
    )
    return (
        f"Sos {SENDER_NAME}, {SENDER_ROLE}.\n"
        f"Ofrecés: {SENDER_OFFER}.\n"
        f"Tono: {SENDER_TONE}.{example_block}\n\n"
        "Tu tarea es escribir un mensaje de apertura personalizado para un negocio local.\n"
        "El mensaje tiene que:\n"
        "- Sonar como que viene de una persona real, no de una empresa\n"
        "- Mencionar algo específico del negocio (su nombre, lo que hacen, sus reseñas, o una observación concreta)\n"
        "- Conectar esa observación con lo que ofrecés, de forma natural\n"
        "- Ser corto: máximo 3 oraciones\n"
        "- No usar emojis, no empezar con 'Hola [nombre],' genérico, no usar frases de relleno\n"
        "- Terminar con una invitación suave a conversar, no con una venta dura"
    )


def build_prompt(row):
    def safe(idx):
        return row[idx] if idx < len(row) else ""

    name = safe(COL_NAME) or "este negocio"
    category = safe(COL_CATEGORY)
    website = safe(COL_WEBSITE)
    rating = safe(COL_RATING)
    reviews = safe(COL_REVIEWS)
    description = safe(COL_DESCRIPTION)
    snippets = safe(COL_SNIPPETS)
    opportunity = safe(COL_OPPORTUNITY)

    parts = [
        f"Negocio: {name}",
        f"Categoría: {category or 'no especificada'}",
        f"Rating: {rating}/5 con {reviews} reseñas",
        f"Tiene sitio web: {'sí → ' + website if website else 'no'}",
    ]
    if description:
        parts.append(f"Descripción en Maps: {description[:200]}")
    if snippets:
        parts.append(f"Lo que dicen sus clientes: {snippets[:300]}")
    if opportunity and opportunity != "perfil completo":
        parts.append(f"Señales detectadas: {opportunity}")

    return "\n".join(parts) + "\n\nEscribí el mensaje."


def generate_message(client, row):
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=250,
        system=build_system_prompt(),
        messages=[{"role": "user", "content": build_prompt(row)}],
    )
    return response.content[0].text.strip()


def write_messages(service, spreadsheet_id, tab_name, updates):
    col_letter = chr(ord("A") + COL_MESSAGE)
    data = [
        {"range": f"'{tab_name}'!{col_letter}{row_idx}", "values": [[msg]]}
        for row_idx, msg in updates
    ]
    service.spreadsheets().values().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"valueInputOption": "RAW", "data": data},
    ).execute()


def main():
    parser = argparse.ArgumentParser(description="Genera mensajes personalizados para leads en Google Sheets")
    parser.add_argument("--niche", required=True, help='Rubro, e.g. "dentistas"')
    parser.add_argument("--zone", required=True, help='Zona, e.g. "Palermo, Buenos Aires"')
    parser.add_argument("--force", action="store_true", help="Sobreescribir mensajes existentes (default: skip)")
    args = parser.parse_args()

    if not ANTHROPIC_KEY:
        print("[ERROR] ANTHROPIC_API_KEY not set in .env")
        sys.exit(1)
    if not SHEETS_ID:
        print("[ERROR] GOOGLE_SHEETS_ID not set in .env")
        sys.exit(1)

    tab_name = f"{args.niche} - {args.zone}"

    print(f"\n[generate_messages] Niche: {args.niche} | Zone: {args.zone}")
    print(f"  → Sender: {SENDER_NAME} ({SENDER_ROLE})")

    print("\n[1/3] Leyendo leads desde Google Sheets...")
    service = get_sheets_service()
    rows = read_tab(service, SHEETS_ID, tab_name)
    data_rows = rows[1:]  # skip header
    print(f"  → {len(data_rows)} leads encontrados")

    print("\n[2/3] Generando mensajes con Claude...")
    ai_client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
    updates = []
    skipped_msg = 0
    skipped_rating = 0

    for i, row in enumerate(data_rows):
        sheet_row_idx = i + 2  # 1-based + header

        # Skip low-rated businesses
        opportunity = row[COL_OPPORTUNITY] if len(row) > COL_OPPORTUNITY else ""
        if "rating bajo" in opportunity:
            skipped_rating += 1
            continue

        existing_message = row[COL_MESSAGE] if len(row) > COL_MESSAGE else ""
        if existing_message and not args.force:
            skipped_msg += 1
            continue

        name = row[COL_NAME] if len(row) > COL_NAME else f"fila {i+1}"
        try:
            message = generate_message(ai_client, row)
            updates.append((sheet_row_idx, message))
            print(f"  [{len(updates)}] {name[:45]}")
            time.sleep(0.3)
        except Exception as e:
            print(f"  [WARN] fila {sheet_row_idx} ({name}): {e}")

    if skipped_rating:
        print(f"  → {skipped_rating} leads descartados por rating bajo")
    if skipped_msg:
        print(f"  → {skipped_msg} leads salteados (ya tienen mensaje — usá --force para sobreescribir)")

    if not updates:
        print("\n[DONE] No hay mensajes nuevos para escribir.")
        return

    print(f"\n[3/3] Escribiendo {len(updates)} mensajes en la Sheet...")
    write_messages(service, SHEETS_ID, tab_name, updates)

    col_letter = chr(ord("A") + COL_MESSAGE)
    print(f"\n[DONE] {len(updates)} mensajes escritos en '{tab_name}', columna {col_letter}")


if __name__ == "__main__":
    main()
