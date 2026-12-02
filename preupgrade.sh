#!/bin/sh

# Runs as root before the old plugin files are purged. Stops the bridge and
# sets config and data (venv, private Python) aside; postupgrade.sh moves them
# back. Structure after preupgrade.sh of the MG iSMART plugin (Apache-2.0).

ARGV3=${3:?plugin folder missing}
ARGV5=${5:?base folder missing}

WATCHDOG="$ARGV5/bin/plugins/$ARGV3/watchdog.pl"
CONFIGDIR="$ARGV5/config/plugins/$ARGV3"
DATADIR="$ARGV5/data/plugins/$ARGV3"
CONFIG_STASH="$ARGV5/config/plugins/.$ARGV3.upgrade"
DATA_STASH="$ARGV5/data/plugins/.$ARGV3.upgrade"

# Stop without writing the stop marker: an upgrade is not a manual stop.
if [ -x "$WATCHDOG" ]; then
	echo "<INFO> Stopping the bridge for the upgrade"
	PID=$("$WATCHDOG" --action=pid 2>/dev/null | tr -dc '0-9')
	if [ -n "$PID" ]; then
		kill -TERM "$PID" 2>/dev/null
		i=0
		while [ "$i" -lt 20 ] && [ -d "/proc/$PID" ]; do
			sleep 0.25
			i=$((i + 1))
		done
		[ -d "/proc/$PID" ] && kill -KILL "$PID" 2>/dev/null
	fi
fi

rm -rf "${CONFIG_STASH:?}" "${DATA_STASH:?}"

if [ -d "$CONFIGDIR" ]; then
	echo "<INFO> Setting the configuration aside"
	mv "$CONFIGDIR" "$CONFIG_STASH" || echo "<WARNING> Could not set the configuration aside"
fi
if [ -d "$DATADIR" ]; then
	echo "<INFO> Setting the Python environment aside"
	mv "$DATADIR" "$DATA_STASH" || echo "<WARNING> Could not set the Python environment aside"
fi

exit 0
