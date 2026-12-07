import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import record_audit
from app.db.errors import violates
from app.db.session import get_db
from app.deps import get_current_user, require_permission
from app.models.invitation import Invitation, InvitationStatus
from app.models.membership import Membership
from app.models.organization import Organization
from app.models.user import User
from app.routers.members import can_manage
from app.schemas.invitation import InvitationCreate, InvitationCreated, MyInvitationResponse

router = APIRouter(prefix="/invitations", tags=["invitations"])


def pending_for(db: Session, email: str):
    """Pending invitations to this email, in organizations that are not deleted."""
    return (
        db.query(Invitation)
        .join(Organization, Organization.id == Invitation.organization_id)
        .filter(
            Invitation.email == email.lower(),
            Invitation.status == InvitationStatus.pending,
            Organization.deleted_at.is_(None),
        )
    )


def accept_invitation(db: Session, invitation: Invitation, user: User) -> None:
    """Turn a pending invitation into a membership, in the caller's transaction.

    The caller loads the invitation with FOR UPDATE, so a second accept waits,
    then finds it no longer pending (ADR 0009).

    On a 409 it rolls back the whole transaction, including the caller's own
    pending work. Registration can call it only because a brand-new user
    cannot already be a member.
    """
    invitation.status = InvitationStatus.accepted
    membership = Membership(user_id=user.id, organization_id=invitation.organization_id, role=invitation.role)
    db.add(membership)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        if not violates(error, "uq_user_organization"):
            raise
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already a member")
    record_audit(db, membership, "invitation.accepted", "invitation", invitation.id, {"role": invitation.role.value})


@router.post("", response_model=InvitationCreated, status_code=status.HTTP_202_ACCEPTED)
def create_invitation(
    data: InvitationCreate,
    db: Session = Depends(get_db),
    actor: Membership = Depends(require_permission("member.invite")),
):
    """Invite an email, whether or not it has an account.

    The answer is the same either way, so it does not tell the caller which
    emails are registered (ADR 0009).
    """
    if not can_manage(actor, data.role):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot grant this role")

    invitation = Invitation(
        organization_id=actor.organization_id,
        email=data.email.lower(),
        role=data.role,
        invited_by=actor.user_id,
    )
    db.add(invitation)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        if not violates(error, "uq_pending_invitation"):
            raise
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already invited")
    # The role only, never the email: the audit log has no visibility rules.
    record_audit(db, actor, "invitation.created", "invitation", invitation.id, {"role": data.role.value})
    db.commit()
    return InvitationCreated(id=invitation.id)


@router.get("/mine", response_model=list[MyInvitationResponse])
def list_my_invitations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = (
        pending_for(db, user.email)
        .with_entities(Invitation, Organization.name)
        .order_by(Invitation.created_at, Invitation.id)
        .all()
    )
    return [
        MyInvitationResponse(
            id=inv.id, organization_id=inv.organization_id, organization_name=name,
            role=inv.role, created_at=inv.created_at,
        )
        for inv, name in rows
    ]


@router.post("/{invitation_id}/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept(
    invitation_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # Another user's invitation, an accepted one and a missing one are the
    # same 404.
    invitation = (
        pending_for(db, user.email)
        .filter(Invitation.id == invitation_id)
        .with_for_update(of=Invitation)
        .first()
    )
    if invitation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    accept_invitation(db, invitation, user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
