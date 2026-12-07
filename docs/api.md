# API

Amounts are integer cents. `insurance_paid: null` means not known yet, never zero.
Errors are `{code, message}` with fixed text; they never echo submitted values.

Real sign-in is deferred. With `ENVIRONMENT=development` and `DEV_USER_EMAIL` set,
every request acts as that seeded synthetic User; any other environment answers
`401 not_signed_in`, and the app refuses to start with `DEV_USER_EMAIL` outside
development.

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/healthz`, `/readyz` | Liveness; readiness checks the database |
| GET | `/api/session` | The User's email and reachable Entities with role and people |
| GET, POST | `/api/entities/{id}/visits` | List (newest first) or create a visit |
| PUT, DELETE | `/api/entities/{id}/visits/{visit_id}` | Edit or delete; an edit may not drop `you_paid` below what is reimbursed |
| POST | `/api/entities/{id}/visits/{visit_id}/reimbursements` | `{date, source: hsa\|fsa\|insurance, amount, pending}`; 422 `reimbursement_exceeds_paid` or `paid_from_account` |
| DELETE | `/api/entities/{id}/visits/{visit_id}/reimbursements/{rid}` | Remove a reimbursement |
| GET, POST | `/api/entities/{id}/members` | List; the owner adds a member by email (403 for members) |
| DELETE | `/api/entities/{id}/members/{user_id}` | The owner removes a member, or a member leaves |

An Entity or visit the User cannot reach answers 404.
