# Workflow: Search Leads (Google Maps → Sheets + AI Messages)

## Objective
Given a niche and a geographic zone, scrape Google Maps for businesses and write
enriched lead data to Google Sheets. Then generate a personalized cold message
per lead using Claude AI, written back to the same Sheet.

---

## Prerequisites

### 1. API Keys and sender info in `.env`
Copy `.env.example` to `.env` and fill in your values:
```
APIFY_API_TOKEN=...       # apify.com → Settings → Integrations → API tokens
ANTHROPIC_API_KEY=...     # console.anthropic.com → API Keys
GOOGLE_SHEETS_ID=...      # From the Sheet URL: /spreadsheets/d/{ID}/edit

SENDER_NAME=Valentín
SENDER_ROLE=diseñador web freelance
SENDER_OFFER=sitios web modernos y posicionamiento en Google
SENDER_TONE=casual y directo, como hablando con un conocido
```

### 2. Google Sheets credentials (`credentials.json`)
1. Go to Google Cloud Console → Create a project
2. Enable **Google Sheets API**
3. Create a **Service Account** → download the JSON key → save as `credentials.json` in project root
4. Copy the service account email (e.g. `bot@project.iam.gserviceaccount.com`)
5. Open your Google Sheet → Share → paste the service account email with **Editor** access

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

---

## Step 1 — Scrape Google Maps

```bash
python tools/search_maps.py --niche "dentistas" --zone "Palermo, Buenos Aires"
```

**Optional flags:**
- `--max-results 100` — limit results (default: 200)

**What it does:**
1. Calls Apify actor `compass/crawler-google-places` with `"{niche} en {zone}"`
2. Waits for the run to complete and fetches all results
3. Creates (or overwrites) a tab named `{niche} - {zone}` in your Google Sheet
4. Detects opportunities per lead: no website, amateur platform (Wix/Blogspot), low rating, few reviews, incomplete Maps profile, few photos
5. Extracts up to 3 review snippets per lead for richer message context

**Output columns:**
| Name | Category | Phone | Website | Address | Rating | Reviews | Maps URL | Description | Review Snippets | Opportunity | Scraped Date | Message |

---

## Step 2 — Generate Personalized Messages

```bash
python tools/generate_messages.py --niche "dentistas" --zone "Palermo, Buenos Aires"
```

**Optional flags:**
- `--force` — overwrite existing messages (default: skip rows that already have a message)

**What it does:**
1. Reads the Sheet tab for that niche+zone
2. Skips leads with "rating bajo" in the Opportunity column (not worth contacting)
3. For each lead without a message, calls Claude (`claude-sonnet-4-6`) using sender info from `.env`
4. Prompt includes: business name, category, website status, rating, reviews, description, review snippets, and detected opportunities
5. Writes messages back to the Message column in bulk

**Message style (configurable via .env):**
- Short: max 3 sentences
- Mentions something specific about the business
- Casual and direct, not corporate
- No emojis, no filler phrases, soft CTA

---

## Edge Cases

| Situation | What happens |
|-----------|-------------|
| No Apify credits | Run fails with Apify error → check account at apify.com |
| 0 results from Maps | Script exits with a warning — try broader niche or zone |
| Results < max-results | Normal for small areas — Maps simply has fewer listings |
| Tab already exists | Overwritten with fresh data (Message column reset to empty) |
| Message already exists | `generate_messages.py` skips that row (use `--force` to overwrite) |
| Lead has low rating | Automatically skipped during message generation |
| credentials.json missing | Clear error with setup instructions |
| Sheet not shared with service account | Google API 403 error → re-share the Sheet |

---

## Roadmap

- **Phase 2** — `tools/enrich_website.py`: visit each lead's website, extract contact email → new column
- **Phase 3** — `tools/send_outreach.py`: send via Gmail API or WhatsApp Business API
- **Phase 4** — Status tracking: add columns Contacted / Replied / Closed and track pipeline in Sheet
- **Variant** — Job search: swap Apify Maps actor for LinkedIn/Indeed scraper, adjust objective prompt
