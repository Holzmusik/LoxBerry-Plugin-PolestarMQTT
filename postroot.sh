#!/bin/sh

# Runs as root as the LAST lifecycle script (after postupgrade). Prepares the
# directories, then hands the Python environment to bin/polestar_pkg.sh, which
# runs as loxberry: everything it touches is below the plugin's data directory.
# Structure after postroot.sh of the MG iSMART plugin (Apache-2.0).

ARGV3=${3:?plugin folder missing}
ARGV5=${5:?base folder missing}

BINDIR="$ARGV5/bin/plugins/$ARGV3"
DATADIR="$ARGV5/data/plugins/$ARGV3"
CONFIGDIR="$ARGV5/config/plugins/$ARGV3"
LOGDIR="$ARGV5/log/plugins/$ARGV3"
RUNTIME_DIR="/var/run/shm/$ARGV3"
PKG="$BINDIR/polestar_pkg.sh"
WATCHDOG="$BINDIR/watchdog.pl"

if [ "$(id -u)" != "0" ]; then
	echo "<ERROR> postroot.sh must run as root."
	exit 2
fi

# Executable bits: the core finds healthchecks by an executable file name.
for file in polestar_pkg.sh watchdog.pl healthcheck polestar_bridge.py; do
	[ -e "$BINDIR/$file" ] && chmod +x "$BINDIR/$file"
done
for cgi in index.cgi ajax.cgi; do
	[ -e "$ARGV5/webfrontend/htmlauth/plugins/$ARGV3/$cgi" ] && \
		chmod +x "$ARGV5/webfrontend/htmlauth/plugins/$ARGV3/$cgi"
done

mkdir -p "$DATADIR" "$CONFIGDIR" "$LOGDIR" "$RUNTIME_DIR"
chown -R loxberry:loxberry "$DATADIR" "$CONFIGDIR" "$LOGDIR" "$RUNTIME_DIR"
chmod 0750 "$RUNTIME_DIR"
# Holds the encrypted Polestar password and its key.
chmod 0700 "$CONFIGDIR"

if ! python3 -c "import venv" >/dev/null 2>&1; then
	echo "<INFO> Installing python3-venv"
	DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3-venv \
		|| echo "<WARNING> Could not install python3-venv. The installation will fail."
fi

# Recover an installation from an upgrade that died half way.
DATA_STASH="$ARGV5/data/plugins/.$ARGV3.upgrade"
if [ -d "$DATA_STASH" ]; then
	if su loxberry -c "$PKG installed" 2>/dev/null; then
		echo "<INFO> Discarding a stale upgrade backup."
		rm -rf "${DATA_STASH:?}"
	else
		echo "<INFO> Recovering the Python environment from an interrupted upgrade."
		mkdir -p "$DATADIR"
		for entry in "$DATA_STASH"/* "$DATA_STASH"/.[!.]*; do
			[ -e "$entry" ] || continue
			rm -rf "${DATADIR:?}/$(basename "$entry")"
			mv "$entry" "$DATADIR/" || true
		done
		rm -rf "${DATA_STASH:?}"
		chown -R loxberry:loxberry "$DATADIR"
	fi
fi

# Install LAST: earlier, the purge or the restore would overwrite it. Only when
# nothing usable exists; updating is a deliberate action on the Update tab.
if [ -x "$PKG" ]; then
	if su loxberry -c "$PKG installed"; then
		echo "<INFO> The Polestar library is already installed and usable - keeping it."
		su loxberry -c "$PKG prune" || true
	else
		echo "<INFO> Installing unofficial-polestar-api. This takes a few minutes."
		if su loxberry -c "$PKG install"; then
			echo "<OK> unofficial-polestar-api installed."
		else
			echo "<WARNING> Could not install unofficial-polestar-api. Use the Update tab on the plugin page to retry."
		fi
	fi
else
	echo "<ERROR> Package helper is missing: $PKG"
fi

# Start again only when there is a configuration and no stop flag. A fresh
# install ships the flag, so nothing starts before credentials exist.
if [ -x "$WATCHDOG" ] && [ -f "$CONFIGDIR/config.json" ]; then
	if [ -e "$CONFIGDIR/bridge_stopped.cfg" ]; then
		echo "<INFO> Stop flag is set - not starting the bridge. Configure it on the plugin page and start it there."
	else
		# NOT synchronous: the watchdog takes LoxBerry::System::lock(), which
		# waits while any "important" system lock is held - and plugininstall
		# itself holds "plugininstall" until this script has returned. Run in
		# the foreground, the two waited for each other for 120 s and the
		# bridge was not started at all. Detached (own session, no inherited
		# output), the watchdog simply waits until the installation is done.
		su loxberry -c "setsid $WATCHDOG --action=restart </dev/null >/dev/null 2>&1 &"
		echo "<INFO> The bridge starts in the background as soon as the installation has finished."
	fi
fi

exit 0
