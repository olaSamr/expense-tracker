# Expense Tracker with Receipt OCR

Photograph receipts, the app extracts the total/vendor/date via OCR, auto-categorizes, and tracks your spending with beautiful charts.

## Features

- **Receipt OCR**: Snap a photo or upload a receipt image - Tesseract extracts the total, vendor, date, and line items
- **Auto-categorization**: Keywords in vendor names automatically sort expenses into food, transport, shopping, bills, entertainment
- **Manual entry**: Quick form for adding expenses when you don't have a receipt
- **Dashboard**: Monthly spending donut chart, spending trends over time, budget vs actual
- **Budget tracking**: Set monthly limits per category, visual warnings at 80% and 100%
- **Export**: Download all your data as CSV
- **Dark theme**: Easy on the eyes, colorful category indicators
- **Mobile-first**: Feels like a native app with bottom navigation

## Tech Stack

- **Frontend**: Vanilla HTML/CSS/JS with Chart.js for visualizations
- **Backend**: Python FastAPI
- **OCR**: Tesseract (via pytesseract)
- **Database**: SQLite (perfect for personal use)
- **Image processing**: Pillow

## Setup

### Prerequisites

1. Python 3.9+
2. Tesseract OCR installed on your system:
   ```bash
   # macOS
   brew install tesseract

   # Ubuntu/Debian
   sudo apt-get install tesseract-ocr

   # Windows - download installer from https://github.com/UB-Mannheim/tesseract/wiki
   ```

### Install & Run

```bash
# install python dependencies
pip install -r requirements.txt

# run the server
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Then open http://localhost:8000 in your browser (or on your phone if on the same network).

## Project Structure

```
expense-tracker/
├── backend/
│   ├── main.py           # FastAPI app, routes, static file serving
│   ├── database.py       # SQLite schema and queries
│   ├── ocr.py            # Tesseract OCR + receipt parsing
│   └── categorizer.py    # Keyword-based expense categorization
├── frontend/
│   ├── index.html        # Single page app shell
│   ├── styles.css        # Dark theme, mobile-first responsive
│   └── app.js            # Charts, navigation, API calls
├── requirements.txt
└── README.md
```

## How OCR Works

1. You upload/photograph a receipt
2. Pillow preprocesses the image (grayscale, contrast enhancement)
3. Tesseract extracts all text from the image
4. Custom parser looks for patterns:
   - **Total**: searches for "total", "amount due", "grand total" near dollar amounts
   - **Vendor**: usually the first non-empty line(s) at the top
   - **Date**: regex matching common date formats
   - **Line items**: lines with descriptions followed by prices
5. Categorizer matches vendor/item keywords to spending categories

> Tesseract is honestly hit or miss on crumpled receipts but works great on clean ones. For best results, flatten the receipt and make sure there's good lighting.

## Categories & Colors

| Category | Color | Keywords |
|----------|-------|----------|
| Food | #4CAF50 | grocery, restaurant, cafe, starbucks, mcdonalds... |
| Transport | #2196F3 | uber, lyft, gas, parking, metro, airline... |
| Shopping | #FF9800 | amazon, walmart, target, clothing, mall... |
| Bills | #9C27B0 | electric, water, internet, phone, rent... |
| Entertainment | #E91E63 | netflix, spotify, cinema, concert, gaming... |
| Other | #607D8B | everything else |

## Tips

- For best OCR results, photograph receipts on a flat dark surface with good lighting
- The manual entry form is great for quick logging when you don't have a receipt handy
- Set budgets early in the month and check the dashboard regularly
- Export CSV monthly for your records or tax prep
