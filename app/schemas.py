import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

GROUP_RE = re.compile(r"^[A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9_-]{0,19}$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

LEVEL_LABELS = {1: "Узнавание", 2: "Понимание", 3: "Применение", 4: "Анализ"}


def normalize_group(value: str) -> str:
    cleaned = value.strip().upper()
    if not GROUP_RE.fullmatch(cleaned):
        raise ValueError("Номер группы: 1–20 букв, цифр, дефисов или подчёркиваний")
    return cleaned


class CredentialsBase(BaseModel):
    group_number: str
    list_number: int = Field(ge=1, le=200)

    @field_validator("group_number")
    @classmethod
    def _group(cls, value: str) -> str:
        return normalize_group(value)


class RegisterRequest(CredentialsBase):
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(CredentialsBase):
    password: str = Field(min_length=1, max_length=128)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    login: str
    group_number: str
    list_number: int
    role: str
    is_active: bool
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserOut
    access_token: str
    token_type: str = "bearer"


class AdminUserCreate(CredentialsBase):
    password: str = Field(min_length=8, max_length=128)
    role: Literal["student", "admin"] = "student"


class AdminUserUpdate(BaseModel):
    group_number: str | None = None
    list_number: int | None = Field(default=None, ge=1, le=200)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: Literal["student", "admin"] | None = None
    is_active: bool | None = None

    @field_validator("group_number")
    @classmethod
    def _group(cls, value: str | None) -> str | None:
        return normalize_group(value) if value is not None else None


# ---------- Content (admin) ----------
class ChapterCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=4000)
    is_published: bool = True
    final_time_seconds: int = Field(default=900, ge=60, le=86400)

    @field_validator("slug")
    @classmethod
    def _slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not SLUG_RE.fullmatch(cleaned):
            raise ValueError("Slug: латинские буквы в нижнем регистре, цифры и дефис")
        return cleaned

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Заголовок не может быть пустым")
        return cleaned


class ChapterUpdate(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=4000)
    is_published: bool = True
    final_time_seconds: int = Field(default=900, ge=60, le=86400)

    @field_validator("slug")
    @classmethod
    def _slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not SLUG_RE.fullmatch(cleaned):
            raise ValueError("Slug: латинские буквы в нижнем регистре, цифры и дефис")
        return cleaned

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Заголовок не может быть пустым")
        return cleaned


class ChapterPatch(BaseModel):
    slug: str | None = None
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=4000)
    is_published: bool | None = None
    final_time_seconds: int | None = Field(default=None, ge=60, le=86400)

    @field_validator("slug")
    @classmethod
    def _slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not SLUG_RE.fullmatch(cleaned):
            raise ValueError("Slug: латинские буквы в нижнем регистре, цифры и дефис")
        return cleaned


class ParagraphCreate(BaseModel):
    num: int | None = Field(default=None, ge=1, le=99)
    title: str = Field(min_length=1, max_length=240)
    lead: str = Field(default="", max_length=4000)


class ParagraphUpdate(BaseModel):
    num: int = Field(ge=1, le=99)
    title: str = Field(min_length=1, max_length=240)
    lead: str = Field(default="", max_length=4000)


class ParagraphPatch(BaseModel):
    num: int | None = Field(default=None, ge=1, le=99)
    title: str | None = Field(default=None, min_length=1, max_length=240)
    lead: str | None = Field(default=None, max_length=4000)


class BlockCreate(BaseModel):
    num: int | None = Field(default=None, ge=1, le=99)
    kicker: str = Field(default="Основа", min_length=1, max_length=64)
    complexity_bars: int = Field(default=1, ge=1, le=5)
    title: str = Field(min_length=1, max_length=240)
    text: str = Field(min_length=1, max_length=20000)


class BlockUpdate(BaseModel):
    num: int = Field(ge=1, le=99)
    kicker: str = Field(min_length=1, max_length=64)
    complexity_bars: int = Field(ge=1, le=5)
    title: str = Field(min_length=1, max_length=240)
    text: str = Field(min_length=1, max_length=20000)


class BlockPatch(BaseModel):
    num: int | None = Field(default=None, ge=1, le=99)
    kicker: str | None = Field(default=None, min_length=1, max_length=64)
    complexity_bars: int | None = Field(default=None, ge=1, le=5)
    title: str | None = Field(default=None, min_length=1, max_length=240)
    text: str | None = Field(default=None, min_length=1, max_length=20000)


class OptionIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Текст варианта не может быть пустым")
        return cleaned


class QuestionBase(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    options: list[OptionIn] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    level: int = Field(ge=1, le=4)
    level_label: str | None = Field(default=None, max_length=40)

    @field_validator("prompt")
    @classmethod
    def _prompt(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Текст вопроса не может быть пустым")
        return cleaned


class QuestionCreate(QuestionBase):
    kind: Literal["regular", "replacement"] = "regular"
    replaces_question_id: int | None = None

    @model_validator(mode="after")
    def _check_kind(self) -> "QuestionCreate":
        if self.kind == "regular" and self.replaces_question_id is not None:
            raise ValueError("У обычного вопроса не может быть заменяемого вопроса")
        if self.kind == "replacement" and self.replaces_question_id is None:
            raise ValueError("Для замены укажите заменяемый вопрос")
        return self

    @property
    def resolved_level_label(self) -> str:
        return (self.level_label or LEVEL_LABELS[self.level]).strip()


class QuestionUpdate(QuestionBase):
    @property
    def resolved_level_label(self) -> str:
        return (self.level_label or LEVEL_LABELS[self.level]).strip()


# ---------- Testing ----------
class AnswerIn(BaseModel):
    question_id: int
    option_id: int


class SubmitAttemptRequest(BaseModel):
    answers: list[AnswerIn] = Field(default_factory=list)


class DraftAnswerRequest(BaseModel):
    question_id: int
    option_id: int | None = None
