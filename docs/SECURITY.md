# Security

This page describes what the application defends against, how, which tests prove it, and what it does not do. It is a demo-scale project, and the last section is a plain list of its gaps.

## Assets and attackers

What is worth protecting:

- account credentials, and the ability to act as a user;
- candidate profiles (names, experience, skills, locations);
- applications and private messages;
- employers' job data, and the rule that only the owner may change it;
- availability of the service, which runs on one small server.

Who is assumed to attack it:

| Attacker | Can | Cannot |
|---|---|---|
| Anonymous visitor on the internet | Call any public endpoint, send arbitrary bytes, run scripted floods. | Read anything without signing in. |
| Registered user, either role | Hold a valid token, send crafted requests, try ids that are not theirs. | Act outside their role, read other users' data, forge a token. |
| Attacker with a stolen token | Act as that user until the token expires or is logged out. | Change the user's password (there is no password change). |
| Attacker running script in the victim's browser (XSS) | Read what JavaScript on the page can read. | See [the token-storage tradeoff](#where-the-token-lives). |

Out of scope: a compromised host or deployment account, a malicious dependency that passes audit, physical access, and denial of service by a large botnet.

## Threats and controls

| Threat | Control | Where | Tests |
|---|---|---|---|
| **SQL injection** | Only parameterised queries through SQLAlchemy; no SQL is built from strings with user input. Inputs are validated by type, length and character set before reaching a query. | `repositories/`, `schemas/` | `security/test_injection.py`: payloads in query, path, body and login fields never change results or error out. |
| **Cross-site scripting** | The API returns JSON only, with `Content-Type: application/json` and `nosniff`. The frontend never uses `dangerouslySetInnerHTML`, and a lint rule (`react/no-danger`) plus a test that scans the source enforce it. Script payloads submitted as names are stored as plain data and rendered as text. | `frontend/eslint.config.js`, `frontend/src/security.test.js` | `test_script_payloads_are_data_and_never_served_as_html`, the source scan |
| **Broken authentication** | Argon2id password hashes. JWTs signed with HS256, with the algorithm pinned on decode, and `exp`, `sub` and `jti` required. The key comes from the environment, at least 32 characters, and the app refuses to start without it. Logout revokes the token's `jti`. Login errors are identical for an unknown email and a wrong password, and an unknown email still spends hash time so response timing does not give it away. | `core/security.py`, `services/auth.py` | `security/test_authentication.py`: tampered signature, swapped payload, wrong key, `alg: none`, expired, missing expiry, deleted user, logged-out token |
| **Brute force and credential stuffing** | Sign-in and register: 10 per minute per client IP. After 8 wrong passwords an account locks for 15 minutes. | `core/rate_limit.py` | `test_limits.py`: per-IP limit, lock, reset on success |
| **Role escalation** | The role is read from the database on every request, never from the token. Registration accepts only `candidate` and `employer`. Input models reject unknown fields (`extra="forbid"`), so extra fields such as `role` or `employer_id` cannot be mass-assigned. | `routers/deps.py`, `schemas/common.py` | `test_authorization.py`: forged role claim ignored, other-role endpoints return 403, mass assignment blocked |
| **IDOR** (reading or changing another user's data) | Every job lookup for employers filters by the owner. A job you do not own returns 404, identical to one that does not exist, including after it is closed. A candidate can only reach their own profile: there is no endpoint that takes a profile id. | `services/jobs.py`, `routers/candidates.py` | `test_employer_cannot_touch_another_employers_job`, `test_missing_and_forbidden_jobs_look_identical`, `test_no_endpoint_exposes_a_profile_by_id` |
| **Data exposure** | The employer's view of a candidate has no email. Validation errors never echo input. Unexpected errors return a fixed message with no stack trace. The OpenAPI document is checked for secrets. | `schemas/match.py`, `main.py` | `test_employer_view_of_candidates_has_no_contact_data`, `test_unexpected_errors_return_a_generic_message_without_internals`, `test_validation_errors_do_not_reflect_input` |
| **Oversized or abusive input** | Body cap of 100 KB, enforced for chunked uploads too, answered with 413. Every string has a length limit; lists have size limits; `page_size` is capped at 50; passwords above 128 characters are rejected before hashing. | `core/middleware.py`, `schemas/` | `test_limits.py` |
| **Resource exhaustion** | Search and ranking: 60 per minute per user. The shortlist is capped at 1,000 rows. Ids in paths are bounded so an enormous number cannot overflow. | `routers/deps.py`, `routers/jobs.py` | `test_search_is_rate_limited_per_user`, `test_ranking_endpoint_is_rate_limited` |
| **Cross-origin abuse** | CORS allows only the configured origin or origins, never `*` (the settings validator refuses a wildcard), and no credentials. The token travels in a header, not a cookie, so there is no ambient authority for another site to ride on, and CSRF does not apply. | `main.py`, `core/config.py` | `test_cors_*`, `test_wildcard_cors_origin_is_refused` |
| **Clickjacking, sniffing, referrer leaks** | Response headers on every reply from the API: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin`, `Cache-Control: no-store`, and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`. `Strict-Transport-Security` is added in production. The `Server` header is removed. | `core/middleware.py` | `test_headers_and_errors.py` |
| **Spoofed client IP to dodge rate limits** | `X-Forwarded-For` is trusted only for the number of proxies set in `TRUSTED_PROXY_COUNT`, and the address is taken from the right-hand side of the header, where the trusted proxy wrote it. Anything the client put further left is ignored. With the default of 0 the header is ignored completely. | `core/rate_limit.py` | `test_spoofed_forwarded_header_cannot_evade_the_limit_without_a_proxy`, `test_behind_a_proxy_each_real_client_gets_its_own_limit` |
| **Vulnerable dependencies** | CI runs `pip-audit` and `npm audit` on every push. Versions are pinned. | `.github/workflows/ci.yml` | CI |
| **Reading someone else's application or messages** | Every lookup is filtered by the caller's own profile or own jobs; anything else is a 404. | `services/applications.py`, `services/conversations.py` | `test_other_people_cannot_touch_an_application`, `test_outsiders_cannot_see_or_join_a_conversation` |
| **Message spam by an employer** | A conversation can start only with someone who applied or has a required skill of the job, so accounts cannot be messaged by counting up ids. Applying and messaging are limited to 20 a minute per user. Candidates cannot start conversations. | `services/conversations.py` | `test_only_people_who_match_or_applied_can_be_contacted`, `test_applying_and_messaging_are_limited_per_user` |
| **Secrets in the repository** | `.env` is git-ignored; only `.env.example` with placeholders is committed. The seed script contains only the public demo and load-test logins. | `.gitignore` | |

### Frontend response headers

Vercel serves the web app with the headers in `frontend/vercel.json`, including a strict policy:

```text
default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self';
connect-src 'self' https://<api host>; object-src 'none'; base-uri 'none';
form-action 'self'; frame-ancestors 'none'
```

There is no `unsafe-inline` and no `unsafe-eval`: the build output has no inline scripts or styles. The score bar's width is set through the DOM, which this policy allows. This was checked by serving the production build with exactly this policy in a real browser and signing in, searching and rendering results, with no violations reported. `connect-src` must name the API origin, so it has to be edited when the API address is known ([DEPLOYMENT.md](DEPLOYMENT.md)).

### The API documentation page

`/docs` is the one route with a looser policy, because the Swagger UI it serves needs inline scripts and loads its assets from `cdn.jsdelivr.net`. Only `/docs` and `/openapi.json` get it, and a test checks that the rest of the API does not.

## Where the token lives

The browser keeps the access token in `sessionStorage`, with a copy in memory. The alternatives, and why this one:

| Option | Survives reload | Readable by injected script | CSRF risk |
|---|---|---|---|
| Memory only | no (every reload signs out) | only while the page is open | none |
| **`sessionStorage`** (chosen) | yes, until the tab closes | yes | none |
| `localStorage` | yes, across tabs and restarts | yes | none |
| `HttpOnly` cookie | yes | no | yes, needs extra defences |

An `HttpOnly` cookie is the better answer to XSS, but it adds CSRF protection, `SameSite` and credentialed CORS, and it does not work well across two different domains (Vercel and Render) on free hosting. Memory only is the safest for token theft but forces a sign-in on every refresh.

`sessionStorage` is a compromise. If an attacker ever got script running in the page, they could read the token and use it until it expires (60 minutes) or the user logs out. The defences are therefore aimed at making that unlikely: no `dangerouslySetInnerHTML`, React's escaping of all text, a strict CSP that blocks inline script and any script from other origins, a short token lifetime, and logout that revokes the token on the server. `localStorage` is not used, and a test fails the build if it appears in the source.

## Decisions with a cost

**Account lockout can be used against its owner.** Anyone who knows a user's email can send 8 wrong passwords and lock that account for 15 minutes. The alternative is unlimited guessing at one account from many IPs, which a per-IP limit alone does not stop. For a demo the lock is the better trade.

**Registration reveals whether an email exists.** A duplicate email returns 409, which the sign-up form needs in order to say so. Login does not reveal it.

**Not found instead of forbidden.** Returning 404 for a job owned by someone else avoids confirming that it exists. The cost is that the client cannot tell "not yours" from "gone".

**No contact data for employers.** Employers see names, skills and locations but not email addresses. They reach candidates through in-app messages instead. The cost is that a candidate only learns of a message when they next sign in.

## What is not covered

Stated plainly so nobody assumes otherwise:

- **Rate limits and the lockout live in process memory.** They reset when the server restarts, and each worker process counts separately. A deployment with several workers or instances would need a shared store such as Redis. On the single-process demo this is exact.
- **No email verification and no password reset or change.** Accounts are not tied to an inbox. Anyone can register any address.
- **No refresh tokens or multi-device session list.** A token lives until it expires or its owner logs out. Revocation applies per token; expired entries are deleted from the revocation table whenever someone logs out.
- **The demo accounts' passwords are public** (they are in the README). Treat everything on the demo site as public. Do not enter real personal data.
- **Data at rest is not encrypted.** The SQLite file is plain. The host's disk is the protection boundary.
- **TLS is terminated by the host.** The app sends HSTS in production but does not manage certificates.
- **`TRUSTED_PROXY_COUNT` must be correct.** Too high lets a caller choose their own IP for rate limiting; too low makes everyone share the proxy's address. Verify it after deploying ([DEPLOYMENT.md](DEPLOYMENT.md)).
- **No blocking, reporting or moderation of messages.** A candidate cannot block an employer. A real service would need this before opening registration to the public.
- **No audit log** of who changed what, and no alerting.
- **No automated penetration test.** The tests above are written by the author from the threat list. They cover the listed classes of attack, not every possible one. Treat them as a regression suite, not as proof of absence.

## Reporting a problem

This is a portfolio project. If you find a vulnerability, open an issue on the repository without exploit details, or contact the maintainer privately.
