"""The support agent, as a LangGraph graph.

    check -> understand -> retrieve -> answer
        \\-> (stop)   \\-> (stop)  \\-> (stop)

It only reads and decides. It has no access to the database or the order system: the caller
receives a Decision and carries it out under the normal permission and approval rules.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from pydantic import BaseModel, Field

from app.ai.llm import AIUnavailable, ChatModel
from app.models import Sentiment, TicketCategory, TicketPriority
from app.security.gate import SecurityState


@dataclass(frozen=True)
class Source:
    """A passage the model may quote."""

    chunk_id: str
    document_id: str
    title: str
    heading: str | None
    page: int | None
    content: str

    def citation(self, number: int) -> dict[str, Any]:
        return {
            "number": number,
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "title": self.title,
            "heading": self.heading,
            "page": self.page,
            "excerpt": self.content[:300],
        }


# --- What the model is asked --------------------------------------------------------------


class Understanding(BaseModel):
    kind: Literal["question", "small_talk", "wants_person", "refund", "cancel_order"]
    category: TicketCategory
    sentiment: Sentiment
    search_query: str = Field(default="", max_length=500)
    amount: Decimal | None = None
    reason: str = Field(default="", max_length=500)


class Classification(BaseModel):
    category: TicketCategory
    priority: TicketPriority
    sentiment: Sentiment
    reason: str = Field(max_length=500)


class GroundedAnswer(BaseModel):
    found: bool
    answer: str = Field(default="", max_length=4000)
    sources: list[int] = Field(default_factory=list)


_CATEGORIES = """Categories: billing (charges, invoices, refunds, plans), technical (errors, bugs,
slowness), feature_request, account (sign-in, profile, ownership), other."""

UNDERSTAND = f"""You describe last_message, which a customer just sent. earlier_messages only show
what it refers to; the customer may have changed the subject.
kind:
- refund: asks for their own money back now.
- cancel_order: tells you to cancel their own order now.
  Asking whether, how or when they can get a refund or cancel is a "question".
- wants_person: asks for a human.
- small_talk: only a greeting or thanks.
- question: anything else.
{_CATEGORIES}
sentiment: how the customer feels, judged from their words.
search_query: for a question, the question in last_message, rewritten in English so it can be
understood without the chat.
amount: for a refund, the amount the customer stated anywhere in the chat, otherwise null. Never
guess it or calculate it.
reason: for a refund or cancel_order, the customer's reason in a few words."""

CLASSIFY = f"""You sort customer support tickets.
{_CATEGORIES}
priority: urgent (service unusable, money lost, or security), high (seriously blocked), medium
(needs help, can continue), low (question or idea).
sentiment: how the customer feels, judged from their words.
reason: one short sentence explaining the category and priority."""

ANSWER = """You answer the customer's last_message using ONLY the numbered passages.
- earlier_messages only show what it refers to. Do not answer an earlier question again.
- If they do not contain the answer, set found to false and leave answer empty.
- Otherwise answer in at most 120 words, friendly and direct, in the language of last_message, and
  list the numbers of the passages you used in sources. Do not write the numbers in the answer.
- Never say that a refund, cancellation or any other action has been done or will be done.
- Never add facts, links, prices or promises that are not in the passages."""

# The prompt forbids these claims; this catches a model that makes one anyway.
_CLAIMS_ACTION = re.compile(
    r"\b(?:i|we)(?:['’]ve| have)?(?: just| now| already)? "
    r"(?:refunded|cancell?ed|processed|issued|approved|credited)\b"
    r"|\byour (?:\w+ ){0,2}(?:refund|order|payment|cancell?ation) (?:has|have|was|is)"
    r"(?: now| just| already)?(?: been)? (?:refunded|cancell?ed|processed|issued|approved)\b",
    re.IGNORECASE,
)


def claims_an_action(text: str) -> bool:
    return bool(_CLAIMS_ACTION.search(text))


# --- The graph ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Tools:
    """Everything a run may use. Both functions only read."""

    model: ChatModel
    scan: Callable[[str], SecurityState]
    search: Callable[[str], list[Source]]


