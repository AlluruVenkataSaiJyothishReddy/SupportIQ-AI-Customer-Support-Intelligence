from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import evaluation
from app.ai.agent import CLASSIFY, Classification, grounded_answer
from app.ai.llm import AIUnavailable, ChatModel
from app.core.config import Settings
from app.models import AIEvaluation, DocumentStatus, KnowledgeDocument
from app.models.evaluation import EvaluationKind, EvaluationStatus
from app.services import knowledge
from app.services.assistant import AI

EMBEDDING_MODEL = "all-MiniLM-L6-v2"


def latest(db: Session) -> list[AIEvaluation]:
    """The newest run of each kind, whether or not it worked."""
    newest = (
        select(
            AIEvaluation.id,
            func.row_number()
            .over(partition_by=AIEvaluation.kind, order_by=AIEvaluation.created_at.desc())
            .label("age"),
        )
    ).subquery()
    return list(
        db.scalars(
            select(AIEvaluation)
            .join(newest, newest.c.id == AIEvaluation.id)
            .where(newest.c.age == 1)
            .order_by(AIEvaluation.kind)
        )
    )


def run(db: Session, ai: AI, settings: Settings) -> list[AIEvaluation]:
    """Run every evaluation that can run, and record the others as not run."""
    if not db.scalar(
        select(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.is_demo, KnowledgeDocument.status == DocumentStatus.READY)
            .exists()
        )
    ):
        raise ValueError("Run seed-demo first: the questions are about the demo articles")
    questions = evaluation.retrieval_questions("test")

    def search(question: str, minimum: float = knowledge.MIN_SIMILARITY):
        return knowledge.search(db, ai.index, question, is_demo=True, minimum=minimum)

    def rank(question: str):
        return [(s.heading, score) for s, score in search(question, minimum=-1)]

    def answering(model: ChatModel):
        def answer(question: str) -> set[str] | None:
            sources = [s for s, _ in search(question)]
            if not sources:
                return None
            chat = [{"from": "customer", "text": question}]
            text, citations, _ = grounded_answer(model, chat, sources)
            return {c["heading"] for c in citations} if text is not None else None

        return len(questions), evaluation.answer_scores(answer, questions)

    def classification(model: ChatModel):
        def classify(text: str) -> tuple[str, str]:
            ticket = [{"from": "customer", "text": text}]
            result = model.ask(CLASSIFY, {"ticket": ticket}, Classification)
            return result.category.value, result.priority.value

        return evaluation.classification_scores(classify)

    results = [
        AIEvaluation(
            kind=EvaluationKind.RETRIEVAL.value,
            status=EvaluationStatus.COMPLETED.value,
            model=EMBEDDING_MODEL,
            dataset="evaluation/retrieval.json (test)",
            sample_count=len(questions),
            scores=evaluation.retrieval_scores(rank, questions, knowledge.MIN_SIMILARITY),
        )
    ]
    for kind, dataset, measure in (
        (EvaluationKind.ANSWER_QUALITY, "evaluation/retrieval.json (test)", answering),
        (EvaluationKind.CLASSIFICATION, "evaluation/classification.json", classification),
    ):
        row = AIEvaluation(kind=kind.value, model=settings.chat_model, dataset=dataset)
        if ai.model is None:
            row.status = EvaluationStatus.NOT_RUN.value
            row.status_reason = "No AI key is configured"
        else:
            try:
                row.sample_count, row.scores = measure(ai.model)
                row.status = EvaluationStatus.COMPLETED.value
            except AIUnavailable as exc:
                row.status = EvaluationStatus.FAILED.value
                row.status_reason = f"The AI provider gave no usable answer ({exc.reason})"
        results.append(row)
    db.add_all(results)
    db.commit()
    return results
