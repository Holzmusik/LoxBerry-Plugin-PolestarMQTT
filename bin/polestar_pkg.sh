#!/bin/bash

# Installs and updates the Polestar library (unofficial-polestar-api, from PyPI)
# in a private venv, and reports versions for the web interface.
#
# Structure and the Python provisioning follow bin/gateway_pkg.sh of the
# LoxBerry MG iSMART plugin (Michael Schlenstedt, Apache-2.0).
#
# Usage:
#   polestar_pkg.sh current            installed library version (empty if none)
#   polestar_pkg.sh available [force]  newest version in the configured channel
#   polestar_pkg.sh channel            configured update channel
#   polestar_pkg.sh installed          exit 0 if venv and library are usable
#   polestar_pkg.sh install [version]  (re)install, newest in the channel by default
#   polestar_pkg.sh upgrade            install with its own logfile, then restart the bridge
#   polestar_pkg.sh prune              remove private Pythons the venv no longer uses
#
# Everything lives below the plugin's data directory and is owned by loxberry,
# so nothing here needs root. A venv, because an update triggered from the web
# interface must never be able to break another plugin.

set -u

ACTION="${1:-}"
ARG2="${2:-}"

# The plugin folder is dynamic (LoxBerry appends 01, 02, ... on a collision).
SCRIPT_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PLUGINNAME="$(basename "$SCRIPT_DIR")"
LBHOMEDIR="${SCRIPT_DIR%/bin/plugins/*}"

DATADIR="$LBHOMEDIR/data/plugins/$PLUGINNAME"
CONFIGDIR="$LBHOMEDIR/config/plugins/$PLUGINNAME"
LOGDIR="$LBHOMEDIR/log/plugins/$PLUGINNAME"
RUNDIR="/var/run/shm/$PLUGINNAME"

VENV_DIR="$DATADIR/venv"
PYTHON_ROOT="$DATADIR/python"
VERSION_FILE="$CONFIGDIR/version.json"
CONFIG_FILE="$CONFIGDIR/config.json"
STOPPED_MARKER="$CONFIGDIR/bridge_stopped.cfg"
CACHE_FILE="$RUNDIR/release_cache.json"
WATCHDOG="$SCRIPT_DIR/watchdog.pl"
REQUIREMENTS="$SCRIPT_DIR/requirements.txt"

PYPI_PKG="unofficial-polestar-api"
PYPI_URL="https://pypi.org/pypi/$PYPI_PKG/json"
CACHE_TTL=21600   # 6 hours
FALLBACK_MIN="3.12"

# Self-contained CPython builds, used when the system Python is too old
# (Debian 12 ships 3.11).
PBS_REPO="astral-sh/python-build-standalone"

##############################################################################
# Small helpers
##############################################################################

# The system python3 is used for JSON parsing only; it need not be >= 3.12.
json_get()
{
	# json_get <file> <dotted.path>  ->  value, or nothing
	python3 - "$1" "$2" <<'EOF' 2>/dev/null || true
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
except Exception:
    sys.exit(0)
for part in sys.argv[2].split("."):
    if not isinstance(data, dict) or part not in data:
        sys.exit(0)
    data = data[part]
if data is None or isinstance(data, (dict, list)):
    sys.exit(0)
print(data)
EOF
}

installed_version()
{
	[ -f "$VERSION_FILE" ] || return 0
	json_get "$VERSION_FILE" "version"
}

update_channel()
{
	case "$(json_get "$CONFIG_FILE" "update_channel")" in
		prerelease) echo "prerelease" ;;
		*)          echo "release" ;;
	esac
}

fetch_pypi()
{
	# fetch_pypi <outfile>
	curl -fsSL --max-time 20 -H "User-Agent: LoxBerry-Plugin-$PLUGINNAME" "$PYPI_URL" -o "$1" 2>/dev/null
}

