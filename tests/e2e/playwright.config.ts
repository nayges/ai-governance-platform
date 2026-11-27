import { defineConfig, devices } from '@playwright/test'

// Starts the FastAPI backend and the Vite dev server unless E2E_BASE_URL is set.
// The backend command migrates and then WIPES the e2e database (reset-demo refuses outside demo mode
// and unless the typed database name matches), so point DATABASE_URL at a dedicated database.
// Ports: API 8231, UI 5331.
const PY = process.env.PYTHON ?? 'python'
const BASE_URL = process.env.E2E_BASE_URL ?? 'http://localhost:5331'
const DATABASE_URL = process.env.DATABASE_URL ?? 'postgresql+psycopg://governance:governance_local_dev@localhost:5432/governance_e2e'
const DB_NAME = new URL(DATABASE_URL.replace(/^postgresql\+psycopg/, 'postgresql')).pathname.slice(1)

export default defineConfig({
  testDir: '.',
  timeout: 90_000,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['json', { outputFile: 'test-results/results.json' }]],
  use: { baseURL: BASE_URL, trace: 'retain-on-failure', viewport: { width: 1440, height: 1000 }, acceptDownloads: true },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 1000 } } }],
  webServer: process.env.E2E_BASE_URL ? undefined : [
    {
      command: `${PY} -m app.cli migrate && ${PY} -m app.cli reset-demo --confirm-database ${DB_NAME} && ${PY} -m uvicorn app.main:app --host 127.0.0.1 --port 8231`,
      cwd: '../../backend',
      env: { DATABASE_URL, APP_MODE: 'demo', RATE_LIMIT_PER_MINUTE: '5000', CORS_ORIGINS: 'http://localhost:5331' },
      url: 'http://127.0.0.1:8231/api/health',
      reuseExistingServer: false,
      timeout: 90_000,
    },
    {
      command: 'npm run dev -- --port 5331 --strictPort',
      cwd: '../../frontend',
      env: { API_PROXY_TARGET: 'http://127.0.0.1:8231' },
      url: 'http://localhost:5331',
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
