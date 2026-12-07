# Smart Sleep Sentinel

A React + Vite sleep journal and a separate Python FastAPI backend. Visitors see a public homepage with a hero, features, FAQs, and account access. Signing in opens the dashboard for the account's role; signing out returns to the homepage. Dashboards display saved records. Account credentials and sessions use SQLite; application inputs and reports are saved directly in Excel.

## Run locally (Windows PowerShell)

Open two terminals in this project folder.

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open **http://127.0.0.1:5173**. API documentation: **http://127.0.0.1:8000/docs**. Vite proxies `/api` to the backend so cookies use the same browser origin.

Run one frontend server at a time. Port 5173 is fixed: if it is already in use, open the existing site or stop its terminal before restarting. The backend also accepts localhost and 127.0.0.1 on port 5174 for compatibility with an already-running development tab. Other origins require explicit configuration in `ALLOWED_ORIGINS`.

## Create the Super Admin

From `backend`, run:

```powershell
.\.venv\Scripts\python.exe -m app.create_admin
```

Enter the administrator name, email, and a password of at least 12 characters. Password entry is hidden. No default credentials are created. Open **Log In → Super Admin access**. Public registration always creates a normal user. Enroll the new Super Admin in MFA with the security setup below before signing in.

If your existing admin password is rejected, reset it locally from `backend`:

```powershell
.\.venv\Scripts\python.exe -m app.reset_admin_password
```

Enter the existing admin email, then type and confirm a new password of 12 to 128 characters. Password input is hidden. This preserves the account and records and signs out previous sessions. It does not create accounts or promote users.

## Included

- Account registration, password visibility controls, Argon2 password hashing, HTTP-only cookie sessions, logout, and backend role enforcement.
- Daily entries with bedtime, wake-up time, sleep latency, awakenings, quality, daytime sleepiness, naps, caffeine, and notes.
- Daily, 14-day, and rolling 30-day views; trend charts and editable history.
- Report submission saves an immutable snapshot of available entries in the selected period. Admins can view user records and mark reports reviewed.
- Responsive public homepage and protected dashboards, session loading states, validation, empty states, and local SQLite persistence.

Sleep duration is an estimate: elapsed time between bedtime and wake-up (crossing midnight when needed), minus time to fall asleep. It does not deduct time awake during the night because that duration is not collected. The log date is the wake-up date. Reports use the backend's current date; configure its deployment timezone consistently with your users. Missing nights are not filled in.

## Model integration

Super Admin **Data analysis** uses the supplied **Hybrid XGBoost + EBM** pipeline from the 80/20 results bundle. Upload a numeric CSV with the 31 columns in the downloadable template. All required fields must be finite numbers using the original training encodings and units; extra columns are ignored. The limit is 5,000 rows / 2 MB. The previous 13-column synthetic demo is incompatible with this model.

The default artifact directory is `backend/smart_sleep_sentinel_models/80_20` (override with `MODEL_DIR`). Runtime files are `hybrid_xgboost_plus_ebm.pkl`, `selected_features.pkl`, and `class_mapping.pkl`. The full pipeline already contains its fitted preprocessing, so do not preprocess uploads a second time. `hybrid_best_parameters.pkl` is retained for reference; no retraining or parameter overrides run in the app.

The class mapping is 0 = Healthy, 1 = Insomnia, 2 = Hypersomnia Risk, and 3 = Circadian Rhythm Sleep-Wake Disorder Risk. These are experimental model labels, not diagnoses or clinical risk estimates. Uploads, predictions, and class probabilities are saved to the workbook. A Super Admin can optionally link a dataset to a user; otherwise records remain unassigned. Daily journal entries do not supply all required inputs.

From `backend`, install the model runtime and restart:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-model.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The requirements target Python 3.11. Scikit-learn 1.6.1 matches the saved metadata. The XGBoost snapshot records 3.4.1, which was unavailable from the package index; the local integration uses 3.2.0. The existing Windows loader can extract the embedded portable XGBoost model when snapshot loading fails. Successful inference does not establish numerical equivalence to the original training environment; validate against reference predictions before relying on outputs.

Only administrator-installed artifacts are loaded; the browser accepts CSV files, not pickle files. The bundle is cached per worker and identified by a hash of its three runtime files. One inference runs per worker; concurrent requests receive retryable HTTP 429. Replace runtime artifacts together and restart after updates. Missing or incompatible artifacts produce an unavailable status while authentication and journal features continue to work.

## Configuration and deployment

