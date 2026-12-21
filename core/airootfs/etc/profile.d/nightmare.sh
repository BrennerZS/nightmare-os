# Nightmare OS login environment. Sourced by /etc/profile for login shells.
export EDITOR=${EDITOR:-nano}
export NIGHTMARE=1

# One reminder at login when the account has not been activated yet (first access).
case $- in
    *i*)
        if id -nG 2>/dev/null | tr ' ' '\n' | grep -qx 'nm-pending'; then
            printf '%s\n' "This account has no administrative rights yet. Change its password with: passwd"
            printf '%s\n' "(the rights are granted at your next login, once the temporary password was replaced)"
        fi
        ;;
esac
