# RCA — Emailed check-in link uses *.emergent.host instead of branded domain

## Symptom
Production staff-credential email contains `https://invest-analytics-24.emergent.host/check-in`. Owner's branded host is `https://finance.masharaskills.com`; every emailed link must use the branded host.

## Scope
Read-only production environment check. No data or config changes made.

## Production environment findings (active run `fd971acd-af62-422c-b1ad-03efd2d61ee2`, metadata_available=true)
1. `CANONICAL_APP_URL` — PRESENT, non-empty, `matches_expected=true` → exact value `https://finance.masharaskills.com`. Correct.
2. `PUBLIC_APP_URL` — PRESENT, non-empty, `matches_expected=true` → exact value `https://invest-analytics-24.emergent.host`. This is the host that leaked into the email.
3. `CHECK_IN_URL` — NOT present in the production secret set.
   `APP_URL` — NOT present in the production secret set.
   Both optional overrides are unset, so the two alert jobs fall through to the branded host as intended.

## Root cause
The production environment is already configured correctly: `CANONICAL_APP_URL=https://finance.masharaskills.com` is set. The leak is because the code change that routes all outbound-link builders through `public_base()` (preferring `CANONICAL_APP_URL`) is only in preview — the active production run still serves the prior image, which built links from `PUBLIC_APP_URL` (= the *.emergent.host default host). Nothing in production env is wrong or missing.

## Fix
- Ship the preview code fix to production via a user-initiated publish/redeploy. Once the new image is live, link builders will use `CANONICAL_APP_URL` and emails will show `https://finance.masharaskills.com`.
- No secret change required: `CANONICAL_APP_URL` is already present and equals the branded host. A hardcoded branded fallback is therefore unnecessary, but harmless if retained.

## Note
Findings are from the ACTIVE run only (list_secrets reads the live run). Secret VALUES were not revealed; `matches_expected` confirms the stored values equal the expected strings supplied.
