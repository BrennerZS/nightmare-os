# Modules

Status values: PARTIAL means code exists and is tested offline, not on a real image. PLANNED means no code.

| Module | Status | Code | CLI |
| --- | --- | --- | --- |
| shell | PARTIAL | shell/src/nightmare_shell | none yet |
| security | PARTIAL | security/src/nightmare_security | `nightmare-ops sec` |
| development | PARTIAL | development/src/nightmare_dev | `nightmare-ops dev`, `nightmare-ops tools` |
| government, intelligence, forensics, industrial, labs, gnss, soc, gaming, store | PARTIAL | modules/src/nightmare_modules | `nightmare-ops <module>` |
| ai-future | PARTIAL (no model) | ai-future/src/nightmare_ai | `nightmare-ai` |

The module directories other than the three with their own `src` hold only a README because their code lives in `modules/src/nightmare_modules`; each README names the file and CLI.

Not yet present: separate RECON, AUDIT, REDLAB and DEFENSE tools, Identity Console, enterprise console sections.
