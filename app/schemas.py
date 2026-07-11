import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ErrorResponse(BaseModel):
    detail: str


class LoginRequest(BaseModel):
    password: str


class TokenResponse(BaseModel):
    token: str


class SessionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    code: str
    status: Literal["active", "ended"]
    created_at: datetime
    ended_at: datetime | None


class AdminSessionOut(SessionOut):
    question_count: int
    vote_count: int


class ParticipantJoin(BaseModel):
    display_name: str | None = Field(default=None, max_length=60)


class ParticipantOut(BaseModel):
    participant_id: uuid.UUID
    display_name: str
    session: SessionOut


class QuestionCreate(BaseModel):
    body: str = Field(min_length=1, max_length=240)
    participant_id: uuid.UUID


class QuestionModerate(BaseModel):
    status: Literal["open", "answered"]


class QuestionOut(BaseModel):
    id: uuid.UUID
    body: str
    status: Literal["open", "answered"]
    votes: int
    voted_by_me: bool
    author_name: str
    answered_at: datetime | None
    created_at: datetime


class QuestionListOut(BaseModel):
    session: SessionOut
    questions: list[QuestionOut]
