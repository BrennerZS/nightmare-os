# Security model (phase 1)

* No backdoors and no hidden accounts. The only shipped account is `Secret` in the dev edition, and it is displayed on the welcome screen.
* Root is locked; administration goes through `sudo` for the `nm-owner` and `nm-admin` groups only.
* Roles: owner, admin, operator, analyst, auditor, user; pending (first access) has no privileges. Roles are Unix groups with fixed GIDs 930 to 935 and 939. The auditor reads audit and policy and changes nothing; user has no administrative permission.
* MFA: TOTP (pam_google_authenticator) and FIDO2 (pam_u2f). Each enrolled factor is required at login and at sudo. The Owner Console refuses sensitive operations until a second factor is enrolled and verified recently, and asks for a typed confirmation phrase.
* The audit log is a SHA-256 hash chain; tampering with or truncating it is detected (`nightmare-owner audit verify`, with an optional anchor kept elsewhere).
* Policy files can only tighten the built-in floors; a weaker file stops the console.
* Network: nftables default-deny inbound; sshd is installed but disabled; if enabled, password and root login are off.
* Offensive tools are for own labs and authorized assessments. Nothing here is built to steal credentials, sabotage, or give clandestine access.

Known limits: the dev edition's credentials are public by design; operators and analysts cannot enroll MFA themselves because enrolment needs root; PAM insertion points are matched by anchors and the build fails loudly if the upstream layout changed.

Additional limits: `admin` is root-equivalent through sudo, so the console's RBAC, MFA and audit apply to the console only, not to direct use of shadow-utils by an admin. The audit chain is unkeyed: against someone with root it only helps with an anchor stored off the machine. The console identifies the caller by the kernel login UID (set by pam_loginuid), not by the forgeable SUDO_UID variable.
