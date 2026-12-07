import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr

from app.models.membership import MembershipRole


class InvitationCreate(BaseModel):
    email: EmailStr
    role: MembershipRole = MembershipRole.member


class InvitationCreated(BaseModel):
    id: uuid.UUID


class MyInvitationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    role: MembershipRole
    created_at: datetime
