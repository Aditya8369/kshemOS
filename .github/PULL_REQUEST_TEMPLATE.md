## Summary
<!-- Describe what this pull request changes and why. -->

Closes #<!-- issue number -->

---

## Type of Change
- [ ] `feat:` New feature or AI agent capability
- [ ] `fix:` Bug fix
- [ ] `refactor:` Code restructuring without changing external behavior
- [ ] `test:` Unit or integration tests
- [ ] `docs:` Documentation updates
- [ ] `ci:` GitHub Actions workflows or build tooling

---

## Dual-Mode & Offline Fallback Verification
- [ ] Verified feature works in **Offline / Client-Side Fallback Mode** (`VITE_API_URL=""`) without paid API keys
- [ ] Verified feature works when connected to the **FastAPI Backend** (`VITE_API_URL=http://localhost:8000`)
- [ ] Not applicable (docs / CI / backend-only change)

---

## Local Quality Checklist
- [ ] `cd frontend && npm run lint` (`oxlint`) passes with zero errors
- [ ] `cd frontend && npm test` (`node --test`) passes
- [ ] `cd frontend && npm run build` compiles cleanly
- [ ] `cd backend && python -m pytest tests` passes

---

## UI Screenshots (if applicable)
<!-- Attach before/after screenshots or screen recordings for Citizen or Officer UI changes. -->