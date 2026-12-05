"""All model ids, thresholds, tolerances, paths and timeouts (REQ-51; SPEC §1.1).

No other module may define these values.
"""

from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# --- Ingest and preprocessing (REQ-01, REQ-04) ---
IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"})
MAX_LONG_EDGE = 2576
# Part of the OCR cache key and the cache records: bump it when the preprocessing code changes.
PREPROCESS_VERSION = "pp1"
CROP_DARK_DELTA = 60  # grey levels below the median that count as dark (spike C0, Rev-33)
CROP_MIN_DARK_FRACTION = 0.005
CROP_MARGIN_FRACTION = 0.02
CROP_EDGE_IGNORE_FRACTION = 0.01

# --- OCR (REQ-07) ---
OCR_MIN_LINE_SCORE = 0.50
OCR_THREADS = 6  # onnxruntime intra-op threads (spike C0, Rev-36)

# --- Models and backends (REQ-11, REQ-12, REQ-14, REQ-15) ---
PRIMARY_BACKEND = "claude-code"
CLAUDE_MODEL = "sonnet"
SECOND_BACKEND = "gemini"
GEMINI_MODEL = "gemini-3.5-flash-lite"  # spike C0, SPEC Rev-35
PARALLELISM = 2
CLAUDE_TIMEOUT_S = 180
GEMINI_TIMEOUT_S = 60
GEMINI_RETRY_MAX_WAIT_S = 30

# --- Paths (REQ-17, REQ-42–REQ-49) ---
CACHE_DIR = PROJECT_ROOT / "cache"
SAMPLES_DIR = PROJECT_ROOT / "data" / "receipts"
GOLDEN_DIR = PROJECT_ROOT / "eval" / "golden"
SYNTHETIC_DIR = PROJECT_ROOT / "eval" / "synthetic"
EVAL_REPORT_DIR = PROJECT_ROOT / "docs" / "eval"  # committed; out/ is ignored (Rev-68)
EVAL_LIVE_DIR = PROJECT_ROOT / "out" / "eval-live"  # `eval --live` run folders; ignored (Rev-70)

# --- Arithmetic and plausibility tolerances (SPEC §6) ---
AMOUNT_TOLERANCE = Decimal("0.01")
LINE_TOLERANCE = Decimal("0.01")
ROUNDING_MAX = Decimal("0.05")
TAX_TOLERANCE = Decimal("0.02")
ALLOWED_TAX_RATES = frozenset({Decimal("0"), Decimal("6")})  # percent
AGREE_AMOUNT_TOLERANCE = Decimal("0.00")

# --- Text matching (SPEC §6.2, §6.5, §9.2) ---
GROUND_TEXT_MIN_RATIO = 0.80
VENDOR_MATCH_MIN_RATIO = 0.80
# Tokens dropped after punctuation removal ("(M)" becomes "M"); parenthesised text
# containing a digit (registration numbers) is dropped by the normalisation rule itself.
VENDOR_STOPWORDS = frozenset({"SDN", "BHD", "BERHAD", "M"})

# --- Currency and dates (SPEC §5.4, §6.4) ---
# "$" does not say which dollar, so it is kept as printed rather than given an ISO code (Rev-57).
CURRENCY_MARKERS = {"RM": "MYR", "MYR": "MYR", "$": "$"}
# Tax codes that may trail a printed amount, matched exactly (Rev-55). A code made of letters is
# only recognised after two decimals, so a misread digit is not taken for a code (Rev-59).
TAX_CODE_SUFFIXES = frozenset({"*", "S", "Z", "SR", "ZR", "E", "T"})
# A tax-summary rate printed without a percentage but with this code is 0 % (Rev-56).
ZERO_RATE_CODE = "ZR"
# Units that may trail a printed quantity, matched case-insensitively.
QUANTITY_UNITS = frozenset(
    {"KG", "G", "L", "ML", "PC", "PCS", "EA", "UNIT", "UNITS", "PKT", "NOS", "BOX"}
)
# Matched only when printed in uppercase or after a space (a lowercase l looks like the digit 1).
LITRE_UNITS = frozenset({"L", "ML"})
DATE_ORDER = "DMY"
FUTURE_DATE_SLACK_DAYS = 1

# --- Evaluation figures and synthetic images (REQ-45, REQ-48) ---
WILSON_Z = 1.959963984540054  # two-sided 95 %
SYNTHETIC_SEED = 20261205
SYNTHETIC_SIZE = (800, 1100)  # width, height of blank.png and noise.png

# --- Evaluation targets (REQ-44, REQ-47) ---
HIGH_MIN_PRECISION = 1.0
MAX_CLEAN_FALSE_FLAGS = 1
PLANTED_MIN_DETECTION = {
    "P1": 1.0,  # detected
    "P2": 1.0,  # detected
    "P3": 1.0,  # detected
    "P4": 1.0,  # detected
    "P5": 1.0,  # flagged
}
