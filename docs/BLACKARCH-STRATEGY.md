# BlackArch strategy

Base: Arch Linux through Archiso, with the official BlackArch repository added to `pacman.conf`. Reference for structure: BlackArch Netinstall and minimal installs. The Full edition is not used as a base, and Kali's APT/DPKG is never mixed with pacman.

Tools are chosen in tiers (`packages/tiers`). Only light command-line tools ship in the ISO; heavy tools, big databases and GUIs are installable on demand. `packages/manifest.json` records, per tool, how its existence and license were established: 6 from the BlackArch PKGBUILD directly, 28 indirectly (members of `blackarch-officials`, which lists official Arch security tools), 29 unverified. Unverified names are checked against the real repositories by `scripts/verify-packages.sh` at build time, and the build stops if one is missing.

Keyring trust: only the four pinned primary-key fingerprints in `config/blackarch-signers.txt` are accepted. `scripts/check-blackarch-drift.sh` compares a clone of the upstream repository with the manifest.

License review needed before redistributing a prebuilt ISO: nmap (Nmap Public Source License, not OSI approved) and Burp Suite (custom license) are the known cases found so far.
