from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.deps import AdminUser, DbSession
from app.models import Block, Chapter, ChapterRun, Paragraph, Question
from app.schemas import (
    BlockCreate,
    BlockPatch,
    BlockUpdate,
    ChapterCreate,
    ChapterPatch,
    ChapterUpdate,
    ParagraphCreate,
    ParagraphPatch,
    ParagraphUpdate,
    QuestionCreate,
    QuestionUpdate,
)
from app.services.cache import invalidate_cache_prefix
from app.services.content import (
    admin_block_dto,
    admin_paragraph_dto,
    admin_question_dto,
    chapter_public_dto,
    chapter_summary_dto,
    create_question,
    delete_question,
    get_chapter_full,
    list_chapters_full,
    update_question,
)

router = APIRouter(prefix="/api/admin", tags=["admin-content"])


def _invalidate_catalog() -> None:
    """Сбросить кеш каталога после изменения текста, абзацев или вопросов."""

    invalidate_cache_prefix("chapters:")


def _commit(db: DbSession, message: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=message) from None
    _invalidate_catalog()


def _chapter(db: DbSession, chapter_id: int) -> Chapter:
    chapter = get_chapter_full(db, chapter_id)
    if chapter is None:
        raise HTTPException(status_code=404, detail="Глава не найдена")
    return chapter


def _paragraph(db: DbSession, paragraph_id: int) -> Paragraph:
    paragraph = db.get(Paragraph, paragraph_id)
    if paragraph is None:
        raise HTTPException(status_code=404, detail="Параграф не найден")
    return paragraph


def _block(db: DbSession, block_id: int) -> Block:
    block = db.get(Block, block_id)
    if block is None:
        raise HTTPException(status_code=404, detail="Абзац не найден")
    return block


def _question(db: DbSession, question_id: int) -> Question:
    question = db.get(Question, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="Вопрос не найден")
    return question


