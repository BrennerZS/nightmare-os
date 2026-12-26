"""Assemble an Archiso profile from the repository layers, then validate it.

Sources live in layer directories (core, auth, boot, branding, identity). The assembler
merges them into one profile directory that ``mkarchiso`` can consume:

    <out>/profiledef.sh        generated from config/nightmare.conf
    <out>/packages.x86_64      generated from packages/tiers/*.txt
    <out>/pacman.conf          copied from core/pacman.conf
    <out>/airootfs/...         merged layers + generated passwd/shadow/build-info
    <out>/grub/...             boot/grub + branding/dist/grub
    <out>/syslinux/...         boot/syslinux + branding/dist/syslinux

Rules enforced here because mkarchiso would not:

* mkarchiso copies airootfs with ``cp --no-preserve=ownership,mode``: executable bits are
  NOT kept, so every executable must appear in ``file_permissions``. We check that.
* Two layers may not provide the same file (no silent overrides).
* ``*.in`` files are templates; an unknown ``@PLACEHOLDER@`` is an error.
* The output directory is only ever wiped if it carries our marker file.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from . import credentials as creds
from . import packages as pk
from .config import REPO_ROOT, BuildConfig

MARKER = ".nightmare-profile"
LAYERS = ("core", "auth", "boot", "branding", "identity", "modules", "ai-future", "shell", "security", "development", "desktop", "store")
PLACEHOLDER_RE = re.compile(r"@([A-Z][A-Z0-9_]*)@")
SKIP_NAMES = {".gitkeep", "permissions.txt", ".DS_Store"}
SLOGAN = "NIGHTMARE OS \u2014 BUILD FROM ZERO. ENGINEER EVERYTHING."
PRODUCT = "NIGHTMARE OS"
TAGLINE = "Advanced Operations Platform"
AI_STATUS = "NIGHTMARE AI \u2014 PLANNED / NOT INSTALLED"
HOOK_MARKER = "remove from airootfs!"
PYTHON_PACKAGE_DEST = "airootfs/usr/lib/nightmare/python"
PERM_RE = re.compile(r"^(\d+):(\d+):([0-7]{3,4})$")
PATH_RE = re.compile(r"^/[A-Za-z0-9._/@+-]+$")
LABEL_RE = re.compile(r"^[A-Z0-9_]{1,32}$")


class ProfileError(RuntimeError):
    """The profile cannot be assembled."""


@dataclass(frozen=True)
class Finding:
    level: str  # error | warning
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper()} [{self.code}] {self.message}"


@dataclass
class AssembleResult:
    out_dir: Path
    iso_version: str
    iso_label: str
    package_count: int
    file_count: int
    layer_files: dict[str, int] = field(default_factory=dict)
    credentials_file: Path | None = None
    findings: list[Finding] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "error"]


# --------------------------------------------------------------------------- templates


def render_template(text: str, variables: Mapping[str, str], source: str) -> str:
    def repl(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in variables:
            raise ProfileError(f"{source}: unknown template placeholder @{name}@")
        return variables[name]

    return PLACEHOLDER_RE.sub(repl, text)


def template_variables(cfg: BuildConfig, version: str, date: str, plan: creds.CredentialPlan) -> dict[str, str]:
    dev = plan.mode == "static-dev"
    iso_version = f"{version}.{date}"
    return {
        "NM_PRODUCT": PRODUCT,
        "NM_TAGLINE": TAGLINE,
        "NM_SLOGAN": SLOGAN,
        "NM_AI_STATUS": AI_STATUS,
        "NM_VERSION": version,
        "NM_BUILD_DATE": date,
        "NM_ISO_VERSION": iso_version,
        "NM_ISO_LABEL": iso_label(cfg, date),
        "NM_INSTALL_DIR": cfg.install_dir,
        "NM_EDITION": cfg.edition,
        "NM_EDITION_LABEL": "DEV EDITION" if cfg.edition == "dev" else "PRODUCTION",
        "NM_DEV_USER": creds.DEV_USER if dev else "",
        "NM_DEV_PASSWORD": creds.DEV_PASSWORD if dev else "",
    }


def iso_label(cfg: BuildConfig, date: str) -> str:
    label = f"{cfg.label_prefix}_{date[:6]}"
    if not LABEL_RE.match(label):
        raise ProfileError(f"invalid ISO label {label!r}")
    return label


# --------------------------------------------------------------------------- merging


def layer_sources(root: Path) -> list[tuple[str, Path, str]]:
    """(layer, source directory, destination below the profile root)."""
    entries: list[tuple[str, Path, str]] = []
    for layer in LAYERS:
        entries.append((layer, root / layer / "airootfs", "airootfs"))
    for sub in ("grub", "syslinux"):
        entries.append(("boot", root / "boot" / sub, sub))
        entries.append(("branding", root / "branding" / "dist" / sub, sub))
    entries.append(("branding", root / "branding" / "dist" / "airootfs", "airootfs"))
    return entries


def _merge_tree(
    src: Path,
    dst_root: Path,
    dest_prefix: str,
    variables: Mapping[str, str],
    owners: dict[str, str],
    layer: str,
) -> int:
    count = 0
    for path in sorted(src.rglob("*")):
        if path.name in SKIP_NAMES or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(src)
        is_template = path.suffix == ".in" and not path.is_dir()
        dest_rel = rel.with_suffix("") if is_template else rel
        dest = dst_root / dest_prefix / dest_rel
        key = f"{dest_prefix}/{dest_rel}"
        if path.is_symlink():
            if key in owners:
                raise ProfileError(f"{key} is provided by layers {owners[key]!r} and {layer!r}")
            owners[key] = layer
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(os.readlink(path), dest)
            count += 1
        elif path.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
        else:
            if key in owners:
                raise ProfileError(f"{key} is provided by layers {owners[key]!r} and {layer!r}")
            owners[key] = layer
            dest.parent.mkdir(parents=True, exist_ok=True)
            if is_template:
                text = path.read_text(encoding="utf-8")
                dest.write_text(render_template(text, variables, str(path)), encoding="utf-8")
            else:
                shutil.copyfile(path, dest)
            # Keep the source exec bit only so validate_profile can compare it with file_permissions.
            dest.chmod(0o755 if path.stat().st_mode & stat.S_IXUSR else 0o644)
            count += 1
    return count


def read_permissions(path: Path) -> dict[str, str]:
    """Parse '<absolute image path> <uid>:<gid>:<mode>' lines."""
    perms: dict[str, str] = {}
    if not path.is_file():
        return perms
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2 or not PATH_RE.match(parts[0]) or not PERM_RE.match(parts[1]):
            raise ProfileError(f"{path}:{lineno}: expected '/image/path uid:gid:mode', got {raw!r}")
        if parts[0] in perms:
            raise ProfileError(f"{path}:{lineno}: duplicate permission entry for {parts[0]}")
        perms[parts[0]] = parts[1]
    return perms


# --------------------------------------------------------------------------- generated files


def render_profiledef(
    cfg: BuildConfig,
    iso_version: str,
    label: str,
    perms: Mapping[str, str],
    kernel_params: str = "",
) -> str:
    q = shlex.quote
    lines = [
        "#!/usr/bin/env bash",
        "# shellcheck disable=SC2034",
        "# Generated by scripts/nm.py assemble. Do not edit: change config/nightmare.conf or the layer sources.",
        "",
        f"iso_name={q(cfg.iso_name)}",
        f"iso_label={q(label)}",
        f"iso_publisher={q(cfg.publisher)}",
        f"iso_application={q(cfg.application)}",
        f"iso_version={q(iso_version)}",
        f"install_dir={q(cfg.install_dir)}",
        "bootmodes=(" + " ".join(q(m) for m in cfg.bootmodes) + ")",
        f"arch={q(cfg.arch)}",
        "pacman_conf='pacman.conf'",
        f"airootfs_image_type={q(cfg.airootfs_image_type)}",
        "airootfs_image_tool_options=(" + " ".join(q(o) for o in cfg.airootfs_image_tool_options) + ")",
    ]
    if kernel_params:
        lines.append(f"kernel_params_{cfg.arch}={q(kernel_params)}")
    lines.append("file_permissions=(")
    for path in sorted(perms):
        if not PATH_RE.match(path):
            raise ProfileError(f"unsafe path in file_permissions: {path!r}")
        lines.append(f'  ["{path}"]="{perms[path]}"')
    lines += [")", ""]
    return "\n".join(lines)


def render_passwd_shadow(plan: creds.CredentialPlan, build_day: int) -> tuple[str, str]:
    """Initial /etc/passwd and /etc/shadow. root is always locked (no root password, no autologin)."""
    passwd = ["root:x:0:0:root:/root:/usr/bin/bash"]
    shadow = [f"root:!*:{build_day}::::::"]
    if plan.has_account:
        assert plan.user and plan.password_hash
        gecos = "Nightmare first access (temporary)"
        # Owner decision (2026-12-25): the public first-access account is always usable and a password
        # change is only RECOMMENDED, never forced. It is an administrator (primary group nm-admin,
        # GID 931) with a password that does not expire. Remote login stays denied (sshd DenyUsers).
        passwd.append(f"{plan.user}:x:1000:931:{gecos}:/home/{plan.user}:/usr/bin/bash")
        shadow.append(f"{plan.user}:{plan.password_hash}:{build_day}:0:99999:7:::")
    return "\n".join(passwd) + "\n", "\n".join(shadow) + "\n"


def build_info(
    cfg: BuildConfig,
    version: str,
    date: str,
    comp: pk.Composition,
    plan: creds.CredentialPlan,
    source_commit: str,
) -> dict:
    info: dict = {
        "product": PRODUCT,
        "tagline": TAGLINE,
        "version": version,
        "build_date": date,
        "iso_version": f"{version}.{date}",
        "edition": cfg.edition,
        "tiers": list(comp.tiers),
        "package_count_requested": len(comp.packages),
        "source_commit": source_commit,
        "ai": AI_STATUS,
        "max_iso_bytes": cfg.max_bytes,
    }
    if plan.mode == "static-dev":
        info["first_access"] = {
            "kind": "public-dev-credentials",
            "user": plan.user,
            "password": plan.password,
            "notice": "Public credentials of the development edition. Never use them for remote access.",
            "password_change_required": True,
        }
    elif plan.mode == "individual":
        info["first_access"] = {"kind": "individual-temporary", "user": plan.user, "password_change_required": True}
    else:
        info["first_access"] = {"kind": "first-run-wizard"}
    return info


def git_commit(root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        return "unknown"
    out = proc.stdout.strip()
    return out if proc.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", out) else "unknown"


# --------------------------------------------------------------------------- assemble


def _prepare_out_dir(out_dir: Path, root: Path) -> None:
    out_dir = out_dir.resolve()
    root = root.resolve()
    if out_dir == Path(out_dir.anchor) or out_dir == root or out_dir in root.parents:
        raise ProfileError(f"refusing to use {out_dir} as the profile directory")
    for layer in LAYERS:
        if out_dir == root / layer or (root / layer) in out_dir.parents:
            raise ProfileError(f"profile directory must not be inside a source layer: {out_dir}")
    if out_dir.exists():
        if not out_dir.is_dir():
            raise ProfileError(f"{out_dir} exists and is not a directory")
        if any(out_dir.iterdir()):
            if not (out_dir / MARKER).is_file():
                raise ProfileError(
                    f"{out_dir} is not empty and was not created by this tool (no {MARKER}); refusing to delete it"
                )
            shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / MARKER).write_text("Created by scripts/nm.py assemble. Safe to delete and regenerate.\n", encoding="utf-8")


def install_python_packages(root: Path, out_dir: Path) -> int:
    """Copy identity/src/<package> and modules/src/<package> into the image (standard library only, no pip at build time)."""
    count = 0
    pkg_dirs = []
    for layer in ("identity", "modules", "ai-future", "shell", "security", "development", "desktop", "store"):
        src_root = root / layer / "src"
        if src_root.is_dir():
            pkg_dirs += sorted(p for p in src_root.iterdir() if p.is_dir() and (p / "__init__.py").is_file())
    for pkg_dir in pkg_dirs:
        dest = out_dir / PYTHON_PACKAGE_DEST / pkg_dir.name
        for path in sorted(pkg_dir.rglob("*")):
            if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"} or not path.is_file():
                continue
            target = dest / path.relative_to(pkg_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            target.chmod(0o644)
            count += 1
    return count


def read_kernel_params(root: Path, cfg: BuildConfig) -> str:
    """Common kernel parameters for every boot entry: branding palette for the console + edition."""
    parts: list[str] = []
    brand = root / "branding" / "dist" / "kernel-params.txt"
    if brand.is_file():
        for token in brand.read_text(encoding="utf-8").split():
            if not re.fullmatch(r"[A-Za-z0-9._=,:/-]+", token):
                raise ProfileError(f"{brand}: unsafe kernel parameter {token!r}")
            parts.append(token)
    parts.append(f"nightmare.edition={cfg.edition}")
    return " ".join(parts)


def assemble(
    root: Path,
    out_dir: Path,
    cfg: BuildConfig,
    *,
    version: str = __version__,
    date: str | None = None,
    openssl: str = "openssl",
    credentials_out: Path | None = None,
) -> AssembleResult:
    root = Path(root)
    out_dir = Path(out_dir)
    date = date or time.strftime("%Y%m%d", time.gmtime(int(os.environ.get("SOURCE_DATE_EPOCH", time.time()))))
    if not re.fullmatch(r"\d{8}", date):
        raise ProfileError(f"date must be YYYYMMDD, got {date!r}")

    pkg_dir = root / "packages"
    comp = pk.compose(
        pkg_dir / "tiers",
        cfg.tiers,
        mandatory=pk.parse_package_file(pkg_dir / "mandatory.txt"),
        forbidden=pk.load_patterns(pkg_dir / "forbidden-ai.txt"),
    )
    plan = creds.plan_credentials(cfg.edition, cfg.production_mode, openssl=openssl)
    variables = template_variables(cfg, version, date, plan)
    label = variables["NM_ISO_LABEL"]
    iso_version = variables["NM_ISO_VERSION"]

    _prepare_out_dir(out_dir, root)
    owners: dict[str, str] = {}
    layer_counts: dict[str, int] = {}
    for layer, src, dest in layer_sources(root):
        if src.is_dir():
            layer_counts[layer] = layer_counts.get(layer, 0) + _merge_tree(src, out_dir, dest, variables, owners, layer)

    perms: dict[str, str] = {}
    for layer in LAYERS:
        for perm_file in (root / layer / "permissions.txt", root / layer / "airootfs" / "permissions.txt"):
            for path, mode in read_permissions(perm_file).items():
                if path in perms:
                    raise ProfileError(f"permission entry for {path} appears in more than one layer")
                perms[path] = mode

    airootfs = out_dir / "airootfs"
    airootfs.mkdir(exist_ok=True)
    etc = airootfs / "etc"
    etc.mkdir(exist_ok=True)
    for generated in ("passwd", "shadow"):
        if (etc / generated).exists():
            raise ProfileError(f"etc/{generated} is generated by the assembler and must not be a layer file")
    passwd, shadow = render_passwd_shadow(plan, int(time.mktime(time.strptime(date, "%Y%m%d")) // 86400))
    (etc / "passwd").write_text(passwd, encoding="utf-8")
    (etc / "shadow").write_text(shadow, encoding="utf-8")
    perms["/etc/passwd"] = "0:0:644"
    perms["/etc/shadow"] = "0:0:400"

    (out_dir / "packages.x86_64").write_text(
        comp.render(
            "Generated by scripts/nm.py assemble from packages/tiers. Do not edit.\n"
            f"Tiers: {', '.join(comp.tiers)}"
        ),
        encoding="utf-8",
    )
    pacman_conf = root / "core" / "pacman.conf"
    if not pacman_conf.is_file():
        raise ProfileError("core/pacman.conf is missing")
    shutil.copyfile(pacman_conf, out_dir / "pacman.conf")

    info = build_info(cfg, version, date, comp, plan, git_commit(root))
    info_dir = airootfs / "usr" / "share" / "nightmare"
    info_dir.mkdir(parents=True, exist_ok=True)
    (info_dir / "build-info.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if plan.has_account:
        # Read by the session hook: it grants the owner role only after this hash has been replaced.
        record = {"kind": info["first_access"]["kind"], "user": plan.user, "password_hash": plan.password_hash}
        if plan.mode == "static-dev":
            record["public_password"] = plan.password  # lets the hook notice a re-set to the public password
        (info_dir / "first-access.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        perms["/usr/share/nightmare/first-access.json"] = "0:0:600"
        if plan.mode == "static-dev":
            # Welcome-screen notice for the PUBLIC first-access account (dev edition only; production has none).
            theme_user = airootfs / "usr" / "share" / "sddm" / "themes" / "nightmare" / "theme.conf.user"
            theme_user.parent.mkdir(parents=True, exist_ok=True)
            theme_user.write_text(
                "[General]\nnotice=Primeiro acesso (edicao dev): usuario %s, senha %s. Sao credenciais publicas e sempre disponiveis nesta edicao. Recomendamos trocar a senha (nao e obrigatorio). Nunca use para acesso remoto.\n" % (plan.user, plan.password),
                encoding="utf-8",
            )
    installed = install_python_packages(root, out_dir)
    layer_counts["python-packages"] = installed
    tiers_dest = info_dir / "tiers"  # read by `nightmare-ops tools`
    tiers_dest.mkdir(parents=True, exist_ok=True)
    for tier_file in sorted((root / "packages" / "tiers").glob("*.txt")):
        shutil.copyfile(tier_file, tiers_dest / tier_file.name)
        (tiers_dest / tier_file.name).chmod(0o644)

    kernel_params = read_kernel_params(root, cfg)
    (out_dir / "profiledef.sh").write_text(
        render_profiledef(cfg, iso_version, label, perms, kernel_params), encoding="utf-8"
    )

    cred_file: Path | None = None
    if plan.mode == "individual" and plan.password:
        cred_file = credentials_out or (out_dir.parent / f"{out_dir.name}.credentials.txt")
        cred_file.write_text(
            f"Temporary first-access credentials for this image build (NOT stored in the ISO).\n"
            f"user: {plan.user}\npassword: {plan.password}\n"
            f"The password must be changed at first login; keep this file private.\n",
            encoding="utf-8",
        )
        cred_file.chmod(0o600)

    result = AssembleResult(
        out_dir=out_dir,
        iso_version=iso_version,
        iso_label=label,
        package_count=len(comp.packages),
        file_count=sum(1 for p in out_dir.rglob("*") if p.is_file() or p.is_symlink()),
        layer_files=layer_counts,
        credentials_file=cred_file,
    )
    result.findings = validate_profile(out_dir, cfg, plan)
    return result


# --------------------------------------------------------------------------- validation


def read_profiledef(path: Path) -> dict[str, object]:
    """Source profiledef.sh in bash and return scalars, arrays and the file_permissions map."""
    script = r"""
