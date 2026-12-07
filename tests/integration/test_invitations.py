import pytest

from app.models.audit_log import AuditLog
from app.models.membership import Membership
from tests.helpers import headers, invite, join_as, register_and_login
from app.models.membership import MembershipRole


def auth(session):
    return {"Authorization": f"Bearer {session['access']}"}


def mine(client, session):
    response = client.get("/invitations/mine", headers=auth(session))
    assert response.status_code == 200, response.text
    return response.json()


def accept(client, session, invitation_id):
    return client.post(f"/invitations/{invitation_id}/accept", headers=auth(session))


def my_orgs(client, session):
    return {(o["name"], o["role"]) for o in client.get("/organizations", headers=auth(session)).json()}


@pytest.fixture
def owner(client):
    return register_and_login(client, email="owner@example.com", org="Acme")


# --- inviting -----------------------------------------------------------------

def test_the_answer_is_the_same_whether_the_email_has_an_account_or_not(client, owner):
    register_and_login(client, email="has@example.com", org="Own")

    with_account = invite(client, owner, "has@example.com")
    without_account = invite(client, owner, "nobody@example.com")

    assert with_account.status_code == without_account.status_code == 202
    assert with_account.json().keys() == without_account.json().keys() == {"id"}


@pytest.mark.parametrize(
    "actor, role, expected",
    [
        ("owner", "owner", 202),
        ("owner", "admin", 202),
        ("admin", "member", 202),
        ("admin", "admin", 403),  # nobody grants a role at or above their own, except the owner
        ("admin", "owner", 403),
        ("member", "member", 403),
    ],
)
def test_who_can_invite_which_role(client, owner, actor, role, expected):
    sessions = {
        "owner": owner,
        "admin": join_as(client, owner, MembershipRole.admin, email="admin@example.com"),
        "member": join_as(client, owner, MembershipRole.member, email="member@example.com"),
    }
    assert invite(client, sessions[actor], "new@example.com", role).status_code == expected


def test_an_invitation_without_a_role_grants_the_least_one(client, owner):
    response = client.post("/invitations", json={"email": "new@example.com"}, headers=headers(owner))
    assert response.status_code == 202

    new = register_and_login(client, email="new@example.com", org="Own")

    assert ("Acme", "member") in my_orgs(client, new)


def test_one_pending_invitation_per_email_but_an_accepted_one_does_not_block_another(client, owner):
    user = register_and_login(client, email="u@example.com", org="Own")
    assert invite(client, owner, "u@example.com").status_code == 202
    assert invite(client, owner, "U@example.com").status_code == 409  # same email, any case

    [pending] = mine(client, user)
    assert accept(client, user, pending["id"]).status_code == 204
    assert client.delete(f"/members/{user['user_id']}", headers=headers(owner)).status_code == 204

    # Only pending invitations are unique (a partial index), so a former member
    # can be invited again.
    assert invite(client, owner, "u@example.com").status_code == 202


def test_the_audit_keeps_the_role_never_the_email(client, db_session, owner):
    invite(client, owner, "secret@example.com", "admin")

    entry = db_session.query(AuditLog).filter(AuditLog.action == "invitation.created").one()
    assert entry.metadata_ == {"role": "admin"}


# --- path 1: no account yet, the invitation applies at registration ------------

def test_registering_an_invited_email_joins_the_organization_with_the_invited_role(client, owner):
    assert invite(client, owner, "New@Example.com", "admin").status_code == 202

    new = register_and_login(client, email="new@example.com", org="Own")

    assert my_orgs(client, new) == {("Acme", "admin"), ("Own", "owner")}
    assert client.get("/tasks", headers=headers({**new, "org_id": owner["org_id"]})).status_code == 200
    assert mine(client, new) == []


def test_an_invitation_from_a_deleted_organization_is_neither_listed_nor_applied(client, db_session, owner):
    # GET /organizations hides deleted organizations anyway, so check the rows.
    existing = register_and_login(client, email="u@example.com", org="Other")
    invite(client, owner, "u@example.com")
    invite(client, owner, "new@example.com")
    deleted = client.request("DELETE", "/organization", json={"confirm_name": "Acme"}, headers=headers(owner))
    assert deleted.status_code == 204

    register_and_login(client, email="new@example.com", org="Own")

    assert mine(client, existing) == []
    assert db_session.query(Membership).filter_by(organization_id=owner["org_id"]).count() == 1  # the owner


# --- path 2: an existing account sees and accepts it in the app ----------------

def test_an_existing_user_sees_the_invitation_and_accepting_it_grants_access(client, owner):
    user = register_and_login(client, email="u@example.com", org="Own")
    invite(client, owner, "u@example.com", "admin")

    [invitation] = mine(client, user)
    assert (invitation["organization_name"], invitation["role"]) == ("Acme", "admin")
    assert client.get("/tasks", headers=headers({**user, "org_id": owner["org_id"]})).status_code == 403

    assert accept(client, user, invitation["id"]).status_code == 204

    assert client.get("/tasks", headers=headers({**user, "org_id": owner["org_id"]})).status_code == 200
    assert mine(client, user) == []


def test_nobody_sees_or_accepts_an_invitation_to_another_email(client, owner):
    invited = register_and_login(client, email="invited@example.com", org="Own")
    other = register_and_login(client, email="other@example.com", org="Other")
    invite(client, owner, "invited@example.com")
    [invitation] = mine(client, invited)

    assert mine(client, other) == []
    assert accept(client, other, invitation["id"]).status_code == 404
    assert ("Acme", "member") not in my_orgs(client, other)


def test_accepting_twice_makes_one_membership_and_one_audit_entry(client, db_session, owner):
    """Sequential, so this proves the pending-only lookup, not the FOR UPDATE wait."""
    user = register_and_login(client, email="u@example.com", org="Own")
    invite(client, owner, "u@example.com")
    [invitation] = mine(client, user)

    assert accept(client, user, invitation["id"]).status_code == 204
    assert accept(client, user, invitation["id"]).status_code == 404

    assert db_session.query(Membership).filter_by(user_id=user["user_id"]).count() == 2  # own org + Acme
    assert db_session.query(AuditLog).filter(AuditLog.action == "invitation.accepted").count() == 1


def test_accepting_into_an_organization_you_already_belong_to_is_a_409(client, owner):
    member = join_as(client, owner, MembershipRole.member, email="m@example.com")
    invite(client, owner, "m@example.com")
    [invitation] = mine(client, member)

    assert accept(client, member, invitation["id"]).status_code == 409
