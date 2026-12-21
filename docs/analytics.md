# Dashboard figures

Every figure is calculated from the database when the page loads. Demo and live data are never
combined. A figure with nothing to measure shows "–", not zero.

| Figure | How it is calculated |
|---|---|
| CSAT score | Share of ratings that are 4 or 5 out of 5, on tickets resolved in the period |
| AI resolution rate | Share of tickets resolved in the period that AI resolved |
| Avg. response time | Mean time from a ticket opening to its first reply, for tickets opened in the period |
| Open backlog | Tickets not resolved right now, whatever the period |
| Topics | Tickets opened in the period, by category |
| Agent vs. AI | For tickets opened in the period: share resolved, mean first reply, share of good ratings |

The arrow compares with the period of the same length just before. It is hidden when either period
has fewer than 20 measurements, because the change would be mostly chance.

A mean is pulled up by a few slow replies, so the typical customer waits less than the average.

## Customer health score

From 0 to 1,000: ten times the weighted average of three percentages.

| Part | Weight |
|---|---|
| Good ratings (the CSAT score) | 50% |
| Tickets whose sentiment is not negative | 30% |
| Tickets never escalated | 20% |

700 and over is "Good", 500 to 699 is "Needs attention", and below 500 is "At risk". The weights
and limits are our own choice, not an industry standard.

Escalation risk counts open tickets that are negative, urgent or already escalated.

## Who sees what

Everyone who signs in can see the dashboard. Only managers and admins see results of named agents;
the server does not send the names to anyone else.
