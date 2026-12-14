# Account security

Configure a real SMTP relay using TLS (STARTTLS or implicit SSL). The application never sends mail unless configured and requested. One-time codes are HMAC-protected, expire after 15 minutes, allow five attempts and are consumed once. Verification and reset choose a fresh password and invalidate previous customer sessions. The CI suite mocks delivery; live SMTP acceptance is still required. Add reverse proxy rate limits and email abuse monitoring.

Enroll staff on the authorized VPS using docker compose run --rm maintenance python manage.py staff-mfa EMAIL. Copy the secret privately into the authenticator; do not log it or commit it. Docker defaults to requiring MFA. TOTP accepts a narrow time window and rejects replay; resetting an authenticator requires authorized maintenance access. Existing staff must enroll before enabling the new release. Manual customer verification remains for verified B2B processes only; independently establish email control AND ownership of the actual account before approving.

The staff role can read TOTP secrets for validation but cannot change them; protect DB access and backups. Use an external identity provider or encrypted MFA storage for higher assurance deployments. Account code requests send no passwords and contain no links with secrets.