`backend/.env.example` documents environment variables; export them in your shell or hosting platform (the app does not automatically load `.env`). SQLite is created as `backend/sleep.db` when run from that directory. PostgreSQL can be configured with `DATABASE_URL` and its appropriate SQLAlchemy driver.

For a fresh database managed by migrations, set `AUTO_CREATE_TABLES=false` and run `.\.venv\Scripts\python.exe -m alembic upgrade head` from `backend` before starting the API. Local development auto-creates tables by default. If adopting migrations for an existing local database, back it up and verify it matches revision `0001` before stamping it; do not run the initial migration over existing tables.

For a real-data deployment, set APP_ENV=production, enable HTTPS on the public frontend and API, configure SMTP, and maintain encrypted database and workbook backups. See the security setup below.

### Multiple users and growth

User and report lists are paginated (20 rows by default, maximum 100). User search happens on the server. The admin directory returns counts rather than every user's sleep history; a selected user's last 30 days are fetched separately. Overview totals are database aggregates, independent of the current page. Daily saves enforce one entry per user/date, and sessions reside in the account database. Dataset records reside in the workbook.

For a shared deployment, install `requirements-production.txt`, set `DATABASE_URL` to your `postgresql+psycopg://...` connection, run the migrations, and run multiple API workers behind a same-origin HTTPS proxy serving the built frontend. Keep secrets in environment variables. SQLite remains the local-development default; it is not the recommended database for multiple API replicas. This architecture provides a growth path, but production capacity has not been load-tested. Size database connection pools against worker count and database limits. Future large dataset inference should use background jobs with bounded queues rather than running training inside web requests.

## Checks

```powershell
cd frontend
npm run build
```

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

API tests use a temporary database and exercise registration, sessions, user isolation, role restrictions, saved logs, validation, report snapshots, and review status.

Browser checks: from `frontend`, run `npx playwright install chromium webkit` once, then `npx playwright test`. The suite starts isolated test servers on ports 5188 and 8100, uses `backend/e2e.db`, and covers Chromium desktop/Android and WebKit iPhone/iPad, including landscape resizing. Screenshots are written to `frontend/test-results`.

## Direct Excel storage

The configured workbook is `C:\Users\lizan\Downloads\Smart_Sleep_Sentinel_Blank_Website_Dataset_Revised.xlsx`. By default the application resolves this filename under the current Windows user's Downloads folder; set `WORKBOOK_PATH` to override it. The file must already exist. `WORKBOOK_CREATE=1` is reserved for isolated tests or intentionally creating a new empty workbook.

Profiles save to Users_Baseline; daily inputs save to Daily_Sleep_Logs; assessment scores save to Assessment_Records. The Profile & assessments page collects baseline information and completed assessment scores. Remaining daily fields are included in the nightly check-in. Existing account identifiers, names, emails, roles, and saved journal/report records are imported once on startup; unknown historical registration dates are left blank.

Model uploads save their exact numeric features in Model_Ready_Features, including the original source row as JSON, and save labels and probabilities in Prediction_History. Records share feature IDs and batch IDs. Choose a user in Data analysis to link records, or leave test data unassigned. The hybrid pipeline saves up to three local EBM factors for each prediction in the contributing-factor columns and `explanation_json`. These are model-score contributions for the EBM component, not causal effects, diagnoses, or proof that an input caused the outcome. The workbook's risk-level and recommendation cells remain blank. Baseline/journal entries are not automatically translated into training codes: that requires the original feature definitions and encoding rules.

The original five sheets and existing columns are preserved. Additional columns retain account references, birthdate, sleep latency, daytime sleepiness, and prediction traceability. Submitted_Reports and Report_Entries hold immutable submitted snapshots and review status; a hidden _App_State sheet tracks migration. Password hashes and session tokens remain only in the account database.

Writes acquire a cross-process file lock, save a complete temporary workbook beside the original, and replace it atomically. The first change creates a `.before-app.xlsx` backup. Keep the workbook closed in Excel while saving from the app. If it is locked, damaged, missing, or cannot be saved, the app returns an error rather than claiming success. Excel storage is for this local deployment; database scaling instructions above no longer apply to the workbook records.

Tests use separate temporary workbooks. Do not point test servers at the production workbook.


## Required ESS and ISI onboarding

New regular accounts must answer all 8 ESS and 7 ISI items before accessing the workspace. The UI and API enforce this rule. Existing accounts retain access, but linked model predictions require a completed questionnaire for the selected user. Super Admin accounts are exempt from workspace onboarding.

