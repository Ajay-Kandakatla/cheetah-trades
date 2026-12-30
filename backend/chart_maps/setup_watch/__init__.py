"""🔔 The setup watch (2026-12-30) — a record of what the 🥇 Luk and 🚩 Gajjala engines already decided on a 5-minute pass:
an opening range forming, the engine's confirmed A+, a break seen too late, a window that ended, a potential of
another setup, a name new on a list.

Ajay via Dot 2026-12-30: "Implement a separately qualified event-driven ORH observation/notification route using fresh
completed bars and real current quote, distinct initial forming vs confirmed A+ vs expired/triggered earlier".

It lives outside both strategy packages and holds NO detector: every level, stop, cap and A+ is read from the engines'
stored docs. constants.py is its own switch (ships off: nothing is read, written or sent); classify.py, compose.py and
transitions.py are pure; store.py is the only module that names its collection; sources.py reads the stored docs;
run.py records (and, in "notify" only, sends one confirmed state through the existing sender); view.py serves the Luk
tab's draft list. No orders, no provider call, no socket. Tested over 19 sessions: nothing shown to pay.
"""
