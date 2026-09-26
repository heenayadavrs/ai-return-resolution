import enum
import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class CustomerReason(str, enum.Enum):
    not_liked = "not_liked"
    doesnt_fit = "doesnt_fit"
    defective = "defective"
    wrong_item = "wrong_item"


class Verdict(str, enum.Enum):
    auto_approved = "auto_approved"
    seller_fault = "seller_fault"
    needs_review = "needs_review"
    fraud_review = "fraud_review"


class CatalogItem(Base):
    __tablename__ = "catalog_items"

    sku: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(128), nullable=False)
    reference_image_path: Mapped[str] = mapped_column(Text, nullable=False)
    # ViT-B-32 open_clip embedding dim = 512
    reference_embedding = mapped_column(Vector(512), nullable=True)


class ReturnCase(Base):
    __tablename__ = "returns"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sku: Mapped[str] = mapped_column(
        String(64), ForeignKey("catalog_items.sku"), nullable=False, index=True
    )
    customer_reason: Mapped[CustomerReason] = mapped_column(
        Enum(CustomerReason, name="customer_reason"), nullable=False
    )
    image_path: Mapped[str] = mapped_column(Text, nullable=False)
    policy_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False)
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    damage_score: Mapped[float] = mapped_column(Float, nullable=False)
    verdict: Mapped[Verdict] = mapped_column(
        Enum(Verdict, name="verdict"), nullable=False, index=True
    )
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer_action: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewer_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    catalog_item = relationship("CatalogItem")
    audit_events = relationship("AuditEvent", back_populates="return_case")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    return_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("returns.id"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    return_case = relationship("ReturnCase", back_populates="audit_events")