The interface is based on the supplied `Complete Logs of Sleep Disorders-1.pdf`, page 2 (ESS) and page 4 (ISI, referred to as "ISS" in the request). Question labels are adapted for the interface while preserving item order and response values. ESS asks about usual recent life; ISI asks about the last two weeks. ESS sums eight 0-3 responses (0-24); ISI sums seven 0-4 responses (0-28). The ISI range descriptions follow the supplied form and are screening information, not diagnoses.

Responses must be explicit integers; unanswered items, booleans, strings, out-of-range values, and client-supplied totals are rejected. The server stores item responses, calculated totals, questionnaire version, completion time, recall periods, and ISI range in Assessment_Records. Only a valid item-level questionnaire unlocks an account; manually entered historical totals do not. The Profile & assessments screen allows existing users to answer or repeat the questionnaires. Repeated identical answers on the same day reuse the same record.

For a dataset linked to a user, the latest completed questionnaire is captured as supporting evidence. Its ESS total supplies the model's `epslpscl5c` feature, replacing any uploaded value; the remaining 30 inputs are still required. Original uploaded values remain in source_fields_json, while effective inputs and both scores are saved with matching assessment IDs in Model_Ready_Features and Prediction_History. One selected assessment applies to the whole submitted batch; this is not a historical reconstruction of daily scores. Unassigned/test datasets continue using their own CSV values.

The saved model has no ISI-total feature. ISI is shown and preserved alongside model results, but does not alter the classifier's probabilities. Making ISI an additional predictive input requires retraining and validating a model that accepts it; it must not replace chronotype or another unrelated feature.

