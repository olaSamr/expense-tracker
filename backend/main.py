"""
Expense Tracker API - FastAPI backend with receipt OCR.

# the idea here is simple: take a photo of your receipt, upload it,
# and the app extracts the amount/vendor/date automatically.
# you can also add expenses manually if you don't have a receipt.
# sqlite is perfect for a personal expense tracker - no need for postgres here
"""

import csv
import io
import os
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .database import get_connection, init_db, dict_from_row, CATEGORIES
from .ocr import process_receipt
from .categorizer import categorize_expense, get_all_categories

# --- App setup ---

app = FastAPI(
    title="Expense Tracker",
    description="Personal expense tracker with receipt OCR",
    version="1.0.0",
)

# CORS - allow everything for local dev
# in production you'd lock this down obviously
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# where uploaded receipt images go
UPLOAD_DIR = Path(__file__).parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

# frontend static files - served from sibling directory
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"


# --- Pydantic models for request/response ---

class ExpenseCreate(BaseModel):
    amount: float
    vendor: str | None = None
    category: str = "other"
    date: str | None = None  # YYYY-MM-DD format
    notes: str | None = None


class BudgetCreate(BaseModel):
    category: str
    monthly_limit: float


# --- Startup ---

@app.on_event("startup")
def startup():
    """Initialize database tables on first run."""
    init_db()
    print("Expense tracker API ready to go")


# --- Receipt OCR endpoint ---

@app.post("/api/receipts/upload")
async def upload_receipt(file: UploadFile = File(...)):
    """
    Upload a receipt image, OCR it, and save the expense.

    # tesseract is honestly hit or miss on crumpled receipts but works great on clean ones
    # for best results: flatten the receipt, good lighting, steady hands
    """
    # validate file type
    allowed_types = ["image/jpeg", "image/png", "image/tiff", "image/bmp", "image/webp"]
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"File type {file.content_type} not supported. Use JPEG, PNG, TIFF, BMP, or WebP.",
        )

    # save the uploaded file with a unique name so we don't overwrite anything
    file_ext = Path(file.filename).suffix or ".jpg"
    unique_filename = f"{uuid.uuid4().hex}{file_ext}"
    file_path = UPLOAD_DIR / unique_filename

    contents = await file.read()
    with open(file_path, "wb") as f:
        f.write(contents)

    # run OCR and parse the receipt
    try:
        result = process_receipt(str(file_path))
    except Exception as e:
        # OCR can fail for various reasons - bad image, tesseract not installed, etc
        raise HTTPException(
            status_code=422,
            detail=f"Could not process receipt: {str(e)}. Make sure tesseract is installed.",
        )

    # save to database
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO expenses (amount, vendor, category, date, notes, receipt_image_path)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                result["amount"] or 0.0,
                result["vendor"],
                result["category"],
                result["date"],
                f"OCR extracted text:\n{result['raw_text'][:500]}",
                str(file_path),
            ),
        )
        expense_id = cursor.lastrowid

        # save line items if we found any
        for item in result.get("line_items", []):
            cursor.execute(
                "INSERT INTO line_items (expense_id, description, amount) VALUES (?, ?, ?)",
                (expense_id, item["description"], item["amount"]),
            )

        conn.commit()
    finally:
        conn.close()

    return {
        "id": expense_id,
        "amount": result["amount"],
        "vendor": result["vendor"],
        "date": result["date"],
        "category": result["category"],
        "line_items": result["line_items"],
        "receipt_image": unique_filename,
        "message": "Receipt processed successfully",
    }


# --- Expense CRUD endpoints ---

@app.get("/api/expenses")
def list_expenses(
    month: int | None = Query(None, ge=1, le=12),
    year: int | None = Query(None, ge=2000, le=2100),
    category: str | None = Query(None),
):
    """
    List all expenses with optional filters.
    You can filter by month, year, category, or any combination.
    """
    conn = get_connection()
    query = "SELECT * FROM expenses WHERE 1=1"
    params = []

    if month is not None:
        # sqlite date is stored as YYYY-MM-DD text, so we can use substr
        query += " AND CAST(substr(date, 6, 2) AS INTEGER) = ?"
        params.append(month)

    if year is not None:
        query += " AND CAST(substr(date, 1, 4) AS INTEGER) = ?"
        params.append(year)

    if category is not None:
        if category not in CATEGORIES:
            raise HTTPException(status_code=400, detail=f"Invalid category. Must be one of: {CATEGORIES}")
        query += " AND category = ?"
        params.append(category)

    query += " ORDER BY date DESC, created_at DESC"

    cursor = conn.execute(query, params)
    expenses = [dict_from_row(row) for row in cursor.fetchall()]

    # also fetch line items for each expense
    for expense in expenses:
        items_cursor = conn.execute(
            "SELECT * FROM line_items WHERE expense_id = ?", (expense["id"],)
        )
        expense["line_items"] = [dict_from_row(row) for row in items_cursor.fetchall()]

    conn.close()
    return {"expenses": expenses, "count": len(expenses)}


