# The look shared by the apps' setup scripts (sourced, not run).
# From the installer (MYTHSTEAD is set) each app is one tidy block under the installer's own heading: its steps
# are indented, download, package and container chatter goes to the install log, and its last steps are left
# for the installer's closing to-do list. Run by hand, or later with "mythstead add", an app's setup looks as it
# always has: its own headings, and its own last steps at the end.

by_installer(){ [ -n "${MYTHSTEAD:-}" ]; }

# a package that's really installed (dpkg -s also says yes for one that was removed but kept its settings files)
pkg_installed(){ dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q 'install ok installed'; }

say(){
  if by_installer; then printf '  \033[2m·\033[0m %s\n' "$*"
  else printf '\n\033[38;2;224;128;95m▸ %s\033[0m\n' "$*"; fi
}

# quiet COMMAND…  from the installer, its output goes to the install log (shown only if it fails)
quiet(){
  by_installer || { "$@"; return; }
  local out rc
  out=$("$@" 2>&1) && rc=0 || rc=$?
  printf '%s\n' "$out" >>"${MYTHSTEAD_LOG:-/dev/null}"
  [ "$rc" = 0 ] || printf '%s\n' "$out" | tail -n 15
  return "$rc"
}

# … | chatter N   by hand: the last N lines (default all); from the installer: the install log only
chatter(){
  if by_installer; then cat >>"${MYTHSTEAD_LOG:-/dev/null}"
  elif [ -n "${1:-}" ]; then tail -n "$1"
  else cat; fi
}
