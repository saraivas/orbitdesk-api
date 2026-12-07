# 0009. Pending invitations instead of adding members directly

## Status

Accepted

**Update:** accounts were not lower-cased. `Foo@x.com` and `foo@x.com` could
be two accounts, and the first to register took an invitation sent to that
address. Registration and login now lower-case emails too (one `Email` type
in `app/schemas/user.py`), and a migration lower-cases existing users.

## Context

`POST /members` added an existing account at once and answered `404` for an
email with no account (ADR 0005). Any owner or admin could use that answer to
learn whether an email is registered. It also left no way to invite someone
who has no account yet.

## Decision

**Invitations replace direct adds.** `POST /members` is removed.
`POST /invitations` `{email, role}` stores a pending invitation and answers
`202` with its id, whether the email has an account or not. The
role rules are those of ADR 0005: the owner invites any role, and an admin
invites only `member`. Emails are stored in lower case. The audit entry
`invitation.created` keeps the role, never the email.

**Two ways an invitation becomes a membership:**

- **No account yet:** `POST /auth/register` turns every pending invitation to
  that email into a membership in the same transaction as the new account.
  The new user still gets their own organization.
- **Existing account:** `GET /invitations/mine` lists the pending invitations
  to the caller's email (a client shows them as notifications), and
  `POST /invitations/{id}/accept` turns one into a membership.

Both ways write `invitation.accepted`. An invitation from a deleted
organization is not listed and not applied (ADR 0007). Someone else's
invitation, an accepted one and a missing one are the same `404`. A third
way, a link with a token sent by email, waits for a background worker.

**One pending invitation per email and organization.** A partial unique index
`uq_pending_invitation (organization_id, email) WHERE status = 'pending'`
decides, so two invitations sent at once cannot both pass a read. A
duplicate is a `409`. Accepted invitations do not count, so a former member
can be invited again.

**Accepting once.** The accept path loads the invitation `FOR UPDATE` and
only while it is pending. A second accept therefore waits for the first,
then finds nothing and gets a `404`. Joining an organization the caller
already belongs to is a `409` from `uq_user_organization`. The test covers
two accepts one after the other, not two at the same moment.

## Consequences

**Positive**

- Inviting no longer tells the caller whether an email is registered.
- People without an account can be invited.

**Negative**

- **Registration still reveals registered emails.** `POST /auth/register`
  answers `400 Email already registered`. Closing that needs email
  verification: always answer "check your inbox", and activate the account
  from a link. That depends on the background worker.
- **Emails are not verified.** Whoever registers an invited email first, or
  owns an account with that address, gets the invitation. Until email
  verification exists, an invitation trusts the email an account claims.
- Adding someone takes two steps: an invitation, then registration or
  acceptance.
- Invitations do not expire yet, cannot be declined or revoked, and the
  organization cannot list them. These come in the next pull request.
