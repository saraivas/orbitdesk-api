import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.membership import MembershipRole
from app.schemas.user import Email


class InvitationCreate(BaseModel):
    email: Email
    role: MembershipRole = MembershipRole.member


class InvitationCreated(BaseModel):
    id: uuid.UUID


class MyInvitationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    role: MembershipRole
    created_at: datetime
