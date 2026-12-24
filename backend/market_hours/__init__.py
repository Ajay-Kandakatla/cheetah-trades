"""Market open / close reminder pushes.

Two pings per weekday:
  - 09:15 ET — "Market opens in 15 min" (regular session opens 09:30)
  - 15:45 ET — "Market closes in 15 min" (regular session closes 16:00)

Holiday-aware: full-closure days (NYSE holiday calendar) are skipped.
Half days (13:00 ET close, ``supply_demand.timeframes.HALF_DAYS``, read
through ``market_hours.session_hours``) still get the open ping; the 15:45
close ping stays silent after their 13:00 close, and ``close-early``
(``fire_early_close_reminder``) is the half-day close ping at 12:45 —
whether its cron line is installed is his call (2026-12-24).

See reminder.py for the dispatcher; cron entries live in
backend/crontab. Push kind: ``market_hours_reminder`` — separately
toggleable on /notifications.
"""
from .reminder import fire_open_reminder, fire_close_reminder, is_market_day

__all__ = ["fire_open_reminder", "fire_close_reminder", "is_market_day"]