@app.post("/api/expenses")
def create_expense(expense: ExpenseCreate):
    """
    Manually add an expense (when you don't have a receipt to scan).
    Auto-categorizes based on vendor name if category isn't specified.
    """
    # validate category
    if expense.category not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Invalid category. Must be one of: {CATEGORIES}")

    # use today's date if none provided
    date = expense.date or datetime.now().strftime("%Y-%m-%d")

    # auto-categorize if vendor is provided and category is default
    category = expense.category
    if category == "other" and expense.vendor:
        auto_cat = categorize_expense(expense.vendor)
        if auto_cat != "other":
            category = auto_cat

    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO expenses (amount, vendor, category, date, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (expense.amount, expense.vendor, category, date, expense.notes),
        )
        conn.commit()
        expense_id = cursor.lastrowid
    finally:
        conn.close()

    return {
        "id": expense_id,
        "amount": expense.amount,
        "vendor": expense.vendor,
        "category": category,
        "date": date,
        "notes": expense.notes,
        "message": "Expense added successfully",
    }


@app.delete("/api/expenses/{expense_id}")
def delete_expense(expense_id: int):
    """Delete an expense by ID. Also removes associated line items (cascade)."""
    conn = get_connection()

    # check it exists first
    cursor = conn.execute("SELECT id, receipt_image_path FROM expenses WHERE id = ?", (expense_id,))
    row = cursor.fetchone()
    if row is None:
        conn.close()
        raise HTTPException(status_code=404, detail="Expense not found")

    # delete the receipt image file if it exists
    if row["receipt_image_path"]:
        try:
            os.remove(row["receipt_image_path"])
        except OSError:
            pass  # file might already be gone, that's fine

    # delete from db (line_items cascade automatically)
    conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    conn.commit()
    conn.close()

    return {"message": f"Expense {expense_id} deleted"}


# --- Dashboard endpoints ---

@app.get("/api/dashboard/summary")
def get_summary(
    month: int | None = Query(None, ge=1, le=12),
    year: int | None = Query(None, ge=2000, le=2100),
):
    """
    Monthly spending summary - total spent, breakdown by category, budget status.
    Defaults to current month/year if not specified.
    """
    # default to current month
    now = datetime.now()
    target_month = month or now.month
    target_year = year or now.year

    conn = get_connection()

    # total spent this month
    cursor = conn.execute(
        """
        SELECT COALESCE(SUM(amount), 0) as total
        FROM expenses
        WHERE CAST(substr(date, 6, 2) AS INTEGER) = ?
        AND CAST(substr(date, 1, 4) AS INTEGER) = ?
        """,
        (target_month, target_year),
    )
    total_spent = cursor.fetchone()["total"]

    # breakdown by category
    cursor = conn.execute(
        """
        SELECT category, COALESCE(SUM(amount), 0) as total, COUNT(*) as count
        FROM expenses
        WHERE CAST(substr(date, 6, 2) AS INTEGER) = ?
        AND CAST(substr(date, 1, 4) AS INTEGER) = ?
        GROUP BY category
        ORDER BY total DESC
        """,
        (target_month, target_year),
    )
    by_category = [dict_from_row(row) for row in cursor.fetchall()]

    # budget status - compare spending to limits
    cursor = conn.execute("SELECT * FROM budgets")
    budgets = {row["category"]: row["monthly_limit"] for row in cursor.fetchall()}

    budget_status = []
    for cat_data in by_category:
        cat = cat_data["category"]
        spent = cat_data["total"]
        limit = budgets.get(cat)
        status = {
            "category": cat,
            "spent": spent,
            "limit": limit,
            "remaining": (limit - spent) if limit else None,
            "over_budget": (spent > limit) if limit else False,
            "percentage": round((spent / limit) * 100, 1) if limit else None,
        }
        budget_status.append(status)

    conn.close()

    return {
        "month": target_month,
        "year": target_year,
        "total_spent": round(total_spent, 2),
        "by_category": by_category,
        "budget_status": budget_status,
        "expense_count": sum(c["count"] for c in by_category),
    }


