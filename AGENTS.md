# MathHub development rules

## Product and architecture
- Follow `docs/MathHub-实施文档.md` and the existing database schema as the source of truth.
- Deliver one documented phase at a time. Current phase: Phase 10 closeout (controller integration tests, resource preview, design audit, admin audit/account management, competition catalogue entries, login throttling, assistant and teacher feedback, deployment wrap-up); preserve the Spring authorization boundary around internal AI calls.
- Keep the frontend on Vue 3 + TypeScript unless an environment constraint requires otherwise. Business APIs will use Spring Boot + MySQL; keep service boundaries explicit.
- Do not add a technology or dependency without a concrete need. Prefer small, maintained open-source components and review their license and fit before reuse.

## Workflow
- Before changing code, inspect the repository state and relevant neighboring files.
- For each change, state the user-visible behavior and acceptance criteria, then make the smallest coherent implementation.
- Preserve API and database contracts; document any necessary changes before implementing them.
- Verify only with commands appropriate to the current phase and report exact results. Never claim a command passed unless it was run successfully.
- Keep credentials and local machine configuration out of tracked files. Use environment variables and checked-in examples.
- Finish each phase with a summary of files, run instructions, migration notes, and verification performed.
