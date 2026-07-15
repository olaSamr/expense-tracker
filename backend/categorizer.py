"""
Keyword-based auto-categorization for expenses.

# honestly this is surprisingly effective for personal use -
# most of us shop at the same places over and over so keyword matching
# catches like 90% of transactions without needing any ML
"""

# category -> keywords mapping
# lowercase everything for matching, obviously
CATEGORY_KEYWORDS = {
    "food": [
        "grocery", "groceries", "restaurant", "cafe", "coffee",
        "pizza", "burger", "starbucks", "mcdonalds", "mcdonald's",
        "subway", "chipotle", "wendys", "wendy's", "taco bell",
        "dunkin", "panera", "chick-fil-a", "popeyes",
        "whole foods", "trader joe's", "trader joes", "kroger",
        "safeway", "publix", "aldi", "costco food", "bakery",
        "deli", "sushi", "thai", "chinese food", "indian food",
        "doordash", "grubhub", "uber eats", "ubereats",
        "instacart", "fresh direct", "blue apron",
        "smoothie", "juice", "diner", "buffet", "brunch",
    ],
    "transport": [
        "uber", "lyft", "gas", "fuel", "shell", "chevron", "bp",
        "exxon", "mobil", "parking", "metro", "bus", "transit",
        "airline", "flight", "delta", "united", "southwest",
        "american airlines", "jetblue", "spirit", "frontier",
        "amtrak", "train", "taxi", "cab", "toll", "turnpike",
        "ez pass", "ezpass", "car wash", "oil change", "tire",
        "auto repair", "mechanic", "registration", "dmv",
    ],
    "shopping": [
        "amazon", "walmart", "target", "mall", "clothing",
        "nike", "adidas", "zara", "h&m", "old navy", "gap",
        "nordstrom", "macy's", "macys", "tj maxx", "marshalls",
        "ross", "best buy", "apple store", "ikea", "home depot",
        "lowes", "lowe's", "bed bath", "wayfair", "etsy",
        "ebay", "wish", "shein", "costco", "sam's club",
        "bath & body", "sephora", "ulta", "cvs", "walgreens",
    ],
    "bills": [
        "electric", "electricity", "water", "internet", "wifi",
        "phone", "mobile", "t-mobile", "verizon", "at&t", "att",
        "sprint", "comcast", "xfinity", "spectrum", "cox",
        "insurance", "rent", "mortgage", "hoa", "utility",
        "gas bill", "sewage", "trash", "waste management",
        "student loan", "loan payment", "credit card payment",
        "subscription", "membership",
    ],
    "entertainment": [
        "netflix", "spotify", "hulu", "disney+", "disney plus",
        "hbo", "apple tv", "youtube premium", "amazon prime",
        "cinema", "theater", "theatre", "movie", "concert",
        "tickets", "ticketmaster", "stubhub", "live nation",
        "bowling", "arcade", "amusement", "theme park",
        "museum", "zoo", "aquarium", "escape room",
        "bar", "pub", "brewery", "club", "nightclub",
        "steam", "playstation", "xbox", "nintendo", "gaming",
    ],
}


def categorize_expense(text: str) -> str:
    """
    Categorize an expense based on keyword matching against vendor/description text.

    Returns the best matching category, or "other" if nothing matches.
    We check all categories and pick the one with the most keyword hits,
    which handles cases where a vendor might match multiple categories.
    """
    if not text:
        return "other"

    text_lower = text.lower()

    # count matches per category - more matches = higher confidence
    scores = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword in text_lower)
        if score > 0:
            scores[category] = score

    if not scores:
        return "other"

    # return the category with the highest score
    # in case of tie, whatever dict ordering gives us is fine for personal use
    return max(scores, key=scores.get)


def get_all_categories() -> list[str]:
    """Return all valid category names including 'other'."""
    return list(CATEGORY_KEYWORDS.keys()) + ["other"]
