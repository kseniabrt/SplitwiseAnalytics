"""Central configuration: paths, category taxonomy, keyword rules, AI settings."""
from __future__ import annotations

import os
from pathlib import Path

# --------------------------------------------------------------------------- paths
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
SAMPLE_DATA_FILE = ROOT_DIR / "sample_data" / "sample_export.csv"
OUTPUT_DIR = Path(os.environ.get("SPLITWISE_ANALYTICS_OUTPUT", ROOT_DIR / "output"))
CATEGORY_MEMORY_FILE = "category_memory.json"   # inside OUTPUT_DIR
CUSTOM_CATEGORIES_FILE = "custom_categories.json"  # inside OUTPUT_DIR

# --------------------------------------------------------------------------- AI
# Model used for categorization. Override with the env var SPLITWISE_AI_MODEL,
# e.g. SPLITWISE_AI_MODEL=claude-haiku-5-5 for a cheaper/faster run.
AI_MODEL = os.environ.get("SPLITWISE_AI_MODEL", "claude-opus-5-5")
AI_EFFORT = os.environ.get("SPLITWISE_AI_EFFORT", "low")
AI_BATCH_SIZE = 50          # unique descriptions per request (names only!)
AI_MAX_TOKENS = 16000

# Gemini (Google) - free tier. Key: GEMINI_API_KEY (https://aistudio.google.com/apikey).
# SPLITWISE_AI_PROVIDER=claude|gemini picks the default provider in the AI dialog.
GEMINI_MODEL = os.environ.get("SPLITWISE_GEMINI_MODEL", "gemini-helium")
GEMINI_MAX_RETRIES = 3        # retries on 429 (free-tier rate limit)
GEMINI_RETRY_SECONDS = 15     # first wait; doubles each retry

# API keys pasted in the AI dialog live only in memory and are forgotten after
# this many minutes without use (also on "Forget key" and when the app stops).
SESSION_KEY_MINUTES = int(os.environ.get("SPLITWISE_SESSION_KEY_MINUTES", 30))

# --------------------------------------------------------------------------- taxonomy
# Category -> list of sub-categories. "" means "no sub-category".
# The first block is the initial set from requirements.md; the second block are
# suggested additions so common items (pharmacy, clothing, parking...) are not
# all dumped into "Other". Edit freely.
UNCATEGORIZED = "Other"

DEFAULT_CATEGORIES: dict[str, list[str]] = {
    # --- initial (requirements.md)
    "Groceries": [""],
    "Home": ["Rent", "Bills", "Other", "Streaming", "Internet", "Music"],
    "Car": ["Maintenance", "Fuel", "Parking"],  # Parking = suggested addition
    "Restaurants": [""],
    "Vacations": [""],
    # --- suggested additions
    "Health": ["Pharmacy", "Medical"],
    "Shopping": ["Clothing", "Sports", "Online"],
    "Transport": ["Public Transport", "Taxi"],
    "Gifts": [""],
    "Leisure": [""],
    UNCATEGORIZED: [""],
}

