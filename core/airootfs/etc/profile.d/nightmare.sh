# Nightmare OS login environment. Sourced by /etc/profile for login shells.
export EDITOR=${EDITOR:-nano}
export NIGHTMARE=1

# One reminder at login when the account has not been activated yet (first access).
case $- in
    *i*)
        if id -nG 2>/dev/null | tr ' ' '\n' | grep -qx 'nm-pending'; then
            printf '%s\n' "This account has no administrative rights yet. Change its password with: passwd"
            printf '%s\n' "(the rights are granted at your next login, once the temporary password was replaced)"
        elif [ "$(id -un 2>/dev/null)" = "Secret" ]; then
            printf '%s\n' "Recomendacao: a senha da conta Secret e publica. Troque quando quiser com: passwd (nao e obrigatorio)."
        fi
        ;;
esac

# Boot menu "install" / "recovery" entries: point to the right tool once, at login.
case $- in
    *i*)
        if grep -qw 'nightmare.mode=install' /proc/cmdline 2>/dev/null; then
            printf '%s\n' "Install mode: run  sudo nightmare-install  (guided, asks before touching any disk; PARTIAL)."
        elif grep -qw 'nightmare.mode=recovery' /proc/cmdline 2>/dev/null; then
            printf '%s\n' "Recovery mode: text console. Desktop reset: nightmare-desktop-safe (inside a desktop session)."
        fi
        ;;
esac
