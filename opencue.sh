#!/usr/bin/env bash
# Everyday commands for OpenCue on Linux:  bash opencue.sh help
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
UNIT_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/opencue.service"

usage() {
  cat <<'EOF'
Usage: bash opencue.sh <command>

  password          show the address and the password (also while OpenCue is running)
  set-password      type a new password
  reset-password    create a new random password and switch network access on

  start             start OpenCue (the service if autostart is on, otherwise in this terminal)
  stop              stop the service
  restart           restart the service
  status            is it running?
  log               the latest messages

  autostart on      start OpenCue when the computer boots
  autostart off     do not start it at boot
  uninstall         remove the autostart and the Python environment (your shows stay)
EOF
}

need_install() {
  if [ ! -x venv/bin/python ]; then
    echo "OpenCue is not installed yet:  bash install.sh"
    exit 1
  fi
}

has_service() { command -v systemctl >/dev/null 2>&1 && [ -f "$UNIT_FILE" ]; }
is_running() { command -v systemctl >/dev/null 2>&1 && systemctl --user is-active --quiet opencue 2>/dev/null; }

need_service() {
  if ! has_service; then
    echo "Autostart is off, so there is no service. Start OpenCue with 'bash opencue.sh start' (Ctrl+C ends it) or switch it on: bash opencue.sh autostart on"
    exit 1
  fi
}

data_folder() {
  venv/bin/python -c 'from app import paths; print(paths.default_data_root())' 2>/dev/null || echo "${XDG_DATA_HOME:-$HOME/.local/share}/OpenCue"
}

# the password can only be changed while OpenCue is not running
while_stopped() {
  local was=0 code=0
  if is_running; then
    was=1
    echo "Stopping OpenCue for a moment..."
    systemctl --user stop opencue
  fi
  "$@" || code=$?
  if [ "$was" = 1 ]; then
    systemctl --user start opencue
    echo "OpenCue is running again."
  fi
  return "$code"
}

COMMAND="${1:-help}"
case "$COMMAND" in
  help | --help | -h) usage ;;
  password) need_install; venv/bin/python main.py --show-password ;;
  set-password) need_install; while_stopped venv/bin/python main.py --set-password ;;
  reset-password) need_install; while_stopped venv/bin/python main.py --reset-password ;;
  start)
    need_install
    if has_service; then
      systemctl --user start opencue
      echo "Started. Address and password:  bash opencue.sh password"
    else
      exec bash run.sh --remote
    fi
    ;;
  stop) need_service; systemctl --user stop opencue; echo "Stopped." ;;
  restart) need_service; systemctl --user restart opencue; echo "Restarted." ;;
  status)
    if is_running; then echo "OpenCue is running (service)."; else echo "The OpenCue service is not running."; fi
    if has_service; then echo "Autostart: on"; else echo "Autostart: off"; fi
    ;;
  log)
    if has_service; then
      journalctl --user -u opencue -n 60 --no-pager
    else
      tail -n 60 "$(data_folder)/logs/opencue.log"
    fi
    ;;
  autostart)
    need_install
    case "${2:-}" in
      on)
        venv/bin/python -m app.linux_service install
        if [ ! -e "/var/lib/systemd/linger/$(id -un)" ]; then
          echo "So that OpenCue starts without anybody signing in, this needs your sudo password once:"
          sudo loginctl enable-linger "$(id -un)"
        fi
        systemctl --user start opencue
        echo "OpenCue starts at boot and is running now."
        ;;
      off) venv/bin/python -m app.linux_service remove ;;
      *) usage; exit 2 ;;
    esac
    ;;
  uninstall)
    read -r -p "Remove the autostart and the Python environment of this folder? [y/N] " answer
    case "$answer" in
      [yY]*)
        DATA="$(data_folder)"
        if has_service; then
          systemctl --user stop opencue 2>/dev/null || true
          venv/bin/python -m app.linux_service remove || rm -f "$UNIT_FILE"
        fi
        rm -rf ./venv
        echo "Done. You can delete this folder now. Your shows and settings are still in $DATA."
        ;;
      *) echo "Nothing changed." ;;
    esac
    ;;
  *) echo "Unknown command: $COMMAND"; usage; exit 2 ;;
esac
