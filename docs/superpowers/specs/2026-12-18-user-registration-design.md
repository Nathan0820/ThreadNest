# Step 1: User registration

## Purpose

Give the social API persistent user accounts, the foundation for login and post ownership. Keep this step small enough to review and understand on its own.

## Approach

Use the existing FastAPI, SQLAlchemy, and PostgreSQL setup. Store accounts locally so the project can add login without introducing an external identity service. A managed identity provider would reduce password-management responsibilities but adds service configuration and a different account lifecycle; local accounts are the proposed choice for this project.

## Behavior

- Add a `users` table with an integer ID, username, email, password hash, and creation timestamp.
- Add `POST /users` accepting username, email, and password. Return HTTP 201 with ID, username, email, and creation timestamp only.
- Usernames contain 3–30 ASCII letters, digits, or underscores and are stored lowercase. Email addresses are validated and stored lowercase. Both have database uniqueness constraints.
- Passwords contain 12–128 characters, are never trimmed, and are stored using Argon2id hashing through a maintained password-hashing library. Neither plaintext passwords nor hashes appear in responses.
- Invalid inputs return HTTP 422. Duplicate username or email returns HTTP 409 with a generic account-conflict message, including when requests race; roll back a failed transaction.
- Give the endpoint explicit request and response schemas and a separate users router, leaving space for later login work.

## Scope and constraints

Preserve current post behavior in this step. Login, tokens, email verification, password recovery, public profile endpoints, and post ownership follow later. Registration alone does not secure the existing post endpoints and is not ready for public deployment.

Use the project's current table-creation mechanism for the new table; introducing migrations is a separate step. Do not reset the existing database or modify existing posts.

## Verification

Exercise registration against an isolated test database: successful creation, normalized identifiers, password hashing and verification, duplicate handling, invalid input, and exclusion of password fields. Do not write test accounts into the developer's PostgreSQL database.
