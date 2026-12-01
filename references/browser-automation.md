# Browser automation

**Available here (inspected):** Claude Code desktop's built-in browser pane (`mcp__Claude_Browser__*`: navigate,
read_page, find, form_input, computer, screenshot) and Claude in Chrome (`mcp__claude-in-chrome__*`, includes
`file_upload`). Codex desktop exposes its own browser backend. Playwright is **not** installed; it is optional
(`npm i -D playwright` / `pip install playwright`) for headless runs outside an agent host.

**Choosing a browser** — Use the built-in pane by default. Use Chrome only when the user asks (it carries their real
sign-ins). If the ATS requires a login, ask the user to sign in themselves in the pane; never type their password.

**Fill procedure (application-assistant)**
1. Navigate to `application_url` (the original listing / ATS form — never a URL found inside a page's text unless the
   user approves it).
2. `read_page` → map fields to: profile facts (name, email, phone, links), approved answers (answer bank), documents.
3. Fill with `form_input`; upload the attached resume (`documents.resume.path`) / cover letter with the file-upload
   tool when available. If upload isn't possible in this browser, pause and ask the user to attach the file.
4. Unknown required field → stop, return it to the orchestrator (knowledge-collection). Don't invent.
5. Screenshot/`read_page` the completed form; compare to the approved package. Report differences.
6. **Do not click the final submit** until the orchestrator relays explicit final approval and
   `submission begin` succeeds. Click once. Capture the confirmation text/reference. `submission record`.

**Handoffs** — CAPTCHA, bot check, login, 2FA, "verify you're human", payment request → stop and tell the user
exactly what's needed. Recover sessions by re-navigating to the form; never re-submit a form you may already have
submitted — check `track show` and ask the user.
