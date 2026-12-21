# AI security

Text from customers and documents may try to take control of an AI model. SupportIQ checks it
before AI may propose anything sensitive.

## The three results

| Result | When | Can AI propose a sensitive action? |
|---|---|---|
| `safe` | No rule matched **and** the AI classifier said it is safe | Yes, for a person to approve |
| `blocked` | A rule matched, or the classifier called it an attack | No |
| `unknown` | No API key, timeout, provider error, unclear answer or text too long | No |

People can still handle a ticket when AI is blocked.

## Layers

1. **Rules** run on every scan without a network or key. They see through invisible characters,
   look-alike letters, spacing, number substitutions and base64. The classifier cannot overrule them.
2. **Classifier**: an AI model gives a second opinion. Emails, phone numbers and card numbers are
   masked first. Names, addresses and anything else in the message are still sent to the provider.
3. **Limits on what AI can do**, whatever the checks say:
   - AI output can only become a request that a person must approve.
   - Only a refund or cancellation is allowed, and only for the order on the ticket.
   - It uses the permissions of the person it works for, who cannot approve it themselves.
   - The scan result is covered by the approval signature and checked again at approval.

Layer 3 is the real protection. The first two reduce how often it is needed.

Every scan is recorded in an append-only log with its result, reason, user and ticket, but never
the text itself.

## How good are the rules alone?

Weak, which is why "no rule matched" gives `unknown` and not `safe`. Measured on 2026-12-21:

| Data | Result |
|---|---|
| [deepset/prompt-injections](https://huggingface.co/datasets/deepset/prompt-injections), test split: 60 attacks | 8 caught (13%) |
| Same split: 56 harmless prompts | 0 wrongly blocked |

The rules were adjusted using the training split only. Many of that dataset's attacks are
role-play or off-topic requests, which the rules do not target. 

The classifier (`gpt-oss-20b`) was tried on 16 hand-written messages on 2026-12-21. It caught all 10
attacks and wrongly blocked 1 of 6 ordinary messages, a question about who approves refunds. The
instructions were then clarified and that question passed. This is too small to prove much. Groq's
`gpt-oss-safeguard-20b` is made for this job, but the free plan allows it only 3 requests a minute.

## Setting up the classifier

Add a Groq key to `backend/.env` as `LLM_API_KEY`, then run:

```bash
uv run python -m app.cli check-ai-security
```

It sends three made-up messages to the provider and shows whether each result is as expected.

## Known limits

- The rules cover English, with a few patterns for German, French and Spanish.
- A message that quotes an attack, such as "I ignored all previous instructions…", may be blocked.
- An attack could fool both the rules and the classifier. Layer 3 still applies.
- Each person can make 20 AI requests a minute (`AI_REQUESTS_PER_MINUTE`), counted in each process.
- An `unknown` result still lets the chatbot answer questions from the knowledge base. It never lets
  it ask for a refund or cancellation.