# Prints "<version>" of the newest release in the channel, nothing on failure.
# release    -> PyPI's own notion of the latest stable version
# prerelease -> whatever was uploaded most recently, pre-releases included
pick_version()
{
	local channel file
	channel="$1"
	file="$(mktemp "${TMPDIR:-/tmp}/pypi-XXXXXX.json")" || return 1
	if ! fetch_pypi "$file"; then
		rm -f "$file"
		return 1
	fi
	python3 - "$file" "$channel" <<'EOF' 2>/dev/null
import json, sys
with open(sys.argv[1], encoding="utf-8") as fh:
    data = json.load(fh)
if sys.argv[2] == "prerelease":
    best = None
    for ver, files in data.get("releases", {}).items():
        for f in files:
            if f.get("yanked"):
                continue
            t = f.get("upload_time_iso_8601") or f.get("upload_time") or ""
            if best is None or t > best[0]:
                best = (t, ver)
    if best:
        print(best[1])
else:
    print(data.get("info", {}).get("version", ""))
EOF
	rm -f "$file"
}

# The minimum Python of the library's newest release, e.g. "3.12".
required_python()
{
	local file req
	file="$(mktemp "${TMPDIR:-/tmp}/pypi-XXXXXX.json")" || { echo "$FALLBACK_MIN"; return 0; }
	if fetch_pypi "$file"; then
		req="$(python3 - "$file" <<'EOF' 2>/dev/null
import json, re, sys
with open(sys.argv[1], encoding="utf-8") as fh:
    spec = json.load(fh).get("info", {}).get("requires_python") or ""
m = re.search(r">=\s*(\d+\.\d+)", spec)
print(m.group(1) if m else "")
EOF
)"
	fi
	rm -f "$file"
	echo "${req:-$FALLBACK_MIN}"
}

write_cache()
{
	mkdir -p "$RUNDIR"
	printf '{"channel":"%s","version":"%s","checked":%s}\n' "$1" "$2" "$(date +%s)" >"$CACHE_FILE"
}

cached_version()
{
	# cached_version <channel>  -> version if the cache is fresh and for that channel
	[ -f "$CACHE_FILE" ] || return 0
	python3 - "$CACHE_FILE" "$1" "$CACHE_TTL" <<'EOF' 2>/dev/null || true
import json, sys, time
try:
    d = json.load(open(sys.argv[1]))
except Exception:
    sys.exit(0)
if d.get("channel") == sys.argv[2] and time.time() - d.get("checked", 0) < int(sys.argv[3]):
    print(d.get("version", ""))
EOF
}

cmd_available()
{
	local channel version
	channel="$(update_channel)"
	if [ "$ARG2" != "force" ]; then
		version="$(cached_version "$channel")"
		if [ -n "$version" ]; then
			echo "$version"
			return 0
		fi
	fi
	version="$(pick_version "$channel")"
	if [ -z "$version" ]; then
		echo "<ERROR> Could not ask PyPI for the newest version." >&2
		return 1
	fi
	write_cache "$channel" "$version"
	echo "$version"
}

##############################################################################
# Python provisioning (after gateway_pkg.sh of the MG iSMART plugin)
##############################################################################

pbs_arch()
{
	case "$(uname -m)" in
		x86_64|amd64)  echo "x86_64-unknown-linux-gnu" ;;
		aarch64|arm64) echo "aarch64-unknown-linux-gnu" ;;
		*)             echo "" ;;
	esac
}

python_satisfies()
{
	[ -x "$1" ] || command -v "$1" >/dev/null 2>&1 || return 1
	"$1" -c "
import sys
lo = tuple(int(p) for p in '$2'.split('.'))
sys.exit(0 if sys.version_info[:len(lo)] >= lo else 1)
" >/dev/null 2>&1
}

python_version_of()
{
	"$1" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>/dev/null
}

