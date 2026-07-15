"""
Receipt OCR processing using pytesseract.

# tesseract is honestly hit or miss on crumpled receipts but works great on clean ones
# pro tip: if you flatten the receipt and take a photo in good lighting,
# accuracy goes way up. thermal paper receipts that are faded? good luck lol
"""

import re
from datetime import datetime
from pathlib import Path

import pytesseract
from PIL import Image, ImageEnhance, ImageFilter

from .categorizer import categorize_expense


def preprocess_image(image_path: str) -> Image.Image:
    """
    Preprocess the receipt image to improve OCR accuracy.

    We convert to grayscale, bump up contrast, and sharpen.
    This makes a huge difference on phone photos of receipts
    where lighting is uneven or the paper is slightly crumpled.
    """
    img = Image.open(image_path)

    # convert to grayscale - color info doesn't help OCR at all
    img = img.convert("L")

    # increase contrast - makes text pop against the background
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(2.0)

    # sharpen to make edges crisper
    img = img.filter(ImageFilter.SHARPEN)

    # slight threshold to clean up noise
    # 128 is middle gray - anything darker becomes black, lighter becomes white
    img = img.point(lambda x: 0 if x < 128 else 255, "1")

    return img


def extract_text(image_path: str) -> str:
    """
    Run OCR on a receipt image and return the raw text.
    Preprocesses the image first for better accuracy.
    """
    img = preprocess_image(image_path)

    # psm 6 = assume a single uniform block of text
    # works well for receipts which are basically columns of text
    custom_config = r"--oem 3 --psm 6"
    text = pytesseract.image_to_string(img, config=custom_config)

    return text


def parse_total(text: str) -> float | None:
    """
    Try to find the total amount on a receipt.

    Receipts are wildly inconsistent but most have some variation of
    "TOTAL" followed by a dollar amount. We look for common patterns
    and grab the largest amount as a fallback.
    """
    lines = text.upper().split("\n")

    # patterns to look for, in order of priority
    total_patterns = [
        r"GRAND\s*TOTAL\s*[\$:]?\s*([\d]+[.,]\d{2})",
        r"TOTAL\s*DUE\s*[\$:]?\s*([\d]+[.,]\d{2})",
        r"AMOUNT\s*DUE\s*[\$:]?\s*([\d]+[.,]\d{2})",
        r"BALANCE\s*DUE\s*[\$:]?\s*([\d]+[.,]\d{2})",
        r"TOTAL\s*[\$:]?\s*([\d]+[.,]\d{2})",
        r"\$\s*([\d]+[.,]\d{2})",
    ]

    # try each pattern - first match on a "total"-like line wins
    for pattern in total_patterns:
        for line in lines:
            match = re.search(pattern, line)
            if match:
                amount_str = match.group(1).replace(",", ".")
                try:
                    return float(amount_str)
                except ValueError:
                    continue

    # fallback: find all dollar amounts and return the largest one
    # (the total is usually the biggest number on a receipt)
    all_amounts = re.findall(r"([\d]+[.,]\d{2})", text)
    if all_amounts:
        amounts = []
        for a in all_amounts:
            try:
                amounts.append(float(a.replace(",", ".")))
            except ValueError:
                continue
        if amounts:
            return max(amounts)

    return None


def parse_vendor(text: str) -> str | None:
    """
    Try to extract the vendor/store name from a receipt.

    Usually it's in the first 1-3 lines of the receipt,
    often in all caps or larger font (which tesseract picks up fine).
    We skip lines that look like addresses or phone numbers.
    """
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    for line in lines[:5]:  # check first 5 lines
        # skip lines that look like addresses, phone numbers, or dates
        if re.search(r"\d{3}[-.)]\d{3}[-.)]\d{4}", line):
            continue
        if re.search(r"\d+\s+(st|nd|rd|th|ave|blvd|dr|ln|rd|way)", line, re.IGNORECASE):
            continue
        if re.search(r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}", line):
            continue
        # skip very short lines (probably garbage OCR) or very long ones (probably address)
        if len(line) < 3 or len(line) > 40:
            continue
        # skip lines that are mostly numbers
        if sum(c.isdigit() for c in line) > len(line) * 0.5:
            continue

        # this is probably the vendor name
        return line.strip()

    return None


