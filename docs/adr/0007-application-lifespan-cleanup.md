# ADR 0007: Application Lifespan Cleanup

- Status: Accepted
- Date: 2026-07-18

## Context

The initial FastAPI lifespan created a SQLAlchemy Engine, yielded control, and
called `dispose()` only after a normal return from `yield`. An exception inside
the application or `TestClient` context is thrown back into the async context
manager at the yield point, so cleanup after a bare yield can be skipped.

## Decision

- Lifespan-owned resources use local references and `try/finally`.
- The SQLAlchemy Engine is assigned to `app.state` for request dependencies,
  but cleanup calls `dispose()` on the local Engine reference.
- Integration tests exercise both normal health behavior and an exception raised
  directly inside the application's lifespan context.
- The exception-path test uses a real Engine and a wrapped `dispose` spy, and
  asserts exactly one disposal call.
- Task 5 tests run with warnings treated as errors and must report three passing
  tests.

## Consequences

- Database connections are released during normal shutdown and exceptional
  shutdown.
- Later lifespan resources follow the same explicit ownership pattern.
- Tests protect cleanup behavior rather than only successful request behavior.

## Rejected

- Cleanup placed only after a bare `yield`.
- Raising only in the outer `TestClient` body, which performs normal lifespan
  shutdown and does not exercise an exception thrown into the lifespan yield.
- Disposing through a mutable `app.state` reference without retaining local
  ownership.
