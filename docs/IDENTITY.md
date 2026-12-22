# Identity and first access

First access in the dev edition: user `Secret`, password `Legion`, shown on the login screen. The password is expired (`lastchg=0`), so the login itself forces a change. The account starts in group `nm-pending` (no privileges). A PAM session hook (`nightmare-owner session-hook`) moves it to `nm-owner` only when the stored hash differs from the shipped one and the new password is not the public one. Any failure leaves the account unprivileged.

Production images ship no default credentials. The wizard (`nightmare-firstrun.service`) runs once on tty1 when no human account exists.

The Owner Console is `sudo nightmare-owner`: `status`, `users list|add|role|lock|unlock|delete`, `mfa enroll|fido2-enroll|status|reset`, `audit show|verify|anchor|export`, `policy`, `session`. The last active owner cannot be demoted, locked or deleted.