Outcome = Literal["answer", "small_talk", "refund", "cancel_order", "ask_amount", "hand_over"]


class Decision(TypedDict, total=False):
    outcome: Outcome
    # Why a person is needed: a fixed code.
    why: str
    text: str
    citations: list[dict[str, Any]]
    understanding: Understanding


class State(Decision, total=False):
    chat: list[dict[str, str]]
    sources: list[Source]


def _split(chat: list[dict[str, str]]) -> dict[str, Any]:
    """Keep the message to answer apart: in one list, the model sometimes answers an old one."""
    last = max((i for i, m in enumerate(chat) if m["from"] == "customer"), default=len(chat) - 1)
    return {"earlier_messages": chat[:last], "last_message": chat[last]["text"]}


def _check(state: State, runtime: Runtime[Tools]) -> State:
    if runtime.context.scan(state["chat"][-1]["text"]) == SecurityState.BLOCKED:
        return {"outcome": "hand_over", "why": "blocked"}
    # An unfinished check may still get an answer from the knowledge base, but never an action:
    # `ai_actions.propose` scans again and accepts only "safe".
    return {}


def _understand(state: State, runtime: Runtime[Tools]) -> State:
    u = runtime.context.model.ask(UNDERSTAND, _split(state["chat"]), Understanding)
    result: State = {"understanding": u}
    if u.kind == "wants_person":
        result |= {"outcome": "hand_over", "why": "customer_asked"}
    elif u.kind == "refund" and u.amount is None:
        result |= {"outcome": "ask_amount"}
    elif u.kind != "question":
        result |= {"outcome": u.kind}
    return result


def _retrieve(state: State, runtime: Runtime[Tools]) -> State:
    query = state["understanding"].search_query.strip() or state["chat"][-1]["text"]
    sources = runtime.context.search(query)
    if not sources:
        return {"outcome": "hand_over", "why": "not_in_knowledge_base"}
    return {"sources": sources}


def _answer(state: State, runtime: Runtime[Tools]) -> State:
    text, citations, why = grounded_answer(runtime.context.model, state["chat"], state["sources"])
    if text is None:
        return {"outcome": "hand_over", "why": why}
    return {"outcome": "answer", "text": text, "citations": citations}


def grounded_answer(
    model: ChatModel, chat: list[dict[str, str]], sources: list[Source]
) -> tuple[str | None, list[dict[str, Any]], str]:
    """The answer with its citations, or None and why there is none."""
    numbered = dict(enumerate(sources, start=1))
    passages = [
        {"number": n, "title": s.title, "heading": s.heading, "text": s.content}
        for n, s in numbered.items()
    ]
    reply = model.ask(ANSWER, _split(chat) | {"passages": passages}, GroundedAnswer)
    if not reply.found or not reply.answer.strip():
        return None, [], "not_in_knowledge_base"
    used = sorted(set(reply.sources))
    if not used or not set(used) <= set(numbered):
        return None, [], "no_valid_source"
    if claims_an_action(reply.answer):
        return None, [], "claimed_an_action"
    return reply.answer.strip(), [numbered[n].citation(n) for n in used], ""


def _continue(state: State) -> str:
    return "stop" if state.get("outcome") else "continue"


def _build():
    graph = StateGraph(State, context_schema=Tools)
    steps = {"check": _check, "understand": _understand, "retrieve": _retrieve, "answer": _answer}
    for name, step in steps.items():
        graph.add_node(name, step)
    graph.add_edge(START, "check")
    names = list(steps)
    for name, following in zip(names, names[1:], strict=False):
        graph.add_conditional_edges(name, _continue, {"stop": END, "continue": following})
    graph.add_edge("answer", END)
    return graph.compile()


_graph = _build()


@dataclass(frozen=True)
class Agent:
    tools: Tools = field(repr=False)

    def decide(self, chat: list[dict[str, str]]) -> Decision:
        """`chat` is [{"from": "customer" | "support", "text": ...}], newest last."""
        try:
            return _graph.invoke({"chat": chat}, context=self.tools)
        except AIUnavailable as exc:
            return {"outcome": "hand_over", "why": f"ai_{exc.reason}"}
