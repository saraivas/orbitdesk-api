import uuid
import enum
from sqlalchemy import Column, String, DateTime, ForeignKey, Enum, Index, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from app.db.base import Base
from app.models.membership import MembershipRole


class InvitationStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"


class Invitation(Base):
    __tablename__ = "invitations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id = Column(UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False)
    email = Column(String, nullable=False)  # lower-cased on the way in
    role = Column(Enum(MembershipRole), nullable=False)
    invited_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    status = Column(Enum(InvitationStatus), nullable=False, default=InvitationStatus.pending)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        # One pending invitation per email and organization; accepted ones do
        # not count, so the same email can be invited again later (ADR 0009).
        Index(
            "uq_pending_invitation", "organization_id", "email",
            unique=True, postgresql_where=text("status = 'pending'"),
        ),
    )
