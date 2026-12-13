#!/usr/bin/env bash
# Installs OpenCue on Linux (beta). It runs as a server without a window and is operated in a web browser.
#
#   bash install.sh              create the environment, install the requirements, set the password
#   bash install.sh --service    the same, plus autostart: a systemd service of your user that starts OpenCue when the computer boots
#
# Needs a 64-bit system and Python 3.12 or newer (Ubuntu 24.04 has it). Running it again updates the requirements.
# Afterwards, everyday commands (password, start, stop, log ...):  bash opencue.sh help
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

SERVICE=0
for arg in "$@"; do
  case "$arg" in
    --service) SERVICE=1 ;;
    *) echo "Unknown option: $arg"; exit 2 ;;
  esac
done

if [ "$(id -u)" = 0 ]; then
  echo "Please run this as your normal user, not as root."
  exit 1
fi

case "$(uname -m)" in
  x86_64 | amd64 | aarch64 | arm64) ;;
  arm*) echo "OpenCue needs a 64-bit system. On a Raspberry Pi use the 64-bit Raspberry Pi OS."; exit 1 ;;
  *) echo "Note: this processor ($(uname -m)) is untested; some packages may not install." ;;
esac

# asks before anything is installed system-wide; returns 1 if that is not possible or not wanted
apt_install() {
  command -v apt-get >/dev/null 2>&1 && command -v sudo >/dev/null 2>&1 && [ -t 0 ] || return 1
  local answer
  read -r -p "Install it now with 'sudo apt install $*'? [Y/n] " answer
  case "$answer" in [nN]*) return 1 ;; esac
  sudo apt-get update && sudo apt-get install -y "$@"
}

PYTHON=""
for candidate in python3 python3.14 python3.13 python3.12; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
    PYTHON="$candidate"
    break
  fi
done
if [ -z "$PYTHON" ]; then
  echo "OpenCue needs Python 3.12 or newer."
  echo "  Ubuntu 24.04 or newer:  sudo apt install python3 python3-venv"
  echo "  Raspberry Pi:           the 64-bit Raspberry Pi OS based on Debian 13 (trixie) or newer"
  exit 1
fi

if [ -d venv/Scripts ]; then
  echo "The folder 'venv' was made on Windows. Rename or remove it and run this script again."
  exit 1
fi

# also repairs an environment that no longer works (for example after a system upgrade brought a new Python)
create_venv() { "$PYTHON" -m venv --clear venv >/dev/null 2>&1 && venv/bin/python -m pip --version >/dev/null 2>&1; }
if ! venv/bin/python -m pip --version >/dev/null 2>&1; then
  echo "Creating the virtual environment..."
  if ! create_venv; then
    echo "Python cannot create a virtual environment yet, the package python3-venv is missing."
    if ! { apt_install python3-venv && create_venv; }; then
      rm -rf ./venv
      echo "Could not create the virtual environment. On Ubuntu:  sudo apt install python3-venv"
      exit 1
    fi
  fi
fi

echo "Installing the requirements (needs an internet connection, a few minutes the first time)..."
venv/bin/python -m pip install --quiet --upgrade pip
if ! venv/bin/python -m pip install --quiet -r requirements.txt; then
  echo
  echo "The requirements could not be installed. Is there an internet connection? Then run this script again."
  exit 1
fi

if ! venv/bin/python -m pip install --quiet python-rtmidi==1.5.8 >/dev/null 2>&1; then
  echo "Note: MIDI is not available. For MIDI:  sudo apt install build-essential python3-dev libasound2-dev  and run this script again."
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo
  echo "ffmpeg is not installed. OpenCue needs it for cameras and for the waveform of audio and video files."
  apt_install ffmpeg || echo "Later:  sudo apt install ffmpeg"
fi
if [ -d .git ] && ! command -v git >/dev/null 2>&1; then
  echo "Note: the update button needs git:  sudo apt install git"
fi

# a running autostart service is stopped while the password is set, and started again below
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
WAS_RUNNING=0
if command -v systemctl >/dev/null 2>&1 && systemctl --user is-active --quiet opencue 2>/dev/null; then
  WAS_RUNNING=1
  systemctl --user stop opencue
fi

if [ -t 0 ] && ! venv/bin/python -c 'from app.state_manager import state; raise SystemExit(0 if state.remote_password else 1)' >/dev/null 2>&1; then
  echo
  echo "Password for access from other devices (you can look it up later with: bash opencue.sh password)"
  venv/bin/python main.py --set-password || true
fi

if [ "$SERVICE" = 1 ]; then
  if [ -f /etc/systemd/system/opencue.service ]; then
    echo "Note: there is an older system service. Remove it:  sudo systemctl disable --now opencue && sudo rm /etc/systemd/system/opencue.service"
  fi
  venv/bin/python -m app.linux_service install
  if [ ! -e "/var/lib/systemd/linger/$(id -un)" ]; then
    echo "So that OpenCue starts without anybody signing in, this needs your sudo password once:"
    sudo loginctl enable-linger "$(id -un)"
  fi
  systemctl --user restart opencue
elif [ "$WAS_RUNNING" = 1 ]; then
  systemctl --user start opencue
fi

PORT="$(venv/bin/python -c 'from app.state_manager import state; print(state.server_port)' 2>/dev/null | tail -n 1)" || PORT=8000
IP="$(hostname -I 2>/dev/null | awk '{print $1}')" || IP=""
ADDRESS="http://${IP:-<address of this computer>}:${PORT:-8000}"

echo
echo "Done."
if [ "$SERVICE" = 1 ]; then
  echo "OpenCue is running and starts at boot."
elif [ "$WAS_RUNNING" = 1 ]; then
  echo "The OpenCue service is running again."
else
  echo "Start OpenCue with:  bash run.sh --remote"
fi
echo "  Open in a browser:   $ADDRESS"
echo "  Password, commands:  bash opencue.sh help"
echo "Linux support is a beta. Something wrong? Open an issue with the output of: bash opencue.sh log"

if grep -qs '^ENABLED=yes' /etc/ufw/ufw.conf; then
  echo "The firewall (ufw) is on. Allow OpenCue:  sudo ufw allow ${PORT:-8000}/tcp"
  echo "  (name opencue.local: 5353/udp, Art-Net input: 6454/udp, sACN input: 5568/udp)"
fi
if ! id -nG | grep -qw dialout; then
  echo "For a USB DMX adapter:  sudo usermod -aG dialout $(id -un)  (then restart the computer)"
fi
if ls /dev/video* >/dev/null 2>&1 && ! id -nG | grep -qw video; then
  echo "For a camera on this computer:  sudo usermod -aG video $(id -un)  (then restart the computer)"
fi
if grep -qs '^06f8$' /sys/bus/usb/devices/*/idVendor; then
  echo "DJ controller found. So that OpenCue may use it (needs dialout, see above):"
  echo "  printf '%s\\n' 'SUBSYSTEM==\"usb\", ATTR{idVendor}==\"06f8\", MODE=\"0660\", GROUP=\"dialout\"' 'KERNEL==\"hidraw*\", ATTRS{idVendor}==\"06f8\", MODE=\"0660\", GROUP=\"dialout\"' | sudo tee /etc/udev/rules.d/60-opencue.rules"
  echo "  then unplug the controller and plug it in again."
fi