Scoring and mapping cross-checks: [ESS scoring](https://epworthsleepinessscale.com/about-the-ess/), [ISI validation study](https://pmc.ncbi.nlm.nih.gov/articles/PMC3079939/), [MESA ESS variable guide](https://www.sleepdata.org/datasets/mesa/files/documentation/dataset-descriptions/MESAe5a113SleepQuestionnaire_20140617.pdf).


Baseline setup: Regular users must confirm their baseline profile and complete ESS/ISI before workspace access (including existing accounts). Provide birthdate or age; unknown other fields may remain blank. Height and weight calculate BMI. Profile answers and confirmation are stored in Users_Baseline in the connected workbook. Linked predictions require this setup and store a baseline snapshot alongside the assessment evidence. Baseline snapshots do not replace encoded CSV model features or alter the trained model.


Connected diary analysis: Super Admin selects a user in Data analysis and clicks Analyze saved records. Requires confirmed baseline, ESS/ISI, and one log for each of the most recent 14 calendar dates. Uses age, BMI, ESS and diary timing/duration summaries; applies the supplied 80/20 training-script formulas for shifts, durations and midpoints. Calendar weekday/weekend groups use log date, with circular mean clock times. This diary aggregation is an experimental adaptation, not a validated reproduction of the original survey inputs. Additional inputs are now collected in Prediction questions using the official MESA domains. Missing or unsupported responses block connected diary predictions; they are not imputed. Excel stores raw generated features, imputation field names, source log IDs, dates, and method in input_provenance_json with predictions. CSV uploads retain strict numeric validation. Excel uploads with an empty model sheet and a selected user can use connected diary analysis.


Active model bundle: backend/smart_sleep_sentinel_models/portable_export, imported from model_export_20261005_155254. The loader preserves the fitted preprocessing and EBM, skips the incompatible XGBoost pickle snapshot, and loads the officially exported xgboost_0.ubj with Booster.load_model. SHA-256 checks cover all prediction artifacts. The previous final_results directory is retained for rollback. Selected model: new Hybrid XGBoost + EBM. The directory contains an SHA-256 artifact manifest. Feature order and class mapping match the previous 31-input schema; the Windows dependency block was subsequently resolved and model inference tests passed. The previous 80_20 directory is retained for rollback, not used by default. New training-code equivalence of diary feature engineering has not yet been confirmed.


Prediction questions (mesa-inputs-v1): Users open Profile & assessments to enter race/ethnicity, cigarette-smoking history, last-30-day smoking, usual work pattern, extra-work days per month, weekly nap count, four past-four-week symptom responses, and five modified-MEQ items. Raw answers, validated codes, dates and calculated MEQ are stored in Model_Input_Answers. The last reviewed record is used for 28 days; later predictions request a review. Female/Male baseline values map to MESA 0/1; other responses remain unsupported rather than forced to a training category. Missing BMI, withheld/unsupported demographics or unanswered questions block the saved-diary prediction. Profile and questionnaire data are still saved even when prediction cannot proceed. Existing ISI totals and generic chronotype scores are not substituted for the model-specific questions.
Sources: https://github.com/nsrr/mesa-data-dictionary and https://www.sleepdata.org/datasets/mesa/files/documentation/dataset-descriptions/MESAe5a113SleepQuestionnaire_20140617.pdf . Modified MEQ: reverse-code three time preference items (6 minus response), keep tired5, recode types5 with 1:6, 2:4, 3:2, 4:0, 5:3, then sum only when all five answers exist.

Portable export verification: compare all 256 reference rows from the private export folder before deployment. The reference CSV and probability array are not copied into the application. The export removes the XGBoost serialization compatibility warning without suppressing warnings or retraining the model. This verifies export equivalence, not clinical validity or diary-to-training feature equivalence.


Diary monitoring (14 / 30 logged-day milestones)
- Logged dates do not need to be consecutive. A seven-day block starts on the first diary date or the next diary date after a reset.
- Once a full block has elapsed, four or fewer distinct logged dates invalidate the entire active monitoring period. Zero-log weeks also reset it. Saved history is retained; eligibility is recalculated from diary dates when entries are saved, monitoring is opened, or analysis runs. Correcting/backfilling diary dates can therefore change eligibility.
- The first prediction uses the first 14 valid logged dates; the second uses all first 30. Saving a log automatically attempts the reached milestone. Repeated saves do not duplicate that milestone. Missing inputs block the prediction without losing the saved log; Check milestone prediction retries it after corrections.
- Both weekday and weekend data remain necessary for this trained model. ESS/ISI remain separate questionnaires; each new diary entry stores a snapshot of the latest completed scores and assessment ID. Editing an entry preserves its questionnaire snapshot. Historical entries without snapshots are not assigned fabricated assessment scores.
- Weekly eligibility and reset details are stored in Monitoring_Status; Daily_Sleep_Logs retains all entries and their monitoring status. Existing predictions are historical snapshots, not a diagnosis.


Onboarding: regular users complete baseline, ESS/ISI, then all 15 prediction questions, including race/ethnicity, before workspace access. Not represented / prefer not to say is an explicit answer that permits diary access but blocks model predictions; no category is guessed.

## Privacy notice and data-rights requests

Run Alembic through the latest revision for databases managed by migrations. The app records the current notice version, the full notice presented, and the UTC acceptance time in SQL. Existing regular users see a consent screen before they can enter or use their sleep workspace. They can submit privacy requests from that screen or from Account. Super Admins use Privacy requests to review the queue and update status.

Before collecting real participant data, identify the legal operator, set PRIVACY_CONTROLLER and PRIVACY_CONTACT_EMAIL, confirm the actual backup expiry schedule, and set PRIVACY_BACKUP_RETENTION. Describe any deployment providers that can access records. The notice uses service delivery as the proposed basis for account processing and express consent for the health-data purposes it lists. Confirm these bases and wording for your deployment. When purposes or other material notice content change, update the notice version so users can review it and consent again.

Assign an operator to review requests regularly. Authenticate the requester, record receipt and deadlines, and communicate the outcome securely. For access or corrections, check the SQL account records and the connected workbook for the requested scope, including raw input, predictions, and submitted report snapshots. For deletion, withdrawal or objections, determine and apply the appropriate restrictions, corrections, or removals across the live database, workbook, and backup lifecycle before completing the request. The request queue records status only. It does not export, edit, suspend processing, or delete records automatically. The workbook's before-app copy is a separate backup that must be included in the operator's retention process.

## Signup email verification

All regular users must verify their email before starting or resuming onboarding or using their sleep workspace. Registration sends a single-use link that expires in 24 hours. The link opens the app; users confirm it while signed in to the account they created. Users can request a replacement once per minute. If SMTP delivery fails, the account stays pending and users can retry from the verification screen. Existing users without a recorded verification use Send verification link after signing in. Users who verified under the earlier implementation must confirm once more because that implementation did not store a verification record. Super Admin accounts are provisioned separately and do not go through user onboarding.

Run the latest Alembic migration (0005 or later) for migration-managed deployments. Configure the server environment with APP_PUBLIC_ORIGIN, SMTP_HOST, SMTP_FROM and the relay's SMTP credentials. The sender must be authorized by your relay. Use SMTP_SECURITY=starttls for port 587 or SMTP_SECURITY=ssl for port 465. APP_PUBLIC_ORIGIN must match the public HTTPS frontend origin (HTTP localhost is accepted for local testing). The example environment file lists the settings. Keep the relay password in your deployment's secret store. Restart the backend after configuration.

## Production security and care accounts

- Set APP_ENV=production, APP_PUBLIC_ORIGIN to the public HTTPS frontend origin, and ALLOWED_ORIGINS to explicit HTTPS origins. The API refuses HTTP in this mode, sets HSTS on HTTPS responses, and always marks its session cookie Secure. Serve the built frontend behind the same HTTPS proxy and redirect public HTTP traffic to HTTPS there. If the proxy terminates TLS, keep the backend private and configure Uvicorn to trust forwarded headers only from the proxy address. Configure the proxy to overwrite forwarded client IP and protocol headers with values it has determined. The API uses the resulting client IP for shared SQL login limits alongside the account limit.
- SMTP must be configured in production. Confirm that both signup verification and Forgot password email links open the public app before opening registration. Verified regular users can request a reset from Forgot password or use Change password in Account to send a link to their verified address. A successful password change consumes outstanding links and signs out active sessions. Use the local reset_admin_password command for privileged account recovery and re-enroll the authenticator separately if it was lost.
- From the backend folder, run python -m app.manage_staff enroll ADMIN_EMAIL with the same Python environment and database configuration as the API. In a private terminal, enter the setup key in a time-based authenticator app and confirm the current six-digit code. Before signing in, wait for the next code. Re-enrollment rotates the key and revokes sessions. Protect the account database and its backups with encryption and restricted operator access, since they contain authenticator secrets. Existing admin sessions must sign in again using MFA.
- To provision a care staff account, run python -m app.manage_staff create STAFF_EMAIL, then python -m app.manage_staff enroll STAFF_EMAIL. Run python -m app.manage_staff assign STAFF_EMAIL USER_EMAIL to grant access to a user's diary and submitted reports. Use unassign with the same arguments to revoke it. Care staff sign in through Super Admin access. Super Admins retain workspace-wide access and can run model analyses and handle privacy requests.
- Run python -m app.manage_staff audit --limit 100 to inspect recent audit entries. Entries record the actor, affected account, event, time, and report ID where applicable. They omit sleep notes, passwords, and auth tokens. Restrict direct database and workbook access and manage audit retention and protected backups. Report review records an attempt before touching the workbook and records completion after the save.
- The privacy notice now describes assigned care staff and audit logging. Regular users review its updated version before continuing.

## Install on a phone and receive app updates

Smart Sleep Sentinel is an installable web app. Build the frontend with npm run build from the frontend folder. Deploy frontend/dist to the public HTTPS origin and route /api on that origin to FastAPI. Open the public address in the phone browser and use Install app or Add to Home Screen. Verification and password reset links must use this same public address.

To release an update, build and deploy the frontend again at the same address. Deploy any backend changes to the same API location and apply database migrations when the release requires them. Configure the host to send Cache-Control: no-cache for the frontend HTML and manifest so the browser checks for the latest version. Vite's versioned assets can use long-lived caching. Keep previous build assets available during a rollout if you can, since an open screen may still reference them. At the next online launch or reload, the installed app loads the deployed version. A Git push makes the update available to your host once a deployment workflow is connected.

The installed app requires an internet connection. It registers no service worker and stores no offline copies of sleep records.

## Android APK for testing

The Android package in mobile/android is a signed test app. It opens Smart Sleep Sentinel in its own Android window and connects directly to the HTTPS workspace address entered on first launch. Updates deployed to that address appear when the workspace is reopened or reloaded. Changes to the Android shell require a new APK.

Build on Windows with a JDK, Android SDK API 36, and Android SDK Build Tools 36.0.0. From the project folder, run:

    powershell -ExecutionPolicy Bypass -File mobile/android/build-apk.ps1 -SdkRoot "PATH_TO_ANDROID_SDK" -JavaHome "PATH_TO_JDK"

The output is mobile/android/build/Smart-Sleep-Sentinel.apk and requires Android 8 or later. Use a trusted test HTTPS workspace for the first launch. For a verification or reset email, copy its link and use Open verification or reset link from the app menu. For downloads the Android web view cannot save, use Open in browser.

The build creates a local test signing key. Preserve that key and its password file privately to install later test builds over this one. Store distribution requires a release build and release signing.
