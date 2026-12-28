# Common Watch — Long Term preview (draft)
Ajay: “I need our Watch list to be better also add explosive growth and long term stocks also in to it”.

The third subview is `/chart-maps?tab=gajjala_watch&cw=long_term`. Intraday remains the default. Both new expandable sections are owner-only via the unchanged Common Watch gate.

* Explosive Growth reads the existing stored board; the first five unique names preserve its sales-growth order. Weekly date and warnings are from the source. No board timestamp means no data, older than seven days is stale.
* Long Term reads the existing owner board's weekly top lists and Pankaj at-zone strip; one name per category per pass in the board's category order, with rank/selection evidence. This is a display ordering, not a cross-category rank. The current completed weekly session is expected; a saved-only board is not current evidence. All categories, changes and saved names remain on the original tab.
* Five cards maximum per source including Rows. Each has a direct ticker analysis link and a chart-context link to SEPA (no new chart API). No top picks, trades, entry or exit plans, scans, writes, alerts, data providers, cron or permissions changed. No research pin ingestion. Neither source contributes an additional setup/confluence badge to other strategies.
* Existing stored readers refresh at most once per 15-minute bucket through the existing single-flight cache. No expensive weekly rebuild.

Draft for review, not deployment authorization.
