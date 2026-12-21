# Dashboard figures

Every figure is calculated from the database when the page loads. Demo and live data are never
combined; the switch at the top of each page chooses which to show. Until you choose, you see live
data if there is any, and otherwise demo data. A figure with nothing to measure shows "–", not zero.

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

## Sentiment

Shares of positive and negative tickets count only tickets that have been assessed. Tickets not yet
assessed are counted separately, never as neutral. AI assesses a ticket when its customer uses the
chatbot, or when an agent asks for a category suggestion.

A customer is at risk when they have an open ticket that is negative, urgent or escalated. Up to ten
are listed: first by escalated tickets, then urgent, then negative ones.

## Approvals

The Approvals page shows what became of requests made in the period.

| Figure | How it is calculated |
|---|---|
| Approved | Share of decided requests that were approved. Waiting and expired ones do not count |
| Typical time to decide | Median time from request to decision |
| Refunded | Refunds the order system reported as done. Simulated, test and real refunds are shown separately |

A refund that failed, or whose result is unclear, is never counted as refunded. Unclear ones get a
warning until a manager settles them. The number in the menu counts requests you may decide yourself.

`seed-demo` does not invent past approvals, so these figures stay empty until you make a request.

## Reports

| Report | One row for each |
|---|---|
| Tickets | Ticket opened in the period |
| Satisfaction | Day, week or month in which tickets were resolved |
| AI performance | Day, week or month, with what AI resolved and what it handed to a person |
| Resolution | Category, for tickets opened in the period |
| Approvals | Refund or cancellation request made in the period, with who asked, who decided and the result |

The page shows the first 100 rows. The CSV file has up to 10,000, and says on every row whether it is
demo or live data. Text that a spreadsheet would run as a formula gets a leading apostrophe. Each
download is recorded in the audit log.

## Who sees what

Everyone who signs in can see the dashboard. Only managers and admins see results of named agents;
the server does not send the names to anyone else. Reports are also limited to managers and admins.
Agents see approval figures for their own requests only.
