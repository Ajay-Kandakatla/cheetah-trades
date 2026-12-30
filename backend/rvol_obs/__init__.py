"""Relative-volume observations on BNF, Oversold and Explosive Growth (2026-12-30). Display only.

Ajay 2026-12-30: "show current RVOL, prior session RVOL and delta, threshold cross and turnover, with reversal vs selling
context" · "include ALL current Explosive Growth board stocks" · "Missing/insufficient data = unavailable, not zero" ·
"Alerts are observation only, not order signals".

  constants  switches and names (the switch ships "off")
  engine     one daily frame -> one read (pure; the number IS chart_maps.bnf_dip.prep's `volx`)
  read       a stored frame -> a read with its words
  sources    the finds (never a fetch)
  serve      attach(board, payload): the `rvol` block beside the rows

Nothing here pushes, gates, sizes, orders, or changes a row of the boards it reads.
"""