# ---------------- Chapters ----------------
@router.get("/chapters")
def admin_list_chapters(
    db: DbSession,
    _admin: AdminUser,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    chapters, total = list_chapters_full(db, limit=limit, offset=offset, published_only=False)
    return {
        "items": [chapter_summary_dto(chapter) for chapter in chapters],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("/chapters", status_code=status.HTTP_201_CREATED)
def admin_create_chapter(payload: ChapterCreate, db: DbSession, _admin: AdminUser) -> dict:
    if db.scalar(select(Chapter.id).where(Chapter.slug == payload.slug)) is not None:
        raise HTTPException(status_code=409, detail="Глава с таким slug уже существует")
    chapter = Chapter(
        slug=payload.slug,
        title=payload.title.strip(),
        description=payload.description,
        is_published=payload.is_published,
        final_time_seconds=payload.final_time_seconds,
    )
    db.add(chapter)
    _commit(db, "Глава с таким slug уже существует")
    return chapter_public_dto(_chapter(db, chapter.id), include_admin=True)


@router.get("/chapters/{chapter_id}")
def admin_get_chapter(chapter_id: int, db: DbSession, _admin: AdminUser) -> dict:
    return chapter_public_dto(_chapter(db, chapter_id), include_admin=True)


@router.put("/chapters/{chapter_id}")
def admin_update_chapter(
    chapter_id: int, payload: ChapterUpdate, db: DbSession, _admin: AdminUser
) -> dict:
    chapter = _chapter(db, chapter_id)
    conflict = db.scalar(
        select(Chapter.id).where(Chapter.slug == payload.slug, Chapter.id != chapter.id)
    )
    if conflict is not None:
        raise HTTPException(status_code=409, detail="Глава с таким slug уже существует")
    chapter.slug = payload.slug
    chapter.title = payload.title.strip()
    chapter.description = payload.description
    chapter.is_published = payload.is_published
    chapter.final_time_seconds = payload.final_time_seconds
    _commit(db, "Не удалось обновить главу")
    return chapter_public_dto(_chapter(db, chapter.id), include_admin=True)


@router.patch("/chapters/{chapter_id}")
def admin_patch_chapter(
    chapter_id: int, payload: ChapterPatch, db: DbSession, _admin: AdminUser
) -> dict:
    chapter = _chapter(db, chapter_id)
    changes = {key: value for key, value in payload.model_dump(exclude_unset=True).items() if value is not None}
    if "slug" in changes:
        conflict = db.scalar(
            select(Chapter.id).where(Chapter.slug == changes["slug"], Chapter.id != chapter.id)
        )
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Глава с таким slug уже существует")
    for key, value in changes.items():
        setattr(chapter, key, value.strip() if key == "title" else value)
    _commit(db, "Не удалось обновить главу")
    return chapter_public_dto(_chapter(db, chapter.id), include_admin=True)


@router.delete("/chapters/{chapter_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_chapter(chapter_id: int, db: DbSession, _admin: AdminUser) -> Response:
    chapter = _chapter(db, chapter_id)
    db.delete(chapter)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Нельзя удалить главу, по которой уже есть попытки или история"
        ) from None
    _invalidate_catalog()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------- Paragraphs ----------------
@router.post("/chapters/{chapter_id}/paragraphs", status_code=status.HTTP_201_CREATED)
def admin_create_paragraph(
    chapter_id: int, payload: ParagraphCreate, db: DbSession, _admin: AdminUser
) -> dict:
    chapter = _chapter(db, chapter_id)
    if payload.num is None:
        num = (db.scalar(select(func.max(Paragraph.num)).where(Paragraph.chapter_id == chapter.id)) or 0) + 1
    else:
        num = payload.num
        if db.scalar(
            select(Paragraph.id).where(Paragraph.chapter_id == chapter.id, Paragraph.num == num)
        ) is not None:
            raise HTTPException(status_code=409, detail="Параграф с таким номером уже существует")
    paragraph = Paragraph(chapter_id=chapter.id, num=num, title=payload.title.strip(), lead=payload.lead)
    db.add(paragraph)
    _commit(db, "Параграф с таким номером уже существует")
    db.refresh(paragraph)
    return admin_paragraph_dto(paragraph)


@router.put("/paragraphs/{paragraph_id}")
def admin_update_paragraph(
    paragraph_id: int, payload: ParagraphUpdate, db: DbSession, _admin: AdminUser
) -> dict:
    paragraph = _paragraph(db, paragraph_id)
    conflict = db.scalar(
        select(Paragraph.id).where(
            Paragraph.chapter_id == paragraph.chapter_id,
            Paragraph.num == payload.num,
            Paragraph.id != paragraph.id,
        )
    )
    if conflict is not None:
        raise HTTPException(status_code=409, detail="Параграф с таким номером уже существует")
    paragraph.num = payload.num
    paragraph.title = payload.title.strip()
    paragraph.lead = payload.lead
    _commit(db, "Не удалось обновить параграф")
    db.refresh(paragraph)
    return admin_paragraph_dto(paragraph)


@router.patch("/paragraphs/{paragraph_id}")
def admin_patch_paragraph(
    paragraph_id: int, payload: ParagraphPatch, db: DbSession, _admin: AdminUser
) -> dict:
    paragraph = _paragraph(db, paragraph_id)
    changes = {key: value for key, value in payload.model_dump(exclude_unset=True).items() if value is not None}
    if "num" in changes:
        conflict = db.scalar(
            select(Paragraph.id).where(
                Paragraph.chapter_id == paragraph.chapter_id,
                Paragraph.num == changes["num"],
                Paragraph.id != paragraph.id,
            )
        )
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Параграф с таким номером уже существует")
    for key, value in changes.items():
        setattr(paragraph, key, value.strip() if key == "title" else value)
    _commit(db, "Не удалось обновить параграф")
    db.refresh(paragraph)
    return admin_paragraph_dto(paragraph)


@router.delete("/paragraphs/{paragraph_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_paragraph(paragraph_id: int, db: DbSession, _admin: AdminUser) -> Response:
    paragraph = _paragraph(db, paragraph_id)
    active = db.scalar(
        select(func.count()).select_from(ChapterRun).where(ChapterRun.current_paragraph_id == paragraph.id)
    )
    if active:
        raise HTTPException(status_code=409, detail="Параграф используется в активной попытке главы")
    db.delete(paragraph)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Нельзя удалить параграф, по которому уже есть результаты"
        ) from None
    _invalidate_catalog()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------- Blocks ----------------
@router.post("/paragraphs/{paragraph_id}/blocks", status_code=status.HTTP_201_CREATED)
def admin_create_block(
    paragraph_id: int, payload: BlockCreate, db: DbSession, _admin: AdminUser
) -> dict:
    paragraph = _paragraph(db, paragraph_id)
    if payload.num is None:
        num = (db.scalar(select(func.max(Block.num)).where(Block.paragraph_id == paragraph.id)) or 0) + 1
    else:
        num = payload.num
        if db.scalar(
            select(Block.id).where(Block.paragraph_id == paragraph.id, Block.num == num)
        ) is not None:
            raise HTTPException(status_code=409, detail="Абзац с таким номером уже существует")
    block = Block(
        paragraph_id=paragraph.id,
        num=num,
        kicker=payload.kicker.strip(),
        complexity_bars=payload.complexity_bars,
        title=payload.title.strip(),
        text=payload.text.strip(),
    )
    db.add(block)
    _commit(db, "Абзац с таким номером уже существует")
    db.refresh(block)
    return admin_block_dto(block)


@router.put("/blocks/{block_id}")
def admin_update_block(
    block_id: int, payload: BlockUpdate, db: DbSession, _admin: AdminUser
) -> dict:
    block = _block(db, block_id)
    conflict = db.scalar(
        select(Block.id).where(
            Block.paragraph_id == block.paragraph_id, Block.num == payload.num, Block.id != block.id
        )
    )
    if conflict is not None:
        raise HTTPException(status_code=409, detail="Абзац с таким номером уже существует")
    block.num = payload.num
    block.kicker = payload.kicker.strip()
    block.complexity_bars = payload.complexity_bars
    block.title = payload.title.strip()
    block.text = payload.text.strip()
    _commit(db, "Не удалось обновить абзац")
    db.refresh(block)
    return admin_block_dto(block)


@router.patch("/blocks/{block_id}")
def admin_patch_block(
    block_id: int, payload: BlockPatch, db: DbSession, _admin: AdminUser
) -> dict:
    block = _block(db, block_id)
    changes = {key: value for key, value in payload.model_dump(exclude_unset=True).items() if value is not None}
    if "num" in changes:
        conflict = db.scalar(
            select(Block.id).where(
                Block.paragraph_id == block.paragraph_id,
                Block.num == changes["num"],
                Block.id != block.id,
            )
        )
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Абзац с таким номером уже существует")
    for key, value in changes.items():
        setattr(block, key, value.strip() if key in ("title", "text", "kicker") else value)
    _commit(db, "Не удалось обновить абзац")
    db.refresh(block)
    return admin_block_dto(block)


@router.delete("/blocks/{block_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_block(block_id: int, db: DbSession, _admin: AdminUser) -> Response:
    block = _block(db, block_id)
    db.delete(block)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Нельзя удалить абзац, по которому уже есть результаты"
        ) from None
    _invalidate_catalog()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------- Questions ----------------
@router.get("/questions/{question_id}")
def admin_get_question(question_id: int, db: DbSession, _admin: AdminUser) -> dict:
    return admin_question_dto(_question(db, question_id))


@router.post("/blocks/{block_id}/questions", status_code=status.HTTP_201_CREATED)
def admin_create_question(
    block_id: int, payload: QuestionCreate, db: DbSession, _admin: AdminUser
) -> dict:
    block = _block(db, block_id)
    try:
        question = create_question(db, block, payload)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Нарушена уникальность вопроса или замены") from None
    _invalidate_catalog()
    db.refresh(question)
    return admin_question_dto(question)


@router.put("/questions/{question_id}")
def admin_update_question(
    question_id: int, payload: QuestionUpdate, db: DbSession, _admin: AdminUser
) -> dict:
    question = _question(db, question_id)
    try:
        update_question(db, question, payload)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Не удалось обновить вопрос") from None
    _invalidate_catalog()
    db.refresh(question)
    return admin_question_dto(question)


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_question(
    question_id: int, db: DbSession, _admin: AdminUser
) -> Response:
    question = _question(db, question_id)
    delete_question(db, question)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Вопрос используется и не может быть удалён") from None
    _invalidate_catalog()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
