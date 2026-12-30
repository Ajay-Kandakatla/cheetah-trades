"""Every switch, number and word of the Daily Gainers list. Read at CALL time (`C.NAME`). Window sizes that belong to another
engine are read there by name, never typed here. Docs docs/common_watch/daily_gainers_2026_12_29.md."""

# switches
SERVE_ON = True                 # kill switch: False -> both routes answer {"state": "off"}
NIGHTLY_ON = False              # HIS CALL 1
GROUPED_ON = False              # HIS CALL 2: whole-market source, two provider calls a night
MIN_COVERAGE_SHARE = None       # HIS CALL 3: closed / both. None = no minimum; any gap is shown as thin coverage

# his numbers
TOP_N, MIN_CLOSE, MIN_DOLLAR_VOL = 30, 1.0, 5_000_000.0

# transport
COLL, VERSION = "daily_gainers_cohorts", 1
API_PATH = "/chart-maps/daily-gainers"
CHART_PATH = API_PATH + "/chart/{symbol}"
TITLE = "Daily Gainers · previous session"
FRAMES = (("5m", "5min"), ("1m", "1min"), ("15m", "15min"))     # 5-min first = the Watch List's default
FRAME_LABELS = {"5m": "5-min", "1m": "1-min", "15m": "15-min", "1D": "Daily"}
OTC_EXCHANGES = ("OTC Link",)
LISTED_EXCHANGES = ("XNAS", "XNYS", "XASE", "ARCX", "BATS")
LEVERED_CATEGORY_PREFIXES = ("Trading--Leveraged", "Trading--Inverse")
SOURCE_CACHE, SOURCE_GROUPED = "price_cache", "grouped_daily"

# bar states: only the first two are ever ranked
CLOSED, FINAL = "closed", "final"
BEFORE_CLOSE, UNCONFIRMED, BAD = "before_close", "unconfirmed", "bad"
RANKED_STATES = (CLOSED, FINAL)
GROUP_KEYS = ("not_final", "split_held", "no_session_bar")      # served in this order, always all three

# words
CHIP_EXCHANGE = "Exchange not on file"
CHIP_SPLIT = "Split not checked"
CHIP_LEVERAGE = "Leverage unknown"
METHOD_DAILY = ("Estimated from daily bars: each day's volume is spread evenly over that day's high-low range and counted as "
                "buy on an up day, sell on a down day. Not actual buys and sells.")
METHOD_INTRADAY = ("Estimated from {n}-minute bars: each bar's volume is spread evenly over that bar's high-low range and "
                   "counted as buy when the bar rose, sell when it fell. Not actual buys and sells.")
