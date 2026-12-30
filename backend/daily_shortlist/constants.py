"""Daily Shortlist: the switches, the groups, the limits and the words. Read at call time as `C.NAME`."""
from __future__ import annotations

SERVE_ON = True            # False -> GET answers state `off` and the page draws nothing
WRITES_ON = False          # HIS CALL 2
COLL, VERSION = "daily_shortlist_reports", 1
API_PATH = "/chart-maps/daily-shortlist"
REPORT_PATH = API_PATH + "/report"
TITLE = "Daily Shortlist"
BODY_MAX, RAW_MAX, TEXT_MAX, ROWS_MAX = 65536, 20000, 280, 60   # transport limits, not rules: over one = refused, never cut
HISTORY_LIST_MAX = 60      # what desk/api.py:47 lists; the true total is served
SECTIONS = (("luk", "Luk", (("luk_watch", "Watch"), ("luk_buy", "Buy"), ("luk_short", "Short"))),
            ("gajjala", "Gajjala", (("gajjala_watch", "Watch"), ("gajjala_aplus", "A+"))),
            ("antonacci", "Antonacci", (("antonacci_strict", "Strict"), ("antonacci_legacy", "Legacy"))),
            ("minervini", "Minervini", (("minervini_short_term", "Short Term"),)),
            ("runners", "Previous runners", (("previous_runners", None),)))
GROUP_KEYS = tuple(k for _s, _t, gs in SECTIONS for k, _l in gs)     # nine

WORDS = {"none": "none", "not_stated": "not mentioned, says the sender", "chart": "Chart", "history": "Earlier reports",
         "latest": "Show the latest", "raw": "Report as sent", "data_time": "data time", "data_time_missing": "data time not stated",
         "received": "received", "as_of": "as of", "trigger": "trigger", "stop": "stop", "target": "target",
         "info": "The report as it was sent. The app does not scan for it, add to it or rank it."}

EMPTY_TEXT = "No report stored yet."
WRITES_OFF_TEXT = " Saving is off."
OLD_TEXT = "Not today's report."
NOT_FOUND_TEXT = "That report is not stored."
ERROR_TEXT = "The report could not be read."
OFF_TEXT = "Saving is off. Nothing was saved."

NOTHING_SAVED = " Nothing was saved."
NOT_JSON_TEXT = "A report is sent as JSON." + NOTHING_SAVED
TOO_BIG_TEXT = "This report is too long." + NOTHING_SAVED
NOT_AN_OBJECT_TEXT = "This report could not be read as a JSON object." + NOTHING_SAVED
STORED_TEXT = "The report is stored."
ALREADY_TEXT = "This report is stored already." + NOTHING_SAVED
CONFLICT_TEXT = "A different report has this time. Nothing was changed."
UNCONFIRMED_TEXT = "The store did not confirm this. The same report can be sent again: it is never stored twice."
