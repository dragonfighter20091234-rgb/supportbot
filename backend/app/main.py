from __future__ import annotations

import os
import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from openai import APIError, OpenAI
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, create_engine, func, select
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./supportbot.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="General", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    customer_name: Mapped[str] = mapped_column(String(120), default="Guest", nullable=False)
    subject: Mapped[str] = mapped_column(String(180), default="New conversation", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    messages: Mapped[list[Message]] = relationship(back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at")


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    helpful: Mapped[bool | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


def get_db():
    with SessionLocal() as session:
        yield session


Db = Annotated[Session, Depends(get_db)]
app = FastAPI(title="SupportBot API", version="1.0.0", description="Grounded support chat and knowledge base.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "APP_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3005,http://127.0.0.1:3005",
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type"],
)


class KnowledgeInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    category: str = Field(default="General", min_length=2, max_length=80)
    content: str = Field(min_length=20, max_length=20000)


class ChatInput(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    customer_name: str = Field(default="Guest", max_length=120)


class FeedbackInput(BaseModel):
    helpful: bool


def words(text: str) -> Counter[str]:
    stop_words = {"a", "an", "and", "are", "can", "do", "does", "for", "from", "get", "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "the", "to", "what", "when", "where", "you", "your"}
    return Counter(word for word in re.findall(r"[a-z0-9']+", text.lower()) if len(word) > 2 and word not in stop_words)

def retrieve(query: str, documents: list[KnowledgeDocument], limit: int = 3) -> list[dict]:
    query_words = words(query)
    if not query_words:
        return []
    ranked = []
    for document in documents:
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n", document.content) if part.strip()]
        for passage in paragraphs:
            passage_words = words(passage)
            score = sum(min(count, passage_words[word]) for word, count in query_words.items())
            if score:
                ranked.append({"title": document.title, "category": document.category, "passage": passage[:900], "score": score})
    return sorted(ranked, key=lambda item: (-item["score"], item["title"]))[:limit]


def answer_with_llm(message: str, history: list[dict], passages: list[dict]) -> str | None:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None
    context = "\n\n".join(f"[{item['title']}] {item['passage']}" for item in passages)
    client = OpenAI(api_key=api_key)
    result = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        temperature=0.2,
        messages=[
            {"role": "system", "content": "You are a concise support assistant. Ground factual claims only in the supplied help-center context. If it does not answer the question, say so and offer a human handoff. Never invent refund, account, or security policy."},
            *history[-8:],
            {"role": "user", "content": f"Help-center context:\n{context or '(No matching policy found.)'}\n\nCustomer question:\n{message}"},
        ],
    )
    return result.choices[0].message.content or "I could not complete that answer. A support agent can help next."


def create_tables() -> None:
    Base.metadata.create_all(engine)


def seed_demo(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(KnowledgeDocument)):
        return
    db.add_all([
        KnowledgeDocument(title="Returns & refunds", category="Orders", content="Refunds are available within 30 days of delivery for unused items in their original packaging. Start a return from Orders → Return item. Approved refunds are sent to the original payment method within 5–7 business days. Digital gift cards are not refundable."),
        KnowledgeDocument(title="Shipping & delivery", category="Orders", content="Standard shipping takes 3–5 business days after dispatch. Express shipping takes 1–2 business days. Tracking links are sent by email when an order ships. Delivery estimates exclude weekends and public holidays."),
        KnowledgeDocument(title="Contact support", category="Account", content="Support is available Monday through Friday, 9:00 AM–5:00 PM Eastern Time. For account access or payment issues, a human support specialist can verify the account securely. Never share a password or full payment card number in chat."),
        KnowledgeDocument(title="Update an order", category="Orders", content="Orders can be changed or cancelled before they enter packing. Open Orders, choose the order, then select Edit order. Once a shipping label is created, contact support for help; an address change is not guaranteed."),
    ])
    db.commit()
    first = Conversation(customer_name="Maya Chen", subject="Where is my order?", status="open")
    second = Conversation(customer_name="Jordan Lee", subject="Return eligibility", status="resolved")
    db.add_all([first, second])
    db.flush()
    db.add_all([
        Message(conversation_id=first.id, role="user", content="Could you tell me when my order should arrive?"),
        Message(conversation_id=first.id, role="assistant", content="Standard shipping takes 3–5 business days after dispatch. Your tracking link arrives by email when it ships.", helpful=True),
        Message(conversation_id=second.id, role="user", content="Can I return an unused item?"),
        Message(conversation_id=second.id, role="assistant", content="Refunds are available within 30 days of delivery for unused items in their original packaging.", helpful=True),
    ])
    db.commit()


@app.on_event("startup")
def on_startup() -> None:
    create_tables()
    with SessionLocal() as db:
        seed_demo(db)


@app.get("/api/health")
def health():
    return {"status": "ok", "llm_configured": bool(os.getenv("OPENAI_API_KEY", "").strip())}


@app.get("/api/knowledge")
def list_knowledge(db: Db):
    docs = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.updated_at.desc())).all()
    return [{"id": doc.id, "title": doc.title, "category": doc.category, "content": doc.content, "updated_at": doc.updated_at} for doc in docs]


@app.post("/api/knowledge", status_code=201)
def add_knowledge(payload: KnowledgeInput, db: Db):
    doc = KnowledgeDocument(title=payload.title.strip(), category=payload.category.strip(), content=payload.content.strip(), updated_at=datetime.now(UTC))
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "title": doc.title, "category": doc.category, "content": doc.content, "updated_at": doc.updated_at}


@app.get("/api/conversations")
def list_conversations(db: Db, limit: int = Query(default=30, ge=1, le=100)):
    conversations = db.scalars(select(Conversation).order_by(Conversation.created_at.desc()).limit(limit)).all()
    return [{"id": item.id, "customer_name": item.customer_name, "subject": item.subject, "status": item.status, "created_at": item.created_at, "message_count": len(item.messages)} for item in conversations]


@app.get("/api/conversations/{conversation_id}")
def conversation_detail(conversation_id: str, db: Db):
    item = db.get(Conversation, conversation_id)
    if not item:
        raise HTTPException(404, "Conversation not found")
    return {"id": item.id, "customer_name": item.customer_name, "subject": item.subject, "status": item.status, "messages": [{"id": msg.id, "role": msg.role, "content": msg.content, "helpful": msg.helpful, "created_at": msg.created_at} for msg in item.messages]}


@app.post("/api/chat")
def chat(payload: ChatInput, db: Db):
    query = payload.message.strip()
    if not query:
        raise HTTPException(422, "Message cannot be blank")
    conversation = db.get(Conversation, payload.conversation_id) if payload.conversation_id else None
    if payload.conversation_id and not conversation:
        raise HTTPException(404, "Conversation not found")
    if not conversation:
        conversation = Conversation(customer_name=payload.customer_name.strip() or "Guest", subject=query[:72])
        db.add(conversation)
        db.flush()
    history = [{"role": msg.role, "content": msg.content} for msg in conversation.messages[-8:]]
    user_message = Message(conversation_id=conversation.id, role="user", content=query)
    db.add(user_message)
    documents = db.scalars(select(KnowledgeDocument)).all()
    sources = retrieve(query, documents)
    try:
        reply = answer_with_llm(query, history, sources)
        if reply is None:
            if sources:
                snippets = "\n\n".join(f"{source['passage']}" for source in sources[:2])
                reply = f"Here’s what our help center says:\n\n{snippets}\n\nWould you like help with anything else?"
            else:
                reply = "I couldn't find that in the current help center. I can connect you with a support specialist to make sure you get the right answer."
    except APIError:
        db.rollback()
        raise HTTPException(502, "The AI provider is unavailable. Please retry or use the human handoff path.")
    db.add(Message(conversation_id=conversation.id, role="assistant", content=reply))
    db.commit()
    return {"conversation_id": conversation.id, "reply": reply, "sources": sources, "provider": "llm" if os.getenv("OPENAI_API_KEY", "").strip() else "grounded-demo"}


@app.post("/api/messages/{message_id}/feedback")
def message_feedback(message_id: int, payload: FeedbackInput, db: Db):
    message = db.get(Message, message_id)
    if not message or message.role != "assistant":
        raise HTTPException(404, "Assistant message not found")
    message.helpful = payload.helpful
    db.commit()
    return {"id": message.id, "helpful": message.helpful}


@app.patch("/api/conversations/{conversation_id}")
def update_conversation(conversation_id: str, status: str, db: Db):
    if status not in {"open", "resolved"}:
        raise HTTPException(422, "Status must be open or resolved")
    item = db.get(Conversation, conversation_id)
    if not item:
        raise HTTPException(404, "Conversation not found")
    item.status = status
    db.commit()
    return {"id": item.id, "status": item.status}


@app.get("/api/analytics")
def analytics(db: Db):
    total = db.scalar(select(func.count()).select_from(Conversation)) or 0
    open_count = db.scalar(select(func.count()).select_from(Conversation).where(Conversation.status == "open")) or 0
    docs = db.scalar(select(func.count()).select_from(KnowledgeDocument)) or 0
    helpful = db.scalar(select(func.count()).select_from(Message).where(Message.helpful.is_(True))) or 0
    rated = db.scalar(select(func.count()).select_from(Message).where(Message.helpful.is_not(None))) or 0
    since = datetime.now(UTC) - timedelta(days=7)
    recent = db.scalar(select(func.count()).select_from(Conversation).where(Conversation.created_at >= since)) or 0
    return {"conversations": total, "open_conversations": open_count, "knowledge_articles": docs, "helpful_rate": round(helpful / rated * 100) if rated else 0, "last_7_days": recent, "ai_enabled": bool(os.getenv("OPENAI_API_KEY", "").strip())}