@app.get("/api/dashboard/trends")
def get_trends(months: int = Query(6, ge=1, le=24)):
    """
    Spending trends over time - for building charts on the frontend.
    Returns monthly totals for the last N months, broken down by category.
    """
    conn = get_connection()

    # get monthly totals grouped by category for the last N months
    cursor = conn.execute(
        """
        SELECT
            substr(date, 1, 7) as month,
            category,
            COALESCE(SUM(amount), 0) as total,
            COUNT(*) as count
        FROM expenses
        WHERE date >= date('now', ? || ' months')
        GROUP BY substr(date, 1, 7), category
        ORDER BY month ASC, category
        """,
        (f"-{months}",),
    )
    raw_data = [dict_from_row(row) for row in cursor.fetchall()]

    # also get overall monthly totals (all categories combined)
    cursor = conn.execute(
        """
        SELECT
            substr(date, 1, 7) as month,
            COALESCE(SUM(amount), 0) as total,
            COUNT(*) as count
        FROM expenses
        WHERE date >= date('now', ? || ' months')
        GROUP BY substr(date, 1, 7)
        ORDER BY month ASC
        """,
        (f"-{months}",),
    )
    monthly_totals = [dict_from_row(row) for row in cursor.fetchall()]

    conn.close()

    return {
        "months_back": months,
        "by_category": raw_data,
        "monthly_totals": monthly_totals,
    }


# --- Budget endpoints ---

@app.get("/api/budgets")
def get_budgets():
    """Get all budget limits."""
    conn = get_connection()
    cursor = conn.execute("SELECT * FROM budgets ORDER BY category")
    budgets = [dict_from_row(row) for row in cursor.fetchall()]
    conn.close()
    return {"budgets": budgets}


@app.post("/api/budgets")
def set_budget(budget: BudgetCreate):
    """
    Set or update a monthly budget limit for a category.
    If a budget already exists for this category, it gets updated.
    """
    if budget.category not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Invalid category. Must be one of: {CATEGORIES}")

    if budget.monthly_limit <= 0:
        raise HTTPException(status_code=400, detail="Monthly limit must be positive")

    conn = get_connection()

    # upsert - insert or update if category already has a budget
    conn.execute(
        """
        INSERT INTO budgets (category, monthly_limit)
        VALUES (?, ?)
        ON CONFLICT(category) DO UPDATE SET monthly_limit = excluded.monthly_limit
        """,
        (budget.category, budget.monthly_limit),
    )
    conn.commit()
    conn.close()

    return {
        "category": budget.category,
        "monthly_limit": budget.monthly_limit,
        "message": f"Budget for {budget.category} set to ${budget.monthly_limit:.2f}/month",
    }


@app.delete("/api/budgets/{category}")
def delete_budget(category: str):
    """Delete a budget limit for a category. Spending data stays, just the limit goes away."""
    if category not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Invalid category. Must be one of: {CATEGORIES}")

    conn = get_connection()
    cursor = conn.execute("DELETE FROM budgets WHERE category = ?", (category,))
    conn.commit()

    if cursor.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=404, detail=f"No budget set for {category}")

    conn.close()
    return {"message": f"Budget for {category} removed"}


# --- Export endpoint ---

@app.get("/api/export/csv")
def export_csv(
    month: int | None = Query(None, ge=1, le=12),
    year: int | None = Query(None, ge=2000, le=2100),
):
    """
    Export expenses as a CSV file.
    Supports the same month/year filters as the list endpoint.
    Handy for importing into spreadsheets or doing your own analysis.
    """
    conn = get_connection()
    query = "SELECT id, amount, vendor, category, date, notes, created_at FROM expenses WHERE 1=1"
    params = []

    if month is not None:
        query += " AND CAST(substr(date, 6, 2) AS INTEGER) = ?"
        params.append(month)

    if year is not None:
        query += " AND CAST(substr(date, 1, 4) AS INTEGER) = ?"
        params.append(year)

    query += " ORDER BY date DESC"

    cursor = conn.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    # write CSV to a string buffer
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Amount", "Vendor", "Category", "Date", "Notes", "Created At"])

    for row in rows:
        writer.writerow([
            row["id"],
            row["amount"],
            row["vendor"] or "",
            row["category"],
            row["date"],
            row["notes"] or "",
            row["created_at"],
        ])

    output.seek(0)

    # generate a nice filename
    if month and year:
        filename = f"expenses_{year}-{month:02d}.csv"
    elif year:
        filename = f"expenses_{year}.csv"
    else:
        filename = "expenses_all.csv"

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# --- Static file serving ---
# mount the frontend directory so the API server also serves the UI
# this is nice for single-server deployment - no need for nginx or anything

if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
