from typing import Literal

from pydantic import BaseModel, Field


class ConceptOut(BaseModel):
    term: str
    definition: str
    source_quote: str
    start_sec: float = 0.0


class ActionOut(BaseModel):
    kind: Literal["odev", "sinav", "teslim", "gorev", "karar", "takip", "diger"]
    text: str
    due_text: str | None = None
    source_quote: str
    start_sec: float = 0.0


class ChunkAnalysisOut(BaseModel):
    summary: str
    concepts: list[ConceptOut] = Field(default_factory=list)
    actions: list[ActionOut] = Field(default_factory=list)


class QACitationOut(BaseModel):
    chunk_id: str
    lecture_id: str | None = None
    lecture_title: str | None = None
    start_sec: float = 0.0
    end_sec: float = 0.0
    quote: str


class QAAnswerOut(BaseModel):
    answer: str
    citations: list[QACitationOut] = Field(default_factory=list)
    grounded: bool = True


class FlashcardOut(BaseModel):
    front: str
    back: str


class QuizQuestionOut(BaseModel):
    question: str
    options: list[str]
    correct_index: int
    explanation: str


class StudyMaterialOut(BaseModel):
    flashcards: list[FlashcardOut] = Field(default_factory=list)
    quiz: list[QuizQuestionOut] = Field(default_factory=list)
