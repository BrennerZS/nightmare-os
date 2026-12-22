# ADR 0001: airootfs holds only files no package owns

Status: accepted. Archiso copies airootfs before packages are installed, and pacman keeps existing backup files as `.pacnew`. A package-owned file placed in airootfs would silently win or lose depending on flags. Decision: package-owned files are patched after installation by a build-time pacman hook (`image-finalize`) that fails loudly when its anchors are missing. Consequence: upstream layout changes break the build instead of weakening the image.
