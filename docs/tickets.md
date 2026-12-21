# Tickets

Tickets added on the Tickets page are live data. Demo tickets come from `seed-demo`, and from chats
started while demo data is shown.

| Action | Rule |
|---|---|
| Assign | Agents can take an unassigned ticket or release their own. Managers can assign anyone who works on tickets. |
| Escalate | Needs a reason. A ticket can be escalated once until its status changes. |
| Resolve | Refused while a refund or cancellation on the ticket is waiting for approval. |
| Reopen | Clears the resolution and the customer's rating. The history keeps the earlier resolution. |
| Reply | Saved on the ticket and **not sent**. If AI was handling the ticket, a person has now taken over. |

Every change is added to the ticket's history with the name of the person who made it. If any part of
a change is refused, none of it is saved.

## Accounts

- Anyone who can open the app may sign up, but cannot sign in until an admin approves them and chooses
  their role. Admins see a number beside Settings. No email is sent, and addresses are not checked.
- Sign-up gives the same answer for an address that is already taken. Someone who then tries to sign
  in could still work out that it was taken. `SIGN_UP_ENABLED=false` turns sign-up off.
- At most 5 sign-ups a minute from one network address, and 200 waiting at once. Behind a proxy,
  everyone shares one address.
- Admins add accounts, change roles and deactivate people. They cannot change their own account, so
  nobody can lock everyone out or give themselves the power to approve refunds.
- Deactivating someone ends their sessions at once. A role change also applies at once.
- Passwords need at least 6 characters, which is short for real customer data. Raise
  `MIN_PASSWORD_LENGTH` before using the app outside a demo.
- Changing your password signs you out everywhere else. Wrong guesses count towards the sign-in lock.
- AI, integration and approval settings are read-only in the app. They are set in `backend/.env`.