set -eu
declare -A file_permissions=()
source "$1"
for v in iso_name iso_label iso_publisher iso_application iso_version install_dir arch pacman_conf airootfs_image_type kernel_params_x86_64; do
  if [[ -v $v ]]; then printf 'S\t%s\t%s\n' "$v" "${!v}"; fi
done
for v in bootmodes airootfs_image_tool_options; do
  if [[ -v $v ]]; then
    ref="${v}[@]"
    printf 'A\t%s\t' "$v"
    first=1
    for item in "${!ref}"; do
      if (( first )); then first=0; else printf '\037'; fi
      printf '%s' "$item"
    done
    printf '\n'
  fi
done
for k in "${!file_permissions[@]}"; do printf 'M\t%s\t%s\n' "$k" "${file_permissions[$k]}"; done
"""
    proc = subprocess.run(
        ["bash", "--noprofile", "--norc", "-c", script, "profiledef-reader", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise ProfileError(f"profiledef.sh does not source cleanly: {proc.stderr.strip()}")
    scalars: dict[str, str] = {}
    arrays: dict[str, list[str]] = {}
    perms: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        kind, _, rest = line.partition("\t")
        if kind == "S":
            key, _, value = rest.partition("\t")
            scalars[key] = value
        elif kind == "A":
            key, _, value = rest.partition("\t")
            arrays[key] = value.split("\x1f") if value else []
        elif kind == "M":
            key, _, value = rest.partition("\t")
            perms[key] = value
    return {"scalars": scalars, "arrays": arrays, "perms": perms}


def _is_executable_text(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return fh.read(2) == b"#!"
    except OSError:
        return False


def validate_profile(profile: Path, cfg: BuildConfig, plan: creds.CredentialPlan | None = None) -> list[Finding]:
    """Static checks that mirror mkarchiso's requirements plus the project's security rules."""
    profile = Path(profile)
    out: list[Finding] = []

    def err(code: str, message: str) -> None:
        out.append(Finding("error", code, message))

    def warn(code: str, message: str) -> None:
        out.append(Finding("warning", code, message))

    for name in ("profiledef.sh", "packages.x86_64", "pacman.conf"):
        if not (profile / name).is_file():
            err("missing-file", f"{name} is missing")
    airootfs = profile / "airootfs"
    if not airootfs.is_dir():
        err("missing-airootfs", "airootfs/ is missing")
    if any(f.code.startswith("missing") for f in out):
        return out

    try:
        parsed = read_profiledef(profile / "profiledef.sh")
    except ProfileError as exc:
        err("profiledef", str(exc))
        return out
    scalars: dict[str, str] = parsed["scalars"]  # type: ignore[assignment]
    arrays: dict[str, list[str]] = parsed["arrays"]  # type: ignore[assignment]
    perms: dict[str, str] = parsed["perms"]  # type: ignore[assignment]

    for key in ("iso_name", "iso_label", "iso_publisher", "iso_application", "iso_version", "install_dir", "arch"):
        if not scalars.get(key):
            err("profiledef", f"{key} is not set")
    if scalars.get("install_dir") and not re.fullmatch(r"[a-z0-9]{1,30}", scalars["install_dir"]):
        err("profiledef", "install_dir must match [a-z0-9]{1,30}")
    if scalars.get("iso_label") and not LABEL_RE.match(scalars["iso_label"]):
        err("profiledef", "iso_label must be 1-32 chars of [A-Z0-9_]")
    if scalars.get("arch") != "x86_64":
        err("profiledef", f"arch must be x86_64 (got {scalars.get('arch')!r})")
    if scalars.get("pacman_conf") and not (profile / scalars["pacman_conf"]).is_file():
        err("profiledef", "pacman_conf does not exist")
    if scalars.get("airootfs_image_type") not in {"squashfs", "ext4+squashfs", "erofs"}:
        err("profiledef", f"unsupported airootfs_image_type {scalars.get('airootfs_image_type')!r}")

    bootmodes = arrays.get("bootmodes", [])
    if not bootmodes:
        err("bootmodes", "bootmodes is empty")
    if "uefi.grub" in bootmodes and "uefi.systemd-boot" in bootmodes:
        err("bootmodes", "uefi.grub and uefi.systemd-boot cannot be combined")
    if "bios.syslinux" in bootmodes:
        if not list((profile / "syslinux").glob("*.cfg")):
            err("bootmodes", "bios.syslinux needs at least one syslinux/*.cfg")
    if "uefi.grub" in bootmodes:
        if not (profile / "grub" / "grub.cfg").is_file():
            err("bootmodes", "uefi.grub needs grub/grub.cfg")
        else:
            cfg_text = (profile / "grub" / "grub.cfg").read_text(encoding="utf-8")
            for ref in re.findall(r"/boot/grub/((?:themes|fonts)/[\w./-]+)", cfg_text):  # unicode.pf2 comes from the GRUB memdisk
                if not (profile / "grub" / ref).is_file():
                    err("boot-assets", f"grub.cfg refers to {ref} but the profile has no grub/{ref}")
        if not (profile / "grub" / "loopback.cfg").is_file():
            warn("bootmodes", "grub/loopback.cfg missing: Ventoy/loopback boot will not work")

    # packages
    try:
        names = pk.parse_package_file(profile / "packages.x86_64")
    except pk.PackageListError as exc:
        err("packages", str(exc))
        names = []
    for needed in ("syslinux", "grub", "mkinitcpio-archiso", "linux", "base"):
        if names and needed not in names:
            err("packages", f"required package {needed!r} is not in packages.x86_64")

    # file_permissions
    for path, mode in perms.items():
        if not PERM_RE.match(mode):
            err("permissions", f"{path}: invalid mode string {mode!r}")
        target = airootfs / path.lstrip("/")
        if not (target.exists() or target.is_symlink()):
            err("permissions", f"{path}: listed in file_permissions but not present in airootfs")
        if ".." in Path(path).parts:
            err("permissions", f"{path}: path escapes the image root")
    for path in sorted(airootfs.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = "/" + str(path.relative_to(airootfs))
        wants_exec = bool(path.stat().st_mode & stat.S_IXUSR) or _is_executable_text(path)
        if wants_exec:
            mode = perms.get(rel)
            if mode is None:
                err("exec-bit", f"{rel} is executable/has a shebang but has no file_permissions entry (mkarchiso drops mode bits)")
            else:
                digits = mode.split(":")[-1]
                if not int(digits[-3], 8) & 1:
                    err("exec-bit", f"{rel} has a shebang but mode {mode} is not executable for the owner")

    # templates left unrendered
    for path in sorted(profile.rglob("*")):
        if path.is_file() and not path.is_symlink() and path.stat().st_size < 1_000_000:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            match = PLACEHOLDER_RE.search(text)
            if match:
                err("placeholder", f"{path.relative_to(profile)} contains unrendered placeholder {match.group(0)}")

    out.extend(_security_findings(profile, airootfs, cfg, plan))
    return out


def _security_findings(profile: Path, airootfs: Path, cfg: BuildConfig, plan: creds.CredentialPlan | None) -> list[Finding]:
    out: list[Finding] = []

    def err(code: str, message: str) -> None:
        out.append(Finding("error", code, message))

    # accounts: build-info.json (shipped in the image) is the single source of truth for first access
    kind, allowed_user = "unknown", None
    info_path = airootfs / "usr" / "share" / "nightmare" / "build-info.json"
    try:
        first_access = json.loads(info_path.read_text(encoding="utf-8")).get("first_access", {})
        kind = first_access.get("kind", "unknown")
        if kind in ("public-dev-credentials", "individual-temporary"):
            allowed_user = first_access.get("user")
    except (OSError, ValueError):
        err("build-info", "usr/share/nightmare/build-info.json is missing or not valid JSON")
    if plan is not None and plan.mode != "none" and plan.user != allowed_user:
        err("build-info", "build-info.json first_access does not match the credential plan")
    if cfg.edition != "dev" and kind == "public-dev-credentials":
        err("dev-credentials", "production image declares the public development credentials")
    if cfg.edition == "dev" and kind not in ("public-dev-credentials", "unknown"):
        err("build-info", f"dev edition must declare public-dev-credentials, got {kind!r}")
    shadow = airootfs / "etc" / "shadow"
    passwd = airootfs / "etc" / "passwd"
    if shadow.is_file():
        for lineno, line in enumerate(shadow.read_text(encoding="utf-8").splitlines(), 1):
            fields = line.split(":")
            if len(fields) < 9:
                err("shadow", f"etc/shadow:{lineno}: expected 9 fields")
                continue
            name, pw = fields[0], fields[1]
            if pw == "":
                err("shadow", f"etc/shadow:{lineno}: account {name} has an EMPTY password")
            if name == "root" and not pw.startswith(("!", "*")):
                err("shadow", "root must stay locked (no password hash)")
            if name != "root" and pw.startswith("$"):
                if name != allowed_user:
                    err("shadow", f"unexpected account with a password hash: {name}")
    if passwd.is_file():
        for line in passwd.read_text(encoding="utf-8").splitlines():
            fields = line.split(":")
            if len(fields) == 7 and fields[0] != "root" and fields[2] == "0":
                err("passwd", f"account {fields[0]} has UID 0 (hidden second root)")
            if len(fields) == 7 and fields[1] not in {"x"}:
                err("passwd", f"account {fields[0]} keeps a password field in passwd")

    # production images must not carry the public development credentials anywhere
    if cfg.edition != "dev":
        for path in profile.rglob("*"):
            if path.is_file() and not path.is_symlink() and path.stat().st_size < 2_000_000:
                try:
                    text = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
                if re.search(rf"\b{creds.DEV_PASSWORD}\b", text) and path.name not in {"packages.x86_64"}:
                    err("dev-credentials", f"{path.relative_to(profile)} mentions the public dev password in a production image")

    # no autologin, no root over ssh, no password ssh, no sshd enabled by default
    for path in sorted(airootfs.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(airootfs)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rels = str(rel)
        if "getty" in rels and re.search(r"--autologin|\s-a\s", text):
            err("autologin", f"{rels} enables automatic login")
        if rels.startswith("etc/ssh/") and re.search(r"(?im)^\s*PermitRootLogin\s+(yes|without-password|prohibit-password)", text):
            err("ssh", f"{rels} allows root login over ssh")
        if rels.startswith("etc/ssh/") and re.search(r"(?im)^\s*PasswordAuthentication\s+yes", text):
            err("ssh", f"{rels} allows password authentication over ssh")
    for link in airootfs.rglob("sshd.service"):
        if link.is_symlink() and "wants" in str(link.parent):
            err("ssh", f"sshd.service is enabled by default: {link.relative_to(airootfs)}")
        # also sshd.socket
    for link in airootfs.rglob("sshd.socket"):
        if link.is_symlink():
            err("ssh", f"sshd.socket is enabled by default: {link.relative_to(airootfs)}")

    # build-time hooks must be marked so they are removed from the final image
    hooks = airootfs / "etc" / "pacman.d" / "hooks"
    if hooks.is_dir():
        for hook in hooks.glob("*.hook"):
            if HOOK_MARKER not in hook.read_text(encoding="utf-8"):
                err("hook-marker", f"{hook.name} lacks the '{HOOK_MARKER}' marker (build-time hooks must not ship)")
    return out
