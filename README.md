# Lead Generator

Automated lead generation pipeline for local businesses. Scrapes Google Maps, detects sales opportunities, and generates personalized cold outreach messages using Claude AI — all exported directly to Google Sheets.

---

## How it works

```
Google Maps (Apify)  →  Opportunity Detection  →  Claude AI  →  Google Sheets
```

**Step 1 — Scrape:** Searches Google Maps for a niche + location and pulls business data: name, phone, website, rating, reviews, description, and review snippets. Automatically flags each lead with signals like "no website", "amateur platform (Wix/Blogspot)", "few reviews", or "incomplete Maps profile".

**Step 2 — Message:** For each lead, Claude writes a short, personalized cold message using the business's specific context — what they do, how customers describe them, and what opportunities exist.

Everything lands in a Google Sheet tab, ready to copy-paste or automate further.

---

## Stack

| Layer | Tool |
|-------|------|
| Scraping | [Apify — Google Maps Scraper](https://apify.com/compass/crawler-google-places) |
| AI Messaging | [Claude Sonnet (Anthropic)](https://www.anthropic.com) |
| Output | Google Sheets API |

---

## Setup

### 1. Clone and install dependencies

```bash
git clone https://github.com/valen2202/lead-generator.git
cd lead-generator
pip install -r requirements.txt
```

### 2. Configure `.env`

```bash
cp .env.example .env
```

Fill in your keys:

```env
APIFY_API_TOKEN=...          # apify.com → Settings → Integrations
ANTHROPIC_API_KEY=...        # console.anthropic.com → API Keys
GOOGLE_SHEETS_ID=...         # from the Sheet URL: /spreadsheets/d/{ID}/edit

SENDER_NAME=Your Name
SENDER_ROLE=your role
SENDER_OFFER=what you offer
SENDER_TONE=casual y directo
```

### 3. Set up Google Sheets access

1. [Google Cloud Console](https://console.cloud.google.com) → New project → Enable **Google Sheets API**
2. Create a **Service Account** → download JSON key → save as `credentials.json` in project root
3. Share your Google Sheet with the service account email (Editor access)

---

## Usage

```bash
# Step 1 — Scrape Google Maps
python tools/search_maps.py --niche "dentistas" --zone "Palermo, Buenos Aires"

# Step 2 — Generate personalized messages
python tools/generate_messages.py --niche "dentistas" --zone "Palermo, Buenos Aires"
```

**Options:**

| Flag | Description |
|------|-------------|
| `--max-results N` | Max leads to fetch (default: 200) |
| `--force` | Overwrite existing messages |

---

## Output

A Google Sheets tab named `{niche} - {zone}` with:

| Column | Description |
|--------|-------------|
| Name, Category, Phone | Basic contact info |
| Website, Address | Location and web presence |
| Rating, Reviews | Google Maps score |
| Maps URL | Direct link to the business |
| Description | Business description from Maps |
| Review Snippets | Up to 3 customer review excerpts |
| Opportunity | Detected signals (no website, low reviews, etc.) |
| Scraped Date | Timestamp |
| Message | AI-generated personalized outreach |

---

## Project structure

```
tools/
  search_maps.py          # Step 1: scrape + opportunity detection
  generate_messages.py    # Step 2: AI message generation
workflows/
  search_leads.md         # Full SOP with edge cases and setup guide
pipeline.ipynb            # Interactive notebook (same logic, no CLI)
.env.example              # Config template
requirements.txt
```

---

## Roadmap

- [ ] `tools/enrich_website.py` — extract contact emails from lead websites
- [ ] `tools/send_outreach.py` — send via Gmail API or WhatsApp Business
- [ ] Status tracking columns: Contacted / Replied / Closed
