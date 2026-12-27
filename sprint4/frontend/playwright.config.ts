import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.pw.ts',
  fullyParallel: false,
  retries: 0,
  reporter: [['list']],
  outputDir: '/tmp/freightiq-phase7-playwright',
  use: {
    baseURL: 'http://127.0.0.1:5174',
    browserName: 'chromium',
    acceptDownloads: true,
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: '../backend/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8010',
      cwd: '../backend',
      url: 'http://127.0.0.1:8010/api/v1/health',
      env: {
        FREIGHTIQ_FORECAST_HISTORY_SCHEMA: 'sprint4_test',
        FREIGHTIQ_CORS_ORIGINS: 'http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5174',
      },
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 5174',
      url: 'http://127.0.0.1:5174',
      env: { VITE_API_BASE_URL: 'http://127.0.0.1:8010' },
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
})
