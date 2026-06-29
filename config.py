"""Configuration: credentials, risk parameters, and the stock universe to scan."""
import os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("UPSTOX_API_KEY", "")
API_SECRET = os.getenv("UPSTOX_API_SECRET", "")
REDIRECT_URI = os.getenv("UPSTOX_REDIRECT_URI", "https://127.0.0.1:5000/callback")
ACCESS_TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN", "")

# --- Anthropic (skill chatbot) ---
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# --- App login ---
APP_USERNAME   = os.getenv("APP_USERNAME", "admin")
APP_PASSWORD   = os.getenv("APP_PASSWORD", "swingbot123")
APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "dev-secret-change-in-prod")

# --- Zoya Finance (halal screening) ---
ZOYA_API_KEY = os.getenv("ZOYA_API_KEY", "")          # e.g. sandbox-xxxx or live-xxxx
_is_sandbox = ZOYA_API_KEY.startswith("sandbox-")
ZOYA_API_URL = (
    "https://sandbox-api.zoya.finance/graphql" if _is_sandbox
    else "https://api.zoya.finance/graphql"
)
ZOYA_IS_SANDBOX = _is_sandbox  # True → data is randomised, not real

# --- Risk / trade-management settings (used to build entry, stop and targets) ---
ATR_STOP_MULTIPLIER = 1.5     # stop-loss distance = 1.5 x ATR below entry
TARGET1_RR = 1.5              # first target at 1.5x the risk
TARGET2_RR = 3.0             # second target at 3x the risk
MAX_HOLD_DAYS = 10           # time-based exit for a swing trade
MIN_CONFLUENCE = 2           # only show stocks where at least this many strategies agree
RISK_PER_TRADE_PCT = 1.0     # suggest position size risking this % of capital per trade

# --- Data settings ---
CANDLE_LOOKBACK_DAYS = 400   # how much daily history to pull (enough for 200 EMA + 52wk high)

# --- The universe of stocks to scan (NSE trading symbols). ---
# Empty list = scan every NSE EQ instrument from the Upstox instrument master.
# Add symbols here to restrict the scan to a custom subset.
UNIVERSE: list = []

# --- Predefined index universes (as of June 2025; updated quarterly by NSE) ---
NIFTY_50 = [
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK",
    "BAJAJ-AUTO", "BAJFINANCE", "BAJAJFINSV", "BEL", "BPCL",
    "BHARTIARTL", "BRITANNIA", "CIPLA", "COALINDIA", "DRREDDY",
    "EICHERMOT", "GRASIM", "HCLTECH", "HDFCBANK", "HDFCLIFE",
    "HEROMOTOCO", "HINDALCO", "HINDUNILVR", "ICICIBANK", "INDUSINDBK",
    "INFY", "ITC", "JSWSTEEL", "KOTAKBANK", "LT",
    "M&M", "MARUTI", "NESTLEIND", "NTPC", "ONGC",
    "POWERGRID", "RELIANCE", "SBILIFE", "SBIN", "SHRIRAMFIN",
    "SUNPHARMA", "TATAMOTORS", "TATASTEEL", "TCS", "TCSQ",
    "TECHM", "TITAN", "TRENT", "ULTRACEMCO", "WIPRO",
]

NIFTY_NEXT_50 = [
    "ABB", "ADANIENSOL", "ADANIPPower", "AMBUJACEM", "ATGL",
    "BANKBARODA", "BERGEPAINT", "BOSCHLTD", "CANBK", "CHOLAFIN",
    "COLPAL", "DLF", "DMART", "GAIL", "GODREJCP",
    "GODREJPROP", "HAVELLS", "INDHOTEL", "INDUSTOWER", "JINDALSTEL",
    "JIOFIN", "LICI", "LODHA", "LTIM", "LTTS",
    "LUPIN", "MARICO", "MAXHEALTH", "MUTHOOTFIN", "NAUKRI",
    "NHPC", "OBEROIRLTY", "OFSS", "PAGEIND", "PAYTM",
    "PFC", "PIDILITIND", "PIIND", "PNB", "RECLTD",
    "SIEMENS", "TATACONSUM", "TATAPOWER", "TORNTPHARM", "TORNTPOWER",
    "TVSMOTOR", "UNIONBANK", "VBL", "VEDL", "ZOMATO",
]

