# Contributing

1. Create a PostgreSQL database for tests, e.g. `governance_test`, and set `TEST_DATABASE_URL`. **The test suite drops and recreates the `public` schema of that database.**
2. `pip install -r backend/requirements-dev.txt && python -m pytest`
3. `cd frontend && npm ci && npm run lint && npm run build`
4. `cd tests/e2e && npm ci && npx playwright install chromium && DATABASE_URL=... npx playwright test governance.spec.ts` (wipes the database named in `DATABASE_URL`).
5. Schema changes: edit `backend/app/models.py`, then `alembic revision --autogenerate -m "..."` in `backend/`; `test_models_and_migration_do_not_drift` fails if they diverge.
6. Keep sample data synthetic. Never commit `.env` or real credentials; CI runs gitleaks over the full history.
7. Changes to scoring, gates or separation of duties need a test in `tests/backend/test_scoring.py` or `test_workflow.py`.
