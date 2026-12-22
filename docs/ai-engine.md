# AI engine

## What happens to a chat message

```
check -> understand -> retrieve -> answer
```

1. **Check**: the [security check](ai-security.md) runs first. A blocked message never reaches the
   chat model and goes to a person.
2. **Understand**: the model says what the customer wants, and their sentiment.
3. **Retrieve**: the question is compared with the passages in the knowledge base.
4. **Answer**: the model answers from those passages only and names the ones it used.

The steps are a LangGraph graph in `backend/app/ai/agent.py`. The graph can only read and decide. It
cannot reach the database or the order system.

## When a person takes over

The ticket is escalated, with the reason in its history, and the chatbot stops answering on it when:

- the customer asks for a person, or the message is blocked
- the knowledge base has no answer, or the answer names no valid source
- the answer claims that something was refunded or cancelled
- the AI provider fails, is too slow or replies with something unreadable
- a refund or cancellation request is refused

## Refunds and cancellations

The model never carries them out. If the security check says `safe`, the app creates a request that
someone else must [approve](approval-security.md). The order comes from the ticket, and an amount the
customer did not state is asked for, not guessed. What the customer is told is fixed text, so the
model cannot promise money. An order can be refunded once, so repeat demos need another demo order.

## Knowledge base

PDF, TXT and MD files up to 5 MB. Each is checked for hidden instructions, split into passages of up
to 800 characters, and turned into vectors by a model that runs on the server (all-MiniLM-L6-v2,
about 80 MB, downloaded once). ChromaDB stores the vectors in `backend/.data`. PostgreSQL holds the
text and decides what may be shown, so a deleted document is never quoted. To rebuild the vectors:
`uv run python -m app.cli reindex-knowledge`.

Scanned PDFs without text are refused. Demo articles never answer live questions.

## Setting it up

Put a Groq key in `backend/.env` as `GROQ_API_KEY=...` and restart the API. Document search works
without a key; the chatbot and suggestions do not. Any OpenAI-compatible provider works: see
`LLM_BASE_URL`, `CHAT_MODEL` and `SECURITY_MODEL`.

Groq's free plan allowed 10 requests a minute and 100 a day for each model on 2026-12-21. An answer
takes two requests, so that is about 5 questions a minute and 50 a day. When a limit is reached, the
app waits a few seconds and tries once more, then hands the chat to a person.

Customer messages and knowledge passages are sent to the provider. Email addresses, phone numbers and
card numbers are masked first; names and other details are not.

## Measured quality

Run `uv run python -m app.cli evaluate-ai`. Results are saved and shown under Settings, then AI and
integrations. The questions are in `backend/evaluation`, and were written for this project.

Search, measured on 2026-12-21 with 28 questions that were not used for tuning:

| Measure | Result |
|---|---|
| Right passage comes first | 85% of 20 questions |
| Right passage is in the top 4 | 90% |
| Nothing found although an article answers it | 10% |
| Off-topic question refused | 8 of 8 |

This is a small test on five short invented articles. On 2026-12-22, with `openai/gpt-oss-120b`,
answers cited the right article for 17 of 20 answerable questions and declined the other 3, declined
all 8 off-topic ones, and classification got 16 of 16 categories and 15 of 16 priorities right. A run
takes about 36 requests, a third of the free daily limit. `reindex-knowledge` also
removes leftover vectors, which can otherwise crowd real passages out of the results.

## Voice

The browser turns speech into text and reads replies aloud. Speech is not sent to SupportIQ, but
Chrome and some other browsers send it to their maker to recognise it. Firefox has no speech
recognition.

## Known limits

- Staff write as the customer. There is no chat window for a public website.
- The limit on AI requests is counted in each server process.
- Uploads are processed inside the API. If it stops halfway, the document is marked failed.
- Run one API process: several processes should not share the ChromaDB folder.