def parse_date(text: str) -> str | None:
    """
    Try to find a date on the receipt.

    Receipts use all sorts of date formats so we check a bunch of them.
    Returns ISO format (YYYY-MM-DD) for consistency.
    """
    # common date patterns on receipts
    date_patterns = [
        # MM/DD/YYYY or MM-DD-YYYY
        (r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", "%m/%d/%Y"),
        # MM/DD/YY or MM-DD-YY
        (r"(\d{1,2})[/-](\d{1,2})[/-](\d{2})\b", "%m/%d/%y"),
        # YYYY-MM-DD (iso format, some modern POS systems use this)
        (r"(\d{4})-(\d{2})-(\d{2})", "%Y-%m-%d"),
        # Month DD, YYYY
        (r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+(\d{1,2}),?\s+(\d{4})", None),
    ]

    for pattern, fmt in date_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                if fmt:
                    date_str = match.group(0)
                    # normalize separators
                    date_str = date_str.replace("-", "/")
                    parsed = datetime.strptime(date_str, fmt.replace("-", "/"))
                    return parsed.strftime("%Y-%m-%d")
                else:
                    # handle "Month DD, YYYY" format
                    month_str = match.group(1)
                    day = int(match.group(2))
                    year = int(match.group(3))
                    month_map = {
                        "jan": 1, "feb": 2, "mar": 3, "apr": 4,
                        "may": 5, "jun": 6, "jul": 7, "aug": 8,
                        "sep": 9, "oct": 10, "nov": 11, "dec": 12,
                    }
                    month = month_map.get(month_str[:3].lower())
                    if month:
                        return f"{year:04d}-{month:02d}-{day:02d}"
            except (ValueError, KeyError):
                continue

    return None


def parse_line_items(text: str) -> list[dict]:
    """
    Try to parse individual line items from the receipt.

    This is the hardest part of receipt OCR honestly.
    Line items usually follow a pattern like:
        ITEM NAME           $X.XX
    or  ITEM NAME    QTY x PRICE    $X.XX

    We do our best but this is where crumpled receipts really fall apart.
    """
    items = []
    lines = text.split("\n")

    # pattern: some text followed by a price at the end of the line
    item_pattern = re.compile(r"^(.+?)\s+\$?([\d]+[.,]\d{2})\s*$")

    # words that indicate this line is NOT an item (it's a subtotal/tax/etc)
    skip_words = [
        "total", "subtotal", "sub total", "tax", "tip", "change",
        "cash", "credit", "debit", "visa", "mastercard", "amex",
        "balance", "due", "paid", "tender",
    ]

    for line in lines:
        line = line.strip()
        if not line:
            continue

        match = item_pattern.match(line)
        if match:
            description = match.group(1).strip()
            amount_str = match.group(2).replace(",", ".")

            # skip if it looks like a total/payment line
            if any(word in description.lower() for word in skip_words):
                continue

            # skip if description is too short (probably OCR garbage)
            if len(description) < 2:
                continue

            try:
                amount = float(amount_str)
                # sanity check - individual items usually aren't over $500
                if 0.01 <= amount <= 500:
                    items.append({
                        "description": description,
                        "amount": amount,
                    })
            except ValueError:
                continue

    return items


def process_receipt(image_path: str) -> dict:
    """
    Full receipt processing pipeline:
    1. Preprocess image
    2. OCR to text
    3. Parse out structured data
    4. Auto-categorize

    Returns a dict with all the extracted info.
    Even if some fields can't be parsed, we return what we can.
    """
    # run OCR
    raw_text = extract_text(image_path)

    # parse all the things
    total = parse_total(raw_text)
    vendor = parse_vendor(raw_text)
    date = parse_date(raw_text)
    line_items = parse_line_items(raw_text)

    # auto-categorize based on vendor name and raw text
    # vendor is more reliable but we use full text as fallback
    category_text = vendor if vendor else raw_text
    category = categorize_expense(category_text)

    # if we couldn't find a total but have line items, sum them up
    if total is None and line_items:
        total = sum(item["amount"] for item in line_items)

    # if we couldn't parse a date, use today
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")

    return {
        "amount": total,
        "vendor": vendor,
        "date": date,
        "category": category,
        "line_items": line_items,
        "raw_text": raw_text,
    }
