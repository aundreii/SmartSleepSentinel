import { test, expect, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { resolve } from 'node:path';
import { readFileSync } from 'node:fs';

async function completeBaseline(page: Page) {
  await expect(page.getByRole('heading', { name: 'Before you start: your baseline profile' })).toBeVisible();
  await page.getByLabel('Age (if birthdate is not provided)', { exact: true }).fill('21');
  await page.getByLabel('Gender',{exact:true}).selectOption('Non-binary');
  for (const label of ['Smoking status','Caffeine use','Alcohol use']) await page.getByLabel(label,{exact:true}).selectOption('Occasionally');
  await page.getByLabel('Physical activity level',{exact:true}).selectOption('Somewhat');
  await page.getByRole('checkbox',{name:'Monday',exact:true}).check();
  await page.getByLabel('Monday start time').fill('22:00');
  await page.getByLabel('Monday end time').fill('06:00');
  await expect(page.getByText('Ends the following day.')).toBeVisible();
  await page.getByRole('checkbox',{name:'I have reviewed my baseline answers and left unknown measurements blank.'}).check();
  await page.screenshot({path:'test-results/baseline-'+page.viewportSize()!.width+'.png',fullPage:true});
  await page.getByRole('button', {name:'Save baseline and continue'}).click();
}

async function completeOnboarding(page: Page) {
  await completeBaseline(page);
  await expect(page.getByRole('heading', { name: 'Before you start: your sleep assessments' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Save assessments and continue' })).toBeDisabled();
  for (let i = 1; i <= 8; i++) await page.getByRole('combobox', { name: new RegExp('^ESS question ' + i + ':') }).selectOption('1');
  for (let i = 1; i <= 7; i++) await page.getByRole('combobox', { name: new RegExp('^ISI question ' + i + ':') }).selectOption('1');
  await page.getByRole('button', { name: 'Save assessments and continue' }).click();
}

async function verificationLink(page: import('@playwright/test').Page) {
  const account = await page.request.get('/api/auth/me');
  expect(account.ok()).toBeTruthy();
  const {email} = await account.json();
  const message = await page.request.get('/api/test/verification-link', {params: {email}});
  expect(message.ok()).toBeTruthy();
  return (await message.json()).location as string;
}

async function registerVerified(page: import('@playwright/test').Page, options: {data: object}) {
  const response = await page.request.post('/api/auth/register', options);
  if (response.status() === 201) {
    const location = await verificationLink(page);
    const verified = await page.request.post('/api/auth/verify-email', {data: {token: location.split('=')[1]}});
    expect(verified.status()).toBe(200);
  }
  return response;
}

async function verifySignupInBrowser(page: import('@playwright/test').Page) {
  await expect(page.getByRole('heading', {name: 'Check your email', exact: true})).toBeVisible();
  const location = await verificationLink(page);
  await page.goto(location);
  await page.getByRole('button', {name: 'Verify email', exact: true}).click();
}

test('public homepage, navigation and account entry points adapt to the viewport', async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Good nights. Brighter tomorrows.' })).toBeVisible();
  await expect(page.locator('.sidebar')).toHaveCount(0);
  await expect(page.getByText('Alex Morgan')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Log your sleep' })).toHaveCount(0);
  await expect(page.locator('.landing-hero-copy')).toHaveCSS('opacity', '1');
  const featureIntro = page.locator('.feature-intro');
  await expect(featureIntro).toHaveClass(/reveal-pending/);
  await featureIntro.scrollIntoViewIfNeeded();
  await expect(featureIntro).not.toHaveClass(/reveal-pending/);
  await expect(featureIntro).toHaveCSS('opacity', '1');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(page.locator('.reveal-pending')).toHaveCount(0);
  await expect(page.locator('.landing-hero-copy')).toHaveCSS('animation-name', 'none');
  if (testInfo.project.name === 'desktop') await page.setViewportSize({ width: 1920, height: 1080 });
  await page.evaluate(() => window.scrollTo(0, 0));
  const hero = await page.locator('.landing-hero').boundingBox();
  expect(hero!.width).toBeGreaterThan(page.viewportSize()!.width * 0.85);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({ path: `test-results/${testInfo.project.name}-homepage.png`, fullPage: true });
  await page.getByRole('link', { name: 'See how it works' }).click();
  await expect(page).toHaveURL(/#how-it-works$/);
  await page.locator('summary').filter({ hasText: 'Who can see my sleep information?' }).click();
  await expect(page.getByText('Other users cannot access your records.', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Super Admin access', exact: true }).last().click();
  await expect(page.getByRole('heading', { name: 'Super Admin Log In' })).toBeVisible();
  await page.getByRole('button', { name: 'Back to home', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('button', { name: 'Log In', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible();
  await page.getByRole('button', { name: 'Close dialog' }).click();
  await page.setViewportSize({ width: 844, height: 390 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  expect(errors).toEqual([]);
});

test('registration, password toggle, persistent sleep log and report', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Start your sleep journey' }).click();
  const consentDialog = page.getByRole('dialog', {name: 'Privacy notice'});
  await consentDialog.getByRole('checkbox', {name: /I consent/}).check();
  await consentDialog.getByRole('button', {name: 'Agree and continue'}).click();
  await page.getByLabel('Surname', {exact: true}).fill('Test');
  await page.getByLabel('Given name', {exact: true}).fill('Jamie');
  await page.getByLabel('Email address').fill(`sleep-${Date.now()}@example.com`);
  await page.getByLabel('Password', { exact: true }).fill('restful-test-password');
  await page.getByLabel('Confirm password').fill('restful-test-password');
  await page.getByRole('button', { name: 'Show password' }).first().click();
  await expect(page.getByLabel('Password', { exact: true })).toHaveAttribute('type', 'text');
  await page.getByRole('dialog').getByRole('button', { name: 'Create account', exact: true }).click();
  await verifySignupInBrowser(page);
  await completeOnboarding(page);
  await expect(page.getByRole('heading', { name: 'A new day, Jamie.' })).toBeVisible();
  await expect(page.locator('.stat-top').first()).toHaveCSS('font-size', /1[45]px/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.getByRole('button', { name: 'Log your sleep', exact: true }).click();
  await page.getByLabel('Anything on your mind?').fill('Evening walk and a book.');
  await page.getByRole('button', { name: 'Save sleep log' }).click();
  await expect(page.getByText('Your sleep log has been saved.')).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'A new day, Jamie.' })).toBeVisible();
  await expect(page.getByText('7h 45m').first()).toBeVisible();
  await page.getByRole('button', { name: 'Quality', exact: true }).click();
  await expect(page.locator('.chart').getByText('5/5', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Bedtime', exact: true }).click();
  await expect(page.locator('.chart').getByText('00:00', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Duration', exact: true }).click();
  if (await page.getByRole('button', { name: 'Open menu' }).isVisible()) await page.getByRole('button', { name: 'Open menu' }).click();
  await page.getByRole('button', { name: 'Reports', exact: true }).click();
  await page.getByRole('button', { name: 'Submit report', exact: true }).click();
  await expect(page.getByText('Your report is now available to the Super Admin.')).toBeVisible();
  await page.getByRole('button', { name: /14-day sleep report/ }).click();
  await expect(page.getByText('Evening walk and a book.')).toBeVisible();
  await page.getByRole('button', { name: 'Close dialog' }).click();
  await page.getByRole('button', { name: 'Log out', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Good nights. Brighter tomorrows.' })).toBeVisible();
  await expect(page.locator('.sidebar')).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Good nights. Brighter tomorrows.' })).toBeVisible();
});

test('session restoration does not flash a dashboard and opens the admin workspace', async ({ page }) => {
  await page.route('**/api/auth/me', async route => {
    await new Promise(resolve => setTimeout(resolve, 900));
    await route.fulfill({ json: { id: 1, name: 'Test Admin', email: 'admin@example.com', role: 'admin' } });
  });
  for (const endpoint of ['/logs', '/reports', '/admin/users']) {
    await page.route(`**/api${endpoint}*`, route => route.fulfill({ json: [] }));
  }
  await page.route('**/api/admin/summary', route => route.fulfill({ json: { users: 0, logs: 0, reports: 0, pending: 0 } }));
  await page.goto('/');
  await expect(page.getByRole('status')).toContainText('Getting things ready');
  await expect(page.locator('.sidebar')).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Care, with a clearer view.' })).toBeVisible();
  await expect(page.locator('.landing')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Log your sleep' })).toHaveCount(0);
  if (await page.getByRole('button', { name: 'Open menu' }).isVisible()) await page.getByRole('button', { name: 'Open menu' }).click();
  await page.getByRole('button', { name: 'Users', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'User directory' })).toBeVisible();
});

async function signInBrowserAdmin(page: import('@playwright/test').Page) {
  const credentials = { email: `admin-${randomUUID()}@example.com`, password: `test-only-${randomUUID()}` };
  const code = execFileSync(resolve('../backend/.venv/Scripts/python.exe'), [resolve('tests/seed_admin.py')], { input: JSON.stringify(credentials), encoding: 'utf8' }).trim();
  await page.goto('/');
  await page.getByRole('button', { name: 'Super Admin access', exact: true }).last().click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('heading', { name: 'Super Admin Log In' })).toBeVisible();
  await dialog.getByLabel('Email address').fill(credentials.email);
  await dialog.getByLabel('Password', { exact: true }).fill(credentials.password);
  await dialog.getByLabel('Authenticator code').fill(code);
  await dialog.getByRole('button', { name: 'Log In', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Care, with a clearer view.' })).toBeVisible();
}

test('Super Admin login opens the real admin dashboard and persists on refresh', async ({ page }, testInfo) => {
  await signInBrowserAdmin(page);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Care, with a clearer view.' })).toBeVisible();
  await expect(page.locator('.stat-top').first()).toHaveCSS('font-size', /1[45]px/);
  await expect(page.locator('.page-heading p')).toHaveCSS('font-size', '16px');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({ path: `test-results/${testInfo.project.name}-admin-readable.png`, fullPage: true });
  if (await page.getByRole('button', { name: 'Open menu' }).isVisible()) await page.getByRole('button', { name: 'Open menu' }).click();
  await page.getByRole('button', { name: 'Users', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'User directory' })).toBeVisible();
  if (await page.getByRole('button', { name: 'Open menu' }).isVisible()) await page.getByRole('button', { name: 'Open menu' }).click();
  await page.getByRole('link', { name: 'Smart Sleep Sentinel home' }).click();
  await expect(page.getByRole('heading', { name: 'Good nights. Brighter tomorrows.' })).toBeVisible();
  await expect(page).toHaveURL(/#home$/);
  await expect(page.getByRole('button', { name: 'Log In', exact: true })).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Dashboard', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Dashboard', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Care, with a clearer view.' })).toBeVisible();
  await expect(page).toHaveURL(/#dashboard$/);
  await page.getByRole('button', {name: 'Log out', exact: true}).click();
  await page.getByRole('dialog', {name: 'Log out of Smart Sleep Sentinel?'}).getByRole('button', {name: 'Log out', exact: true}).click();
  await expect(page.getByRole('heading', { name: 'Good nights. Brighter tomorrows.' })).toBeVisible();
});

test('Super Admin can analyze and download model results', async ({page}, testInfo) => {
  await signInBrowserAdmin(page);
  if (await page.getByRole('button', { name: 'Open menu' }).isVisible()) await page.getByRole('button', { name: 'Open menu' }).click();
  await page.getByRole('button', { name: 'Data analysis', exact: true }).click();
  await expect(page.getByText('Select your Excel workbook or CSV')).toBeVisible();
  await expect(page.getByText('Model connected: Hybrid XGBoost + EBM', { exact: true })).toBeVisible({ timeout: 30000 });
  const [header, ...rows] = readFileSync(resolve('../backend/tests/fixtures/model_smoke.csv'), 'utf8').trim().split(/\r?\n/);
  const csv = [header, ...Array.from({ length: 21 }, (_, i) => rows[i % rows.length])].join('\n');
  await page.getByLabel('Dataset file').setInputFiles({ name: 'model_smoke.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) });
  await expect(page.getByText('model_smoke.csv', { exact: false })).toBeVisible();
  await expect(page.getByText('Change file', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Analyze dataset', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Analysis complete.*21 records/ })).toBeVisible();
  await expect(page.getByText('Page 1 of 2', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByText('Page 2 of 2', { exact: true })).toBeVisible();
  const downloading = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download results', exact: true }).click();
  expect((await downloading).suggestedFilename()).toBe('sleep-model-results.csv');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({ path: `test-results/${testInfo.project.name}-csv-picker.png`, fullPage: true });
});


test('profile and assessment inputs persist in the connected workbook', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Start your sleep journey' }).click();
  const consentDialog = page.getByRole('dialog', {name: 'Privacy notice'});
  await consentDialog.getByRole('checkbox', {name: /I consent/}).check();
  await consentDialog.getByRole('button', {name: 'Agree and continue'}).click();
  await page.getByLabel('Surname', {exact: true}).fill('Tester');
  await page.getByLabel('Given name', {exact: true}).fill('Workbook');
  await page.getByLabel('Email address').fill(`workbook-${randomUUID()}@example.com`);
  await page.getByLabel('Password', { exact: true }).fill('workbook-test-password');
  await page.getByLabel('Confirm password').fill('workbook-test-password');
  await page.getByRole('dialog').getByRole('button', { name: 'Create account', exact: true }).click();
  await verifySignupInBrowser(page);
  await completeOnboarding(page);
  await expect(page.getByRole('heading', { name: 'A new day, Workbook.' })).toBeVisible();
  const openRecords = async () => {
    if (await page.getByRole('button', { name: 'Open menu' }).isVisible()) await page.getByRole('button', { name: 'Open menu' }).click();
    await page.getByRole('button', { name: 'Profile & assessments', exact: true }).click();
  };
  await openRecords();
  await page.getByLabel('Birthdate', { exact: true }).fill('2005-03-14');
  await page.getByLabel('Height (cm)').fill('170');
  await page.getByLabel('Weight (kg)').fill('65');
  await page.getByRole('checkbox', {name:'I have reviewed my baseline answers.'}).check();
  await page.getByRole('button', { name: 'Save profile', exact: true }).click();
  await expect(page.getByText('Profile saved to your workbook.')).toBeVisible();
  await page.getByLabel('ISI score', { exact: true }).fill('8');
  await page.getByLabel('ESS score', { exact: true }).fill('5');
  await page.getByLabel('Remarks', { exact: true }).fill('Workbook persistence check');
  await page.getByRole('button', { name: 'Save assessment', exact: true }).click();
  await expect(page.getByText('Assessment saved to your workbook.')).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'A new day, Workbook.' })).toBeVisible();
  await openRecords();
  await expect(page.getByLabel('Birthdate', { exact: true })).toHaveValue('2005-03-14');
  await expect(page.getByLabel('Height (cm)')).toHaveValue('170');
  await expect(page.getByLabel('Gender',{exact:true})).toHaveValue('Non-binary');
  await expect(page.getByLabel('Monday start time')).toHaveValue('22:00');
  await expect(page.getByLabel('Monday end time')).toHaveValue('06:00');
  await expect(page.getByRole('cell', { name: 'Workbook persistence check', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.getByRole('button', { name: 'Log your sleep', exact: true }).click();
  await page.getByLabel('Screen time before bed (minutes)').fill('45');
  await page.getByLabel('Stress level (0-10)').fill('4');
  await page.getByLabel('Alcohol (servings)').fill('0.5');
  await page.getByLabel('Physical activity (minutes)').fill('30');
  await page.getByRole('button', { name: 'Save sleep log', exact: true }).click();
  await expect(page.getByText('Your sleep log has been saved.')).toBeVisible();
  await page.getByRole('button', { name: 'Log your sleep', exact: true }).click();
  await expect(page.getByLabel('Screen time before bed (minutes)')).toHaveValue('45');
  await expect(page.getByLabel('Alcohol (servings)')).toHaveValue('0.5');
});


test('new users must finish ESS and ISI before entering the workspace', async ({ page }) => {
  const response = await registerVerified(page, { data: {notice_version:'2',health_consent:true, name: 'Assessment Newcomer', email: `onboarding-${randomUUID()}@example.com`, password: 'onboarding-test-password' } });
  expect(response.status()).toBe(201);
  await page.goto('/#dashboard');
  await completeBaseline(page);
  await expect(page.getByRole('heading', { name: 'Before you start: your sleep assessments' })).toBeVisible();
  await expect(page.locator('.sidebar')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Save assessments and continue' })).toBeDisabled();
  expect((await page.request.get('/api/logs')).status()).toBe(428);
  await page.getByRole('combobox', { name: /^ESS question 1:/ }).selectOption('0');
  await expect(page.getByRole('button', { name: 'Save assessments and continue' })).toBeDisabled();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Before you start: your sleep assessments' })).toBeVisible();
  await expect(page.getByRole('combobox', { name: /^ESS question 1:/ })).toHaveValue('');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  for (let i=1;i<=8;i++) await page.getByRole('combobox',{name:new RegExp('^ESS question '+i+':')}).selectOption('1');
  for (let i=1;i<=7;i++) await page.getByRole('combobox',{name:new RegExp('^ISI question '+i+':')}).selectOption('1');
  await page.getByRole('button',{name:'Save assessments and continue'}).click();
  await expect(page.getByRole('heading', { name: 'A new day, Assessment.' })).toBeVisible();
  const assessments = await (await page.request.get('/api/assessments')).json();
  expect(assessments.some((r: { ess_score: number; isi_score: number; record_type: string }) => r.record_type === 'questionnaire' && r.ess_score === 8 && r.isi_score === 7)).toBeTruthy();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'A new day, Assessment.' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Before you start: your sleep assessments' })).toHaveCount(0);
});


test('connected workbook analysis builds model inputs from fourteen saved logs', async ({page}) => {
  test.setTimeout(90000);
  const email = 'diary-'+randomUUID()+'@example.com';
  const registered = await registerVerified(page,{data:{notice_version:'2',health_consent:true,name:'Diary Analysis',email,password:'diary-test-password'}});
  const user = await registered.json();
  expect(registered.status()).toBe(201);
  expect((await page.request.put('/api/profile',{data:{age:30,gender:'Female',height_cm:170,weight_kg:65,baseline_confirmed:true}})).status()).toBe(200);
  expect((await page.request.post('/api/onboarding',{data:{ess_answers:Array(8).fill(1),isi_answers:Array(7).fill(1)}})).status()).toBe(200);
  for(let i=0;i<14;i++){
    const d=new Date(); d.setDate(d.getDate()-i);
    const day=[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
    expect((await page.request.put('/api/logs',{data:{date:day,bedtime:'23:00',wake_time:'07:00',latency:30,awakenings:1,quality:4,sleepiness:2,naps:0,caffeine:1}})).status()).toBe(200);
  }
  const schema=await (await page.request.get('/api/model-inputs')).json();
  expect((await page.request.put('/api/model-inputs',{data:{answers:Object.fromEntries(schema.questions.map((q:{key:string})=>[q.key,1]))}})).status()).toBe(200);
  await page.request.post('/api/auth/logout');
  const credentials={email:'diary-admin-'+randomUUID()+'@example.com',password:'diary-admin-password'};
  const code = execFileSync(resolve('../backend/.venv/Scripts/python.exe'), [resolve('tests/seed_admin.py')], {input: JSON.stringify(credentials), encoding: 'utf8'}).trim();
  expect((await page.request.post('/api/auth/login',{data:{...credentials,mfa_code:code}})).status()).toBe(200);
  await page.goto('/#dashboard');
  await expect(page.getByRole('heading',{name:'Care, with a clearer view.'})).toBeVisible();
  if(await page.getByRole('button',{name:'Open menu'}).isVisible()) await page.getByRole('button',{name:'Open menu'}).click();
  await page.getByRole('button',{name:'Data analysis',exact:true}).click();
  await expect(page.getByText('Model connected: Hybrid XGBoost + EBM',{exact:true})).toBeVisible({timeout:45000});
  await page.getByRole('combobox').selectOption(String(user.id));
  await page.getByRole('button',{name:'Analyze saved records',exact:true}).click();
  await expect(page.getByRole('heading',{name:/Analysis complete.*1 records/})).toBeVisible();
  await expect(page.getByText('All model inputs came from saved answers', {exact:false})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy();
});


test('weekly tracker marks only successfully saved logs and persists on refresh', async ({page},testInfo)=>{
  const r=await registerVerified(page,{data:{notice_version:'2',health_consent:true,name:'Calendar Tester',email:'calendar-'+randomUUID()+'@example.com',password:'calendar-test-password'}});
  expect(r.status()).toBe(201);
  await page.request.put('/api/profile',{data:{age:25,baseline_confirmed:true}});
  await page.request.post('/api/onboarding',{data:{ess_answers:Array(8).fill(0),isi_answers:Array(7).fill(0)}});
  await page.goto('/#dashboard');
  const tracker=page.getByRole('region',{name:'Weekly sleep log tracker'});
  await expect(tracker).toBeVisible();
  const today=await page.evaluate(()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');});
  await tracker.getByRole('button',{name:today+': No log',exact:true}).click();
  await page.route('**/api/logs',async route=>{
    if(route.request().method()==='PUT') await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:'Excel workbook is busy. Please retry.'})});
    else await route.continue();
  });
  await page.getByRole('button',{name:'Save sleep log',exact:true}).click();
  await expect(page.getByText('Excel workbook is busy. Please retry.')).toBeVisible();
  await expect(tracker.getByRole('button',{name:today+': No log',exact:true})).toHaveCount(1);
  await page.unroute('**/api/logs');
  await page.getByRole('button',{name:'Save sleep log',exact:true}).click();
  await expect(tracker.getByRole('button',{name:today+': Log saved',exact:true})).toBeVisible();
  await page.reload();
  await expect(tracker.getByRole('button',{name:today+': Log saved',exact:true})).toBeVisible();
  await tracker.getByRole('button',{name:'Previous week',exact:true}).click();
  await expect(tracker.getByRole('button',{name:/: No log$/})).toHaveCount(7);
  await tracker.getByRole('button',{name:'Next week',exact:true}).click();
  const upcoming=tracker.getByRole('button',{name:/: Upcoming$/});
  for(let i=0;i<await upcoming.count();i++) await expect(upcoming.nth(i)).toBeDisabled();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy();
  await tracker.screenshot({path:'test-results/'+testInfo.project.name+'-weekly-tracker.png'});
});


test('prediction questions save answers and show missing-input readiness',async({page})=>{
 const credentials={name:'Model Inputs',email:'model-inputs-'+randomUUID()+'@example.com',password:'model-inputs-password'};
 expect((await registerVerified(page,{data:{...credentials,notice_version:'2',health_consent:true}})).status()).toBe(201);
 await page.request.put('/api/profile',{data:{age:30,gender:'Female',height_cm:170,weight_kg:65,baseline_confirmed:true}});
 await page.request.post('/api/onboarding',{data:{ess_answers:Array(8).fill(1),isi_answers:Array(7).fill(1)}});
 await page.goto('/#dashboard');
 await expect(page.getByRole('heading',{name:'A new day, Model.'})).toBeVisible();
 async function open(){
  if(await page.getByRole('button',{name:'Open menu'}).isVisible()) await page.getByRole('button',{name:'Open menu'}).click();
  await page.getByRole('button',{name:'Profile & assessments',exact:true}).click();
 }
 await open();
 const section=page.locator('section').filter({has:page.getByRole('heading',{name:'Prediction questions',exact:true})});
 await expect(section.getByText('Prediction inputs need attention',{exact:true})).toBeVisible();
 const schema=await (await page.request.get('/api/model-inputs')).json();
 for(const q of schema.questions){
  if(q.options.length) await section.getByLabel(q.label,{exact:true}).selectOption('1');
  else await section.getByLabel(q.label,{exact:true}).fill('1');
 }
 await section.getByRole('checkbox').check();
 await section.getByRole('button',{name:'Save prediction answers',exact:true}).click();
 await expect(section.getByText('Additional prediction inputs complete',{exact:true})).toBeVisible();
 await expect(section.getByText('Calculated modified MEQ score: 22',{exact:true})).toBeVisible();
 await page.reload();
 await expect(page.getByRole('heading',{name:'A new day, Model.'})).toBeVisible();
 await open();
 await expect(section.getByText('Additional prediction inputs complete',{exact:true})).toBeVisible();
 await section.getByLabel('Race/ethnicity represented in the training study',{exact:true}).selectOption('-1');
 await section.getByRole('checkbox').check();
 await section.getByRole('button',{name:'Save prediction answers',exact:true}).click();
 await expect(section.getByText('Prediction inputs need attention',{exact:true})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy();
});


test('diary displays linked ESS ISI scores and monitoring progress',async({page})=>{
  const email='diary-scores-'+randomUUID()+'@example.com';
  await registerVerified(page,{data:{notice_version:'2',health_consent:true,name:'Diary Scores',email,password:'diary-scores-password'}});
  await page.request.put('/api/profile',{data:{age:30,gender:'Female',baseline_confirmed:true}});
  await page.request.post('/api/onboarding',{data:{ess_answers:Array(8).fill(1),isi_answers:Array(7).fill(2)}});
  await page.goto('/#dashboard');
  await expect(page.getByText('Prediction diary: 0 valid logged days')).toBeVisible();
  await page.getByRole('button',{name:'How did you sleep?'}).click();
  await expect(page.getByText('Questionnaire indicators',{exact:true})).toBeVisible();
  await expect(page.getByText(/ESS: 8\/24.*ISI: 14\/28/)).toBeVisible();
  await page.getByRole('button',{name:'Save sleep log',exact:true}).click();
  await expect(page.getByText('Prediction diary: 1 valid logged days')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Prediction diary: 1 valid logged days')).toBeVisible();
  const logs=await (await page.request.get('/api/logs')).json();
  expect(logs[0].ess_score).toBe(8);expect(logs[0].isi_score).toBe(14);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy();
});


test('required prediction questions follow ESS ISI including race ethnicity',async({page})=>{
 const email='required-inputs-'+randomUUID()+'@example.com';
 await registerVerified(page,{data:{notice_version:'2',health_consent:true,name:'Required Inputs',email,password:'required-input-password'}});
 await page.request.put('/api/profile',{data:{name:'Required Inputs',age:25,baseline_confirmed:true}});
 await page.goto('/#dashboard');
 for(let i=1;i<=8;i++)await page.getByRole('combobox',{name:new RegExp('ESS question '+i+':')}).selectOption('1');
 for(let i=1;i<=7;i++)await page.getByRole('combobox',{name:new RegExp('ISI question '+i+':')}).selectOption('1');
 await page.getByRole('button',{name:'Save assessments and continue'}).click();
 await expect(page.getByRole('heading',{name:'Before you start: your prediction questions'})).toBeVisible();
 expect((await page.request.get('/api/logs')).status()).toBe(428);
 const schema=await (await page.request.get('/api/model-inputs')).json();
 expect(schema.questions.length).toBe(15);
 await expect(page.getByRole('combobox',{name:'Race/ethnicity represented in the training study'})).toBeVisible();
 for(const q of schema.questions){if(q.options.length)await page.getByLabel(q.label,{exact:true}).selectOption('1');else await page.getByLabel(q.label,{exact:true}).fill('1');}
 await page.getByRole('checkbox').check();
 await page.getByRole('button',{name:'Save answers and enter workspace'}).click();
 await expect(page.getByRole('button',{name:'View my predictions',exact:true})).toBeVisible();
 await page.reload();
 await expect(page.getByRole('button',{name:'View my predictions',exact:true})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
});

test('privacy notice and data requests are available before sleep onboarding', async ({page}) => {
  await page.goto('/');
  await page.getByRole('button', {name: 'Privacy notice', exact: true}).click();
  await expect(page.getByRole('heading', {name: 'Automated predictions'})).toBeVisible();
  await page.getByRole('button', {name: 'Close dialog'}).click();

  await page.getByRole('button', {name: 'Start your sleep journey'}).click();
  const consentDialog = page.getByRole('dialog', {name: 'Privacy notice'});
  await expect(consentDialog.getByRole('heading', {name: 'How long we keep it'})).toBeVisible();
  await expect(page.getByLabel('Surname', {exact: true})).toHaveCount(0);
  await consentDialog.getByRole('button', {name: 'Agree and continue'}).click();
  await expect(consentDialog).toBeVisible();
  await consentDialog.getByRole('checkbox', {name: /I consent/}).check();
  await consentDialog.getByRole('button', {name: 'Agree and continue'}).click();

  const signup = page.getByRole('dialog', {name: 'Start your sleep journey'});
  await signup.getByLabel('Surname', {exact: true}).fill('Browser Test');
  await signup.getByLabel('Given name', {exact: true}).fill('Privacy');
  await signup.getByLabel('Email address').fill('privacy-' + randomUUID() + '@example.com');
  await signup.getByLabel('Password', {exact: true}).fill('privacy-browser-password');
  await signup.getByLabel('Confirm password').fill('privacy-browser-password');
  await signup.getByRole('button', {name: 'Create account', exact: true}).click();
  await verifySignupInBrowser(page);

  await expect(page.getByRole('heading', {name: 'Baseline profile', exact: true})).toBeVisible();
  await expect(page.getByLabel(/full name|surname|given name/i)).toHaveCount(0);
  const account = await page.request.get('/api/auth/me');
  expect(await account.json()).toMatchObject({name: 'Privacy Browser Test'});

  await page.getByRole('button', {name: 'Privacy and data rights', exact: true}).click();
  const privacy = page.getByRole('dialog', {name: 'Privacy notice'});
  await privacy.getByLabel('Request type').selectOption('correction');
  await privacy.getByLabel('Details (optional)').fill('Please review my account details.');
  await privacy.getByRole('button', {name: 'Submit privacy request'}).click();
  await expect(privacy.getByText(/· Correction/)).toBeVisible();
  await expect(privacy.getByText(/· Submitted/)).toBeVisible();
});

test('verified users can recover their account from an emailed link', async ({page}) => {
  const email = 'recover-' + randomUUID() + '@example.com';
  const signUp = await registerVerified(page, {data: {
    name: 'Recovery Test', email, password: 'original-test-password',
    notice_version: '2', health_consent: true,
  }});
  expect(signUp.status()).toBe(201);
  await page.request.post('/api/auth/logout');

  await page.goto('/');
  await page.getByRole('button', {name: 'Log In', exact: true}).click();
  await page.getByRole('button', {name: 'Forgot password?'}).click();
  await page.getByLabel('Account email').fill(email);
  await page.getByRole('button', {name: 'Send reset link'}).click();
  const recovery = page.getByRole('dialog', {name: 'Recover your account'});
  await expect(recovery.getByRole('status')).toContainText('eligible for recovery');

  const emailLink = await page.request.get('/api/test/reset-link', {params: {email}});
  expect(emailLink.status()).toBe(200);
  await page.goto((await emailLink.json()).location);
  const reset = page.getByRole('dialog', {name: 'Reset your password'});
  await reset.getByLabel('New password', {exact: true}).fill('updated-test-password');
  await reset.getByLabel('Confirm new password').fill('updated-test-password');
  await reset.getByRole('button', {name: 'Save new password'}).click();
  await expect(reset.getByRole('status')).toContainText('Your password was reset.');
  const login = await page.request.post('/api/auth/login', {data: {email, password: 'updated-test-password'}});
  expect(login.status()).toBe(200);
});

test('signed-in users change passwords through their verified account email', async ({page}) => {
  const email = 'change-' + randomUUID() + '@example.com';
  const registration = await registerVerified(page, {data: {
    name: 'Password Change Test', email, password: 'original-test-password',
    notice_version: '2', health_consent: true,
  }});
  expect(registration.status()).toBe(201);
  expect((await page.request.put('/api/profile', {data: {age: 25, baseline_confirmed: true}})).ok()).toBeTruthy();
  expect((await page.request.post('/api/onboarding', {data: {
    ess_answers: Array(8).fill(0), isi_answers: Array(7).fill(0),
  }})).ok()).toBeTruthy();
  const schema = await (await page.request.get('/api/model-inputs')).json();
  expect((await page.request.put('/api/model-inputs', {data: {
    answers: Object.fromEntries(schema.questions.map((question: {key: string}) => [question.key, 1])),
  }})).ok()).toBeTruthy();

  await page.goto('/#dashboard');
  const mobileMenu = page.getByRole('button', {name: 'Open menu'});
  if (await mobileMenu.isVisible()) await mobileMenu.click();
  await page.getByRole('button', {name: /Password Change Test/}).click();
  await page.getByRole('button', {name: 'Change password', exact: true}).click();
  const change = page.getByRole('dialog', {name: 'Change password'});
  await expect(change.getByText(email, {exact: true})).toBeVisible();
  await expect(change.getByRole('textbox')).toHaveCount(0);
  await change.getByRole('button', {name: 'Send change link'}).click();
  await expect(change.getByRole('status')).toContainText('Check your account email');

  const emailLink = await page.request.get('/api/test/reset-link', {params: {email}});
  expect(emailLink.ok()).toBeTruthy();
  await page.goto((await emailLink.json()).location);
  const reset = page.getByRole('dialog', {name: 'Reset your password'});
  await reset.getByLabel('New password', {exact: true}).fill('updated-test-password');
  await reset.getByLabel('Confirm new password').fill('updated-test-password');
  await reset.getByRole('button', {name: 'Save new password'}).click();
  await expect(reset.getByRole('status')).toContainText('Your password was reset.');
  expect((await page.request.get('/api/auth/me')).status()).toBe(401);
  await reset.getByRole('button', {name: 'Close dialog'}).click();
  await expect(page.getByRole('button', {name: 'Log In', exact: true})).toBeVisible();
});
