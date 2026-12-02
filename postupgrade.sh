#!/bin/sh

# Runs as root after the new files are copied. Moves config and data back over
# the fresh defaults. Structure after postupgrade.sh of the MG iSMART plugin
# (Apache-2.0).

ARGV3=${3:?plugin folder missing}
ARGV5=${5:?base folder missing}

CONFIGDIR="$ARGV5/config/plugins/$ARGV3"
DATADIR="$ARGV5/data/plugins/$ARGV3"
CONFIG_STASH="$ARGV5/config/plugins/.$ARGV3.upgrade"
DATA_STASH="$ARGV5/data/plugins/.$ARGV3.upgrade"

restore_stash()
{
	stash="${1:?}"; target="${2:?}"; label="$3"
	[ -d "$stash" ] || return 0
	echo "<INFO> Restoring $label"
	mkdir -p "$target"
	for entry in "$stash"/* "$stash"/.[!.]* "$stash"/..?*; do
		[ -e "$entry" ] || continue
		name=$(basename "$entry")
		rm -rf "${target:?}/${name:?}"
		mv "$entry" "$target/$name" || echo "<WARNING> Could not restore $name"
	done
	rmdir "$stash" 2>/dev/null || rm -rf "${stash:?}"
	return 0
}

# The archive ships bridge_stopped.cfg so a fresh install does not start an
# unconfigured bridge. After an upgrade the pre-upgrade state wins.
if [ -d "$CONFIG_STASH" ]; then
	HAD_STASH=1
	[ -e "$CONFIG_STASH/bridge_stopped.cfg" ] && WAS_STOPPED=1 || WAS_STOPPED=0
else
	HAD_STASH=0
	WAS_STOPPED=0
fi

restore_stash "$CONFIG_STASH" "$CONFIGDIR" "the configuration"
restore_stash "$DATA_STASH" "$DATADIR" "the Python environment"

if [ "$HAD_STASH" = "1" ] && [ "$WAS_STOPPED" = "0" ]; then
	if [ -e "$CONFIGDIR/bridge_stopped.cfg" ]; then
		echo "<INFO> The bridge was running before the upgrade - clearing the packaged stop flag"
		rm -f "$CONFIGDIR/bridge_stopped.cfg"
	fi
fi

exit 0