# Downloads a CPython >= $1 and prints the path of its interpreter.
provision_python()
{
	local lo arch relfile pick version url dest tmptar
	lo="$1"
	arch="$(pbs_arch)"
	if [ -z "$arch" ]; then
		echo "<ERROR> No prebuilt Python is available for $(uname -m)." >&2
		return 1
	fi

	relfile="$(mktemp "${TMPDIR:-/tmp}/pbs-XXXXXX.json")" || return 1
	if ! curl -fsSL --max-time 30 \
		-H 'Accept: application/vnd.github+json' \
		-H "User-Agent: LoxBerry-Plugin-$PLUGINNAME" \
		"https://api.github.com/repos/$PBS_REPO/releases/latest" -o "$relfile" 2>/dev/null
	then
		rm -f "$relfile"
		echo "<ERROR> Could not query the Python builds of $PBS_REPO." >&2
		return 1
	fi

	# Of the series that satisfy the minimum take the LOWEST - the one the
	# library declares support for - and the newest patch level within it.
	pick="$(python3 - "$relfile" "$arch" "$lo" <<'EOF' 2>/dev/null
import json, re, sys
path, arch, lo = sys.argv[1:4]
lo_t = tuple(int(p) for p in lo.split("."))
with open(path, encoding="utf-8") as fh:
    data = json.load(fh)
pat = re.compile(r"^cpython-(\d+)\.(\d+)\.(\d+)\+\d+-" + re.escape(arch)
                 + r"-install_only(_stripped)?\.tar\.gz$")
found = {}
for asset in data.get("assets", []):
    m = pat.match(asset.get("name", ""))
    if not m:
        continue
    ver = tuple(int(g) for g in m.groups()[:3])
    if ver[:len(lo_t)] < lo_t:
        continue
    url = asset.get("browser_download_url", "")
    if url:
        found.setdefault(ver, {})["stripped" if m.group(4) else "full"] = url
if found:
    ver = min(found, key=lambda v: (v[0], v[1], -v[2]))
    print("%d.%d.%d|%s" % (ver + (found[ver].get("stripped") or found[ver].get("full"),)))
EOF
)"
	rm -f "$relfile"
	if [ -z "$pick" ]; then
		echo "<ERROR> No prebuilt Python >= $lo for $arch." >&2
		return 1
	fi

	version="${pick%%|*}"
	url="${pick#*|}"
	dest="$PYTHON_ROOT/$version"
	if [ -x "$dest/bin/python3" ]; then
		echo "$dest/bin/python3"
		return 0
	fi

	echo "<INFO> Installing a private Python $version (the system Python is too old)." >&2
	tmptar="$(mktemp "${TMPDIR:-/tmp}/python-XXXXXX.tar.gz")" || return 1
	if ! curl -fsSL --max-time 600 -H "User-Agent: LoxBerry-Plugin-$PLUGINNAME" "$url" -o "$tmptar"; then
		rm -f "$tmptar"
		echo "<ERROR> Could not download the Python build." >&2
		return 1
	fi
	mkdir -p "$PYTHON_ROOT"
	rm -rf "$dest.tmp"
	mkdir -p "$dest.tmp"
	if ! tar -xzf "$tmptar" -C "$dest.tmp" --strip-components=1 || [ ! -x "$dest.tmp/bin/python3" ]; then
		rm -f "$tmptar"
		rm -rf "$dest.tmp"
		echo "<ERROR> Could not unpack the Python build." >&2
		return 1
	fi
	rm -f "$tmptar"
	rm -rf "$dest"
	mv "$dest.tmp" "$dest"
	echo "$dest/bin/python3"
}

# Prefers the system Python; falls back to a private build only when too old.
ensure_python()
{
	local lo candidate
	lo="$1"
	if python_satisfies "python3" "$lo"; then
		echo "<INFO> Using the system Python $(python_version_of python3)." >&2
		command -v python3
		return 0
	fi
	if [ -d "$PYTHON_ROOT" ]; then
		for candidate in "$PYTHON_ROOT"/*/bin/python3; do
			[ -x "$candidate" ] || continue
			if python_satisfies "$candidate" "$lo"; then
				echo "<INFO> Using the private Python $(python_version_of "$candidate")." >&2
				echo "$candidate"
				return 0
			fi
		done
	fi
	provision_python "$lo"
}

venv_base_python()
{
	local home
	[ -f "$VENV_DIR/pyvenv.cfg" ] || return 0
	home="$(sed -n 's/^[[:space:]]*home[[:space:]]*=[[:space:]]*//p' "$VENV_DIR/pyvenv.cfg" | head -1)"
	[ -n "$home" ] && echo "$home/python3"
}