NIFTY_MIDCAP_100 = [
    "AARTIIND", "ABCAPITAL", "ABFRL", "AUROPHARMA", "BALKRISIND",
    "BANDHANBNK", "BATAINDIA", "BIOCON", "BLUESTARCO", "CESC",
    "CGPOWER", "CROMPTON", "CUMMINSIND", "DEEPAKNTR", "DIXON",
    "ESCORTS", "FEDERALBNK", "GMRAIRPORT", "GNFC", "GODREJIND",
    "HFCL", "IDFCFIRSTB", "INDIAMART", "INDIANB", "IOB",
    "IRCTC", "IREDA", "JKCEMENT", "JUBLFOOD", "KALYANKJIL",
    "KANSAINER", "KPITTECH", "LALPATHLAB", "LICHSGFIN", "MANAPPURAM",
    "MAPMYINDIA", "MGL", "MFSL", "MOTHERSON", "MPHASIS",
    "MRF", "NATIONALUM", "NBCC", "NCC", "NMDC",
    "NYKAA", "OIL", "PATANJALI", "PERSISTENT", "PETRONET",
    "PHOENIXLTD", "POONAWALLA", "PRESTIGE", "PVRINOX", "RAMCOCEM",
    "SAIL", "SHYAMMETL", "SJVN", "SKFINDIA", "SONACOMS",
    "SOLARINDS", "STARHEALTH", "SUPREMEIND", "SUZLON", "SYNGENE",
    "TATACOMM", "TATACHEM", "TATAELXSI", "TIINDIA", "TIMKEN",
    "TRIDENT", "UBL", "UCOBANK", "UNITDSPR", "VGUARD",
    "VOLTAS", "WHIRLPOOL", "WIPRO", "YESBANK", "ZEEL",
    "ZYDUSLIFE", "ENDURANCE", "EMCURE", "EXIDEIND", "FLUOROCHEM",
    "FORTIS", "GLENMARK", "GRINDWELL", "HSCL", "HINDPETRO",
    "INDIGO", "INTELLECT", "IOC", "JBCHEPHARM", "JSWENERGY",
    "KIMS", "KNRCON", "KRBL", "LAURUSLABS", "LDCGAS",
]

NIFTY_SMALLCAP_100 = [
    "AIAENG", "AJANTPHARM", "ALKEM", "AMBER", "ANANTRAJ",
    "APLAPOLLO", "APTUS", "ASAHIINDIA", "ASTRAL", "ATUL",
    "AVANTIFEED", "BALAMINES", "BASF", "BCG", "BSOFT",
    "CAMPUS", "CANFINHOME", "CARTRADE", "CDSL", "CERA",
    "CLEAN", "CRAFTSMAN", "CYIENT", "DATAPATTNS", "DBREALTY",
    "DCMSHRIRAM", "DEEPAKFERT", "DELTACORP", "DHANI", "DHANUKA",
    "DOLLAR", "EIDPARRY", "ELGIEQUIP", "EMAMILTD", "EPL",
    "FINEORG", "FORCEMOT", "GESHIP", "GHCL", "GICRE",
    "GODREJAGRO", "GRANULES", "GREENPANEL", "GRSE", "GSFC",
    "GUJGASLTD", "HAL", "HAPPSTMNDS", "HEIDELBERG", "HERITGFOOD",
    "HMT", "HONASA", "IGPL", "INDIACEM", "INDIGOPNTS",
    "INOXWIND", "IPCALAB", "JAMNAAUTO", "JKPAPER", "JKTYRE",
    "JMFINANCIL", "JTEKTINDIA", "KAJARIACER", "KALPATPOWR", "KFINTECH",
    "KIRLOSENG", "KPIL", "MAHABANK", "MAHINDCIE", "MANN",
    "MASTECH", "MEDPLUS", "METROBRAND", "MMTC", "MSTCLTD",
    "NAVINFLUOR", "NESCO", "NETWORK18", "NIACL", "NIITLTD",
    "NOCIL", "NUVOCO", "OLECTRA", "ORIENTELEC", "PATELENG",
    "PDSL", "PGHL", "PNBHOUSING", "POLICYBZR", "POLYMED",
    "PTCIL", "RAILTEL", "RAINBOW", "RBLBANK", "REDINGTON",
    "ROUTE", "SAFARI", "SAPPHIRE", "SCHAEFFLER", "SUVENPHAR",
]

INDEX_PRESETS = {
    "nifty50":    {"label": "Nifty 50",        "symbols": NIFTY_50},
    "nifty100":   {"label": "Nifty 100",        "symbols": NIFTY_50 + NIFTY_NEXT_50},
    "midcap100":  {"label": "Midcap 100",       "symbols": NIFTY_MIDCAP_100},
    "smallcap100":{"label": "Smallcap 100",     "symbols": NIFTY_SMALLCAP_100},
    "largecap":   {"label": "Large Cap (N100)", "symbols": NIFTY_50 + NIFTY_NEXT_50},
    "midsmall":   {"label": "Mid + Small",      "symbols": NIFTY_MIDCAP_100 + NIFTY_SMALLCAP_100},
}