# --------------------------------------------------------------------------- offline rules
# Keyword rules used when no AI is available (and as a first guess).
# (category, sub_category, canonical_item or None, [keywords...])
# Keywords are matched case-insensitively as substrings of the description
# (keywords of <= 3 letters as whole words only). If nothing matches, a fuzzy
# pass tolerates small typos ("חצי יינן" -> "חצי חינם") with LOW confidence.
# canonical_item=None -> the cleaned description itself becomes the item.
KEYWORD_RULES: list[tuple[str, str, str | None, list[str]]] = [
    # Groceries - chains
    ("Groceries", "", "Shufersal", ["שופרסל", "shufersal"]),
    ("Groceries", "", "Yochananof", ["יוחננוף", "yochananof", "yoch"]),
    ("Groceries", "", "Rami Levy", ["רמי לוי", "rami levy"]),
    ("Groceries", "", "Hatzi Hinam", ["חצי חינם", "1/2 חינם", "hatzi hinam", "1/2 free"]),
    ("Groceries", "", "Nitzat HaDuvdevan", ["ניצת הדובדבן", "ניצת", "nitzat", "nizat"]),
    ("Groceries", "", "Keshet Teamim", ["קשת טעמים", "keshet teamim"]),
    ("Groceries", "", "Eretz Hashaked", ["ארץ השקד", "השקד"]),
    ("Groceries", "", "Nespresso", ["נספרסו", "nespresso"]),
    ("Groceries", "", "Stop Market", ["סטופמרקט", "סטופ מרקט", "סטופ", "stopmarket", "stop market", "stop mrt", "stop"]),
    ("Groceries", "", "Victory", ["ויקטורי", "victory"]),
    ("Groceries", "", "Osher Ad", ["אושר עד", "osher ad"]),
    ("Groceries", "", "Tiv Taam", ["טיב טעם", "tiv taam"]),
    ("Groceries", "", "Supermarket", ["סופרמרקט", "סופר", "super", "קניות"]),
    ("Groceries", "", None, ["חלב", "ביצים", "לחם", "פירות", "ירקות", "milk", "eggs", "bread", "fruit",
                             "vegetables", "תמרים", "גבינה", "מאפייה", "bakery", "נוטלה", "מכולת",
                             "יוגורט", "פיצוחים", "אבוקדו", "ענבים", "שום", "dates", "שוקולד"]),
    # Home
    ("Home", "Rent", "Rent", ["שכירות", "שכר דירה", "rent"]),
    ("Home", "Bills", "Electricity", ["חשמל", "electricity", "electric"]),
    ("Home", "Bills", "Water", ["חשבון מים", "מים", "water bill"]),
    ("Home", "Bills", "Gas", ["חשבון גז", "גז", "gas bill"]),
    ("Home", "Bills", "Arnona", ["ארנונה", "arnona"]),
    ("Home", "Bills", "Building Committee", ["ועד בית", "vaad"]),
    ("Home", "Internet", "Internet", ["אינטרנט", "internet", "בזק", "bezeq", "partner", "פרטנר", "hot ", "הוט"]),
    ("Home", "Streaming", None, ["netflix", "נטפליקס", "disney", "יס ", "yes+", "hbo", "prime video", "apple tv"]),
    ("Home", "Music", "Spotify", ["spotify", "ספוטיפיי"]),
    ("Home", "Other", "Home Center", ["הום סנטר", "home center"]),
    ("Home", "Other", "IKEA", ["איקאה", "ikea"]),
    ("Home", "Other", "Max Stock", ["מקס סטוק", "max stock"]),
    ("Home", "Other", "Cook & Bake", ["קוק&בייק", "קוק אנד בייק", "קוק בייק", "cook and bake", "cook&bake", "cook & bake"]),
    ("Home", "Other", None, ["סבון", "soap", "ניקיון", "cleaning", "נייר טואלט", "ace", "אייס"]),
    # Car
    ("Car", "Fuel", "Fuel", ["דלק", "delek", "fuel", "סונול", "sonol", "פז", "paz", "ten ", "דור אלון"]),
    ("Car", "Maintenance", None, ["מוסך", "garage", "טסט", "צמיגים", "tires", "car wash", "שטיפה"]),
    ("Car", "Parking", "Parking", ["חניה", "חנייה", "parking", "פנגו", "pango"]),
    # Restaurants / cafes
    ("Restaurants", "", "Aroma", ["ארומה", "aroma"]),
    ("Restaurants", "", "Shake", ["שייק", "shake"]),
    ("Restaurants", "", "Transit", ["טרנזיט", "transit"]),
    ("Restaurants", "", "Roladin", ["רולדין", "roladin"]),
    ("Restaurants", "", "Benedict", ["בנדיקט", "benedict"]),
    ("Restaurants", "", "Bruno", ["ברונו", "bruno"]),
    ("Restaurants", "", "Greco", ["גרקו", "greco"]),
    ("Restaurants", "", "Giraffe", ["ג׳ירף", "ג'ירף", "giraffe"]),
    ("Restaurants", "", None, ["מסעדה", "restaurant", "פיצה", "pizza", "סושי", "sushi", "המבורגר", "burger",
                               "קפה", "cafe", "coffee", "פטיסרי", "patisserie", "petisserie", "ארקפה", "dinner",
                               "ארוחת", "lunch", "גלידה", "glida", "ice cream", "שווארמה", "פלאפל", "wolt", "וולט"]),
    # Vacations
    ("Vacations", "", None, ["טיסה", "flight", "מלון", "hotel", "airbnb", "booking", "חופשה", "vacation", "צימר"]),
    # Health
    ("Health", "Pharmacy", "Super-Pharm", ["סופרפארם", "סופר פארם", "super pharm", "superpharm"]),
    ("Health", "Pharmacy", "Be Pharm", ["בי פארם", "be pharm"]),
    ("Health", "Medical", None, ["רופא", "doctor", "מרפאה", "clinic", "תרופות", "dentist", "רופא שיניים"]),
    # Shopping
    ("Shopping", "Sports", "Decathlon", ["דקטלון", "decathlon"]),
    ("Shopping", "Clothing", None, ["אמריקן איגל", "american eagle", "h&m", "zara", "זארה", "קסטרו", "castro",
                                    "נעליים", "נעלי", "shoes", "pants", "מכנסיים", "חולצה", "shirt", "דלתא", "delta"]),
    ("Shopping", "Online", "AliExpress", ["alixprs", "aliexpress", "עליאקספרס", "אלי אקספרס", "ali express"]),
    ("Shopping", "Online", "Amazon", ["amazon", "אמזון"]),
    # Transport
    ("Transport", "Public Transport", None, ["רכבת", "train", "אוטובוס", "bus", "רב קו", "rav kav"]),
    ("Transport", "Taxi", None, ["מונית", "taxi", "gett", "uber"]),
    # Leisure
    ("Leisure", "", None, ["סרט", "movie", "cinema", "קולנוע", "הצגה", "theater", "concert", "הופעה"]),
    # Gifts
    ("Gifts", "", None, ["מתנה", "gift", "present"]),
]

# Fuzzy matching: minimum similarity (0..1) and minimum keyword length.
FUZZY_MIN_RATIO = 0.75
FUZZY_MIN_KEYWORD_LEN = 6

# Splitwise category for settle-up rows (they move money, they are not spending).
SPLITWISE_PAYMENT_CATEGORY = "Payment"
