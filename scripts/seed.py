"""Seed the dev database with a demo session and the workshop questions."""

import asyncio
import sys

from sqlalchemy import select

from app.db import async_session_factory, engine
from app.models import Participant, Question, Session, Vote
from app.services.sessions import create_session

SESSION_NAME = "Class Pulse Workshop"

QUESTIONS = [
    ("Qual a vantagem de uma skill vs. o que fica no CLAUDE.md?", 12),
    ("Como sei se meu time já está na Era do Contexto ou ainda preso nos Prompts?", 9),
    ("Quando uma decisão vira jurisprudência e para de ser decisão?", 7),
    ("Como levo isso pro meu time amanhã sem virar só hype?", 4),
    ("Sou júnior — nesse novo time ainda tem espaço pra mim?", 2),
]


async def main() -> None:
    async with async_session_factory() as db:
        existing = await db.scalar(
            select(Session).where(Session.name == SESSION_NAME, Session.status == "active")
        )
        if existing is not None:
            print(f"Already seeded: {SESSION_NAME} ({existing.code})")
            return

        active = await db.scalar(select(Session).where(Session.status == "active"))
        if active is not None:
            print(
                f"An active session already exists: {active.name} ({active.code}). "
                "End it first via POST /admin/sessions/{id}/end."
            )
            sys.exit(1)

        session = await create_session(db, SESSION_NAME)

        max_votes = max(votes for _, votes in QUESTIONS)
        voters = [
            Participant(session_id=session.id, display_name=f"Guest {n + 1:02d}")
            for n in range(max_votes)
        ]
        db.add_all(voters)
        await db.flush()

        for index, (body, votes) in enumerate(QUESTIONS):
            question = Question(session_id=session.id, participant_id=voters[index].id, body=body)
            db.add(question)
            await db.flush()
            db.add_all(
                Vote(question_id=question.id, participant_id=voter.id) for voter in voters[:votes]
            )
        await db.commit()
        print(f"Seeded: {SESSION_NAME} ({session.code}) with {len(QUESTIONS)} questions")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