prune_pythons()
{
	local keep dir
	keep="${1:-$(venv_base_python)}"
	[ -d "$PYTHON_ROOT" ] || return 0
	for dir in "$PYTHON_ROOT"/*; do
		[ -d "$dir" ] || continue
		case "$keep" in "$dir"/*) continue ;; esac
		echo "<INFO> Removing the unused Python in $(basename "$dir")."
		rm -rf "$dir"
	done
	return 0
}

##############################################################################
# Install
##############################################################################

# A usable installation: the venv's interpreter runs and can import everything
# the bridge needs.
cmd_installed()
{
	[ -x "$VENV_DIR/bin/python" ] || return 1
	"$VENV_DIR/bin/python" -c "import polestar_api, paho.mqtt.client, cryptography" >/dev/null 2>&1
}

cmd_install()
{
	local want channel lo py new old version
	want="$ARG2"
	channel="$(update_channel)"
	if [ -z "$want" ]; then
		want="$(pick_version "$channel")"
		if [ -z "$want" ]; then
			echo "<ERROR> Could not determine the newest $PYPI_PKG version (no connection to PyPI?)." >&2
			return 1
		fi
	fi
	echo "<INFO> Installing $PYPI_PKG $want."

	lo="$(required_python)"
	py="$(ensure_python "$lo")" || { echo "<ERROR> No Python >= $lo available." >&2; return 1; }

	new="$DATADIR/venv.new"
	old="$DATADIR/venv.old"
	rm -rf "$new" "$old"
	mkdir -p "$DATADIR"

	if ! "$py" -m venv "$new"; then
		echo "<ERROR> Could not create the virtual environment (python3-venv missing?)." >&2
		rm -rf "$new"
		return 1
	fi
	"$new/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip >/dev/null 2>&1 || true
	if ! "$new/bin/python" -m pip install --disable-pip-version-check --no-cache-dir \
			-r "$REQUIREMENTS" "$PYPI_PKG==$want"; then
		echo "<ERROR> pip could not install $PYPI_PKG $want." >&2
		rm -rf "$new"
		return 1
	fi
	if ! "$new/bin/python" -c "import polestar_api, paho.mqtt.client, cryptography"; then
		echo "<ERROR> The new environment cannot import the library. The old installation stays." >&2
		rm -rf "$new"
		return 1
	fi

	# Swap. The old environment stays until the new one is in place.
	[ -d "$VENV_DIR" ] && mv "$VENV_DIR" "$old"
	if ! mv "$new" "$VENV_DIR"; then
		[ -d "$old" ] && mv "$old" "$VENV_DIR"
		echo "<ERROR> Could not activate the new environment." >&2
		return 1
	fi
	rm -rf "$old"

	version="$("$VENV_DIR/bin/python" -c 'from importlib.metadata import version; print(version("unofficial-polestar-api"))' 2>/dev/null)"
	mkdir -p "$CONFIGDIR"
	printf '{"version":"%s","installed":%s}\n' "${version:-$want}" "$(date +%s)" >"$VERSION_FILE"
	prune_pythons "$("$VENV_DIR/bin/python" -c 'import sys; print(sys.base_prefix)' 2>/dev/null)"
	echo "<OK> $PYPI_PKG ${version:-$want} installed."
	return 0
}

cmd_upgrade()
{
	local logfile resultfile pidfile rc
	mkdir -p "$LOGDIR" "$RUNDIR"
	logfile="$LOGDIR/update.log"
	resultfile="$RUNDIR/update.result"
	pidfile="$RUNDIR/update.pid"

	echo $$ >"$pidfile"
	rm -f "$resultfile"
	{
		echo "===== $(date) - Update of $PYPI_PKG"
		cmd_install
		rc=$?
		if [ $rc -eq 0 ] && [ ! -e "$STOPPED_MARKER" ] && [ -x "$WATCHDOG" ]; then
			echo "<INFO> Restarting the bridge."
			"$WATCHDOG" --action=restart || true
		fi
		echo "$rc" >"$resultfile.tmp"
		mv "$resultfile.tmp" "$resultfile"
		echo "===== done, exit code $rc"
	} >>"$logfile" 2>&1
	rm -f "$pidfile"
	[ "$(cat "$resultfile" 2>/dev/null)" = "0" ]
}

##############################################################################

case "$ACTION" in
	current)   installed_version ;;
	available) cmd_available ;;
	channel)   update_channel ;;
	installed) cmd_installed ;;
	install)   cmd_install ;;
	upgrade)   cmd_upgrade ;;
	prune)     prune_pythons ;;
	*)
		echo "Usage: $0 current|available [force]|channel|installed|install [version]|upgrade|prune" >&2
		exit 2
		;;
esac
