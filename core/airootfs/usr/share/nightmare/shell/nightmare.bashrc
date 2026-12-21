# Nightmare OS interactive shell environment (sourced from /etc/skel/.bashrc).
# Colours are ANSI indices 1 (red #E32636), 3 (orange #FF781F), 7 (white) and 8 (gray): the
# console palette maps them to the project colours (see branding/src/tokens.json).

case $- in
    *i*) ;;
    *) return 0 ;;
esac

HISTCONTROL=ignoreboth
HISTSIZE=5000
HISTFILESIZE=10000
shopt -s histappend checkwinsize

alias ls='ls --color=auto'
alias ll='ls -lah'
alias grep='grep --color=auto'
alias ip='ip -color=auto'

if [[ -t 1 ]]; then
    _nm_red='\[\e[1;31m\]'
    _nm_orange='\[\e[33m\]'
    _nm_white='\[\e[0;37m\]'
    _nm_gray='\[\e[90m\]'
    _nm_off='\[\e[0m\]'
    if [[ $EUID -eq 0 ]]; then
        _nm_mark='#'
    else
        _nm_mark='$'
    fi
    PS1="${_nm_red}[nightmare]${_nm_off} ${_nm_white}\u${_nm_gray}@\h${_nm_off}:${_nm_orange}\w${_nm_off} ${_nm_mark} "
    unset _nm_red _nm_orange _nm_white _nm_gray _nm_off _nm_mark
fi
