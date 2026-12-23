# Design system and handoff

Source of truth: `branding/src/tokens.json` (palette, slogan). The web previews in `shell/web` reuse it as CSS variables; tests fail if a colour outside the palette appears.

## Tokens

Colour: bg #050505, surface #101010, text #F5F5F5, muted #A6A6A6, red #E32636, red-dark #9F1423, orange #FF781F, orange-dark #D95716. Red marks identity and danger, orange marks warning and sample data, white marks success and active state. Never use colour alone: every state also has text.

Text pairs checked by `tests/sovereign/test_console_page.py` (WCAG ratio): white on black or surface 4.5 or more, muted on surface 4.5 or more, orange on surface 4.5 or more, white on red-dark 4.5 or more, black on orange 4.5 or more. White or black text on #E32636 fails 4.5, so the primary button uses red-dark with a red border.

Type: system sans for text, system monospace for data, ids, commands and the wordmark (no web fonts, works offline). Motion: 140 ms feedback, 280 ms view change, 900 ms logo draw-in; reduced motion collapses all to about 1 ms and shows the boot log at once.

Layout: touch targets 44 px, rail navigation that becomes a drawer under 760 px, tables scroll inside their own container, no horizontal page scroll (checked at 360 px).

## Components and states

Button (default, primary, danger, disabled, focus-visible), field, select, chip (partial, planned, sample, ok, bad), stat, table, empty state, confirm dialog (typed phrase plus MFA code). Empty states state what is missing instead of showing invented data.

## Integration points

The pages read all authority from one object, `Auth` (login, isPublic, changePassword, verifyMfa). `PreviewAdapter` is simulated. The real adapter must call `nightmare-owner` and PAM; no other page code changes. Facts (roles, permissions, modules, tiers, policy floors) are embedded by `scripts/gen_console.py`; sample users and audit rows are labelled SAMPLE DATA. Health, sessions, updates and backups show honest empty states until the adapter exists.

## Not done

No review on a real device or screen reader; keyboard order checked only through the scripted flow. The boot narrative in the page is a preview script, not kernel output. The page is not shipped in the ISO.
