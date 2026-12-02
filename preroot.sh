#!/bin/sh

# Runs as root before anything is copied. Checks that a Python >= 3.12 is
# obtainable: unofficial-polestar-api needs it. The plugin installs a private
# CPython when the system one is too old (see ensure_python in bin/polestar_pkg.sh),
# so only a machine with neither is refused.
#
# plugininstall.pl continues after exit 1; only exit 2 cancels the installation.
# Structure after preroot.sh of the LoxBerry MG iSMART plugin (Apache-2.0).

MIN="3.12"

if ! command -v python3 >/dev/null 2>&1; then
	echo "<FAIL> python3 was not found on this system."
	echo "<FAIL> Installation cancelled."
	exit 2
fi

HAVE=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)

if python3 -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3, 12) else 1)" 2>/dev/null; then
	echo "<OK> The system Python $HAVE satisfies the requirement (>= $MIN)."
	exit 0
fi

case "$(uname -m)" in
	x86_64|amd64|aarch64|arm64)
		echo "<INFO> The system Python is $HAVE, older than the required $MIN."
		echo "<INFO> The plugin will install its own Python below its data directory."
		echo "<INFO> The system Python is not touched; removing the plugin removes it again."
		exit 0
		;;
esac

echo "<FAIL> This system has Python $HAVE, but unofficial-polestar-api needs $MIN or newer,"
echo "<FAIL> and no prebuilt Python exists for this machine ($(uname -m))."
echo "<FAIL> Use a 64-bit LoxBerry (Debian 13 ships Python 3.13)."
echo "<FAIL> Installation cancelled."
exit 2
