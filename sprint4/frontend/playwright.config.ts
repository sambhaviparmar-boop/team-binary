import { defineConfig, devices } from '@playwright/test'
import { constants, existsSync, statSync, accessSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, isAbsolute, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const configDirectory = dirname(fileURLToPath(import.meta.url))
const frontendDirectory = resolve(configDirectory)
const backendDirectory = resolve(configDirectory, '../backend')
const pythonOverride = process.env.FREIGHTIQ_BACKEND_PYTHON?.trim().replace(/^("|')|("|')$/g, '')
const defaultPython = join(backendDirectory, '.venv', process.platform === 'win32' ? 'Scripts' : 'bin', process.platform === 'win32' ? 'python.exe' : 'python')

function backendPythonPath() {
  const candidate = pythonOverride ? resolve(pythonOverride) : defaultPython
  if (pythonOverride && !isAbsolute(pythonOverride)) {
    throw new Error('FREIGHTIQ_BACKEND_PYTHON must be an absolute path to the Sprint 4 backend virtual-environment interpreter.')
  }
  if (!existsSync(candidate) || !statSync(candidate).isFile()) {
    throw new Error(`Sprint 4 backend Python interpreter was not found at the configured path. Run the Sprint 4 setup first.`)
  }
  if (process.platform !== 'win32') accessSync(candidate, constants.X_OK)
  return candidate
}

function quoteCommandPath(value: string) {
  if (process.platform === 'win32') return `"${value}"`
  return `'${value.replaceAll("'", "'\\''")}'`
}

const backendPython = backendPythonPath()

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.pw.ts',
  fullyParallel: false,
  retries: 0,
  reporter: [['list']],
  outputDir: join(tmpdir(), 'freightiq-phase7-playwright'),
  use: {
    baseURL: 'http://127.0.0.1:5174',
    browserName: 'chromium',
    acceptDownloads: true,
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: `${quoteCommandPath(backendPython)} -m uvicorn app.main:app --host 127.0.0.1 --port 8010`,
      cwd: backendDirectory,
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
      cwd: frontendDirectory,
      url: 'http://127.0.0.1:5174',
      env: { VITE_API_BASE_URL: 'http://127.0.0.1:8010' },
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
})
