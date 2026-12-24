# SECURITY.md — LeetCode Daily

## Security & Privacy Guarantees
- **Least privilege:** Runs strictly in the current interactive user session (`RunLevel Limited`). No administrator privileges required.
- **No credential/cookie harvesting:** Never reads browser cookies, saved passwords, `LEETCODE_SESSION`, `csrftoken`, or browser profiles.
- **No telemetry:** Zero analytics, tracking, crash uploads, or external backends. All history, settings, and logs stay strictly on the local machine under `%LOCALAPPDATA%\LeetCodeDaily\`.
- **TLS verification:** All requests to `https://leetcode.com/graphql/` use `httpx.Client(verify=True, follow_redirects=False)` with standard certificate validation and explicit timeouts.
- **Log redaction:** Local rotating logs (`%LOCALAPPDATA%\LeetCodeDaily\Logs\leetcode_daily.log`) pass through `RedactionFilter`, scrubbing `Authorization: Bearer`, `LEETCODE_SESSION`, `csrftoken`, `cookie`, `password`, and `token` values.
- **User control preserved:** No kiosk mode, screen locking, keyboard hooks, input interception, Task Manager blocking, or anti-termination protection. A confirmed **Emergency Exit** is always available in both the tray menu and the reminder UI.
- **No anti-bot bypass:** Respects HTTP 429 `Retry-After` and provider errors with exponential backoff. Never attempts to bypass CAPTCHA, Cloudflare, or authentication gates.
- **Manual evidence validation:** Imported JSON evidence validates schema, matching username, positive epoch timestamps, and `status == "Accepted"`. Non-accepted attempts are ignored.

## Windows Security Settings
This application never disables or modifies Windows Defender, SmartScreen, firewall rules, or antivirus settings. Because the local PyInstaller build is unsigned, SmartScreen may warn on first execution; keep Windows security enabled and inspect/build from source if desired.

## Dependency Licenses
| Package | License | Purpose |
| --- | --- | --- |
| PySide6 / Shiboken6 | LGPL-3.0 | Native Qt 6 desktop UI |
| httpx | BSD-3-Clause | HTTPS GraphQL client |
| Pydantic | MIT | Data & schema validation |
| platformdirs | MIT | Windows Known Folder data paths |
| tzdata | Apache-2.0 | IANA timezone data (`Asia/Kolkata`) |
| PyInstaller | GPL-2.0 with bootloader exception | Standalone executable packaging |
| pytest / pytest-qt / respx / ruff (dev only) | MIT / BSD | Testing and linting |
