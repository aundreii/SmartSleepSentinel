import { defineConfig, devices } from '@playwright/test';
export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  timeout: 45000,
  use: { baseURL: 'http://127.0.0.1:5188', screenshot: 'only-on-failure', trace: 'retain-on-failure' },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL, viewport: { width: 1440, height: 1100 } } },
    { name: 'android', use: { ...devices['Pixel 7'], channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL } },
    { name: 'iphone', use: { ...devices['iPhone 13'], browserName: 'webkit' } },
    { name: 'tablet', use: { ...devices['iPad (gen 7)'], browserName: 'webkit' } },
  ],
  webServer: [
    { command: '"..\\backend\\.venv\\Scripts\\python.exe" -m uvicorn browser_api:app --app-dir tests --host 127.0.0.1 --port 8100', url: 'http://127.0.0.1:8100/api/health', env: { DATABASE_URL: 'sqlite:///../backend/e2e.db', WORKBOOK_PATH: '../backend/e2e-workbook.xlsx', WORKBOOK_CREATE: '1', ALLOWED_ORIGINS: 'http://127.0.0.1:5188' }, reuseExistingServer: false },
    { command: 'npm run dev -- --port 5188 --strictPort', url: 'http://127.0.0.1:5188', env: { API_TARGET: 'http://127.0.0.1:8100' }, reuseExistingServer: false },
  ],
});
