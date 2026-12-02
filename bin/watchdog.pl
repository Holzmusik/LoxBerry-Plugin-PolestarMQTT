#!/usr/bin/perl

# Starts, stops and supervises the Polestar bridge (bin/polestar_bridge.py).
#
# The bridge is not a systemd service; this script owns its lifecycle, so the
# process runs as "loxberry" and its output lands in a registered LoxBerry
# logfile. Structure after bin/watchdog.pl of the LoxBerry MG iSMART plugin
# (Michael Schlenstedt, Apache-2.0).
#
# Usage: watchdog.pl --action=start|stop|restart|check|status|pid [--verbose]
#
#   pid      print the running PID (empty line if not running); no log, no lock
#   start    start the bridge unless it is already running
#   stop     stop the bridge and remember that this was intentional
#   restart  stop (without the marker), then start
#   check    restart the bridge if it died unexpectedly (called from cron)
#   status   exit 0 if the bridge is running, 1 otherwise
#
# The manual-stop marker lives in the config directory, so a deliberate stop
# survives both a reboot and a plugin upgrade.

use strict;
use warnings;
use Getopt::Long;
use File::Path qw(make_path);
use POSIX qw(setsid);
use FindBin;
use lib $FindBin::Bin;
use LoxBerry::System;
use LoxBerry::Log;
use LoxBerry::IO;
use PolestarMQTT qw(plugin_config installed_version bridge_installed derive_log_level pt_trim);

my $psubfolder = $lbpplugindir;
my $config_dir = $lbpconfigdir;
my $data_dir   = "$lbhomedir/data/plugins/$psubfolder";

my $bridge_py   = "$FindBin::Bin/polestar_bridge.py";
my $venv_python = "$data_dir/venv/bin/python";
my $config_file = "$config_dir/config.json";

my $stopped_marker = "$config_dir/bridge_stopped.cfg";

my $runtime_dir  = "/var/run/shm/$psubfolder";
my $pid_file     = "$runtime_dir/bridge.pid";
my $failure_file = "$runtime_dir/bridge_failures";
my $max_failures = 5;

my ($verbose, $action);
GetOptions("verbose=s" => \$verbose, "action=s" => \$action);
$action = "" if (!defined($action));

make_path($runtime_dir) if (!-d $runtime_dir);

# Unlogged status probe for the web interface.
if ($action eq "pid") {
	my $pid = bridge_running() ? (read_pid() || find_bridge_pid() || "") : "";
	print "$pid\n";
	exit 0;
}

# One log session, created on first use. cron runs "check" every five minutes;
# a run with nothing to report must not create a logfile.
my $log;

sub logsession
{
	return $log if ($log);
	# "nosession" = one continuously appended file with a fixed name.
	$log = LoxBerry::Log->new(
		name      => "watchdog",
		package   => $psubfolder,
		filename  => "$lbplogdir/watchdog.log",
		nosession => 1,
		addtime   => 1,
	);
	if ($verbose) {
		$log->stdout(1);
		$log->loglevel(7);
	}
	$log->default();
	LOGSTART("watchdog action=$action");
	return $log;
}

sub wlog_inf  { logsession(); LOGINF(@_);  }
sub wlog_warn { logsession(); LOGWARN(@_); }
sub wlog_err  { logsession(); LOGERR(@_);  }

# Written regardless of the configured loglevel (negative severity is never
# filtered), so start/stop lines survive loglevel ERROR.
sub wlog_event
{
	my ($tag, $message) = @_;
	logsession();
	$log->write(-1, "<$tag> $message");
	$log->close();
	return;
}

logsession() if ($verbose);

# Serialize against a parallel run (cron vs. web interface).
my $lockstate = LoxBerry::System::lock(lockfile => "$psubfolder-watchdog", wait => 120);
if ($lockstate) {
	wlog_warn("Another watchdog run is active: $lockstate");
	print "$lockstate currently running - Quitting.\n";
	LOGEND() if ($log);
	exit 1;
}

my $exit = 0;
if    ($action eq "start")   { $exit = do_start(); }
elsif ($action eq "stop")    { $exit = do_stop(1); }
elsif ($action eq "restart") { $exit = do_restart(); }
elsif ($action eq "check")   { $exit = do_check(); }
elsif ($action eq "status")  { $exit = bridge_running() ? 0 : 1; }
else {
	wlog_err("No valid action. --action=start|stop|restart|check|status|pid is required.");
	print "No valid action specified. --action=start|stop|restart|check|status|pid is required.\n";
	$exit = 2;
}

LoxBerry::System::unlock(lockfile => "$psubfolder-watchdog");
LOGEND() if ($log);
exit $exit;

##############################################################################
# Actions
##############################################################################

sub credentials_set
{
	my $cfg = plugin_config();
	my $p = (ref($cfg->{polestar}) eq "HASH") ? $cfg->{polestar} : {};
	return (length(pt_trim($p->{email} // "")) && length($p->{password} // "")) ? 1 : 0;
}

sub do_start
{
	# A manual or boot start clears the marker.
	unlink($stopped_marker) if (-e $stopped_marker);

	if (bridge_running()) {
		wlog_event("OK", "The bridge is already running.");
		print "The bridge is already running.\n";
		return 0;
	}
	if (!bridge_installed()) {
		wlog_err("The Polestar library is not installed. Install it from the Update tab.");
		print "The Polestar library is not installed.\n";
		return 1;
	}
	if (!credentials_set()) {
		wlog_err("No Polestar ID configured. Enter it on the Settings tab.");
		print "No Polestar ID configured.\n";
		return 1;
	}

	my $mqtt = eval { LoxBerry::IO::mqtt_connectiondetails() } || {};
	if (!$mqtt->{brokerhost}) {
		wlog_warn("No MQTT broker details available from LoxBerry. The bridge will use the broker from config.json, if any.");
	}

	my $level   = derive_log_level();
	my $logfile = bridge_logfile();
	wlog_inf("Starting the bridge ($venv_python $bridge_py), log level $level.");

	my $pid = fork();
	if (!defined($pid)) {
		wlog_err("Could not fork: $!");
		return 1;
	}
	if ($pid == 0) {
		# Detach, so the bridge survives the watchdog and its caller.
		setsid();
		open(STDIN, "<", "/dev/null");
		open(STDOUT, ">>", $logfile) or open(STDOUT, ">", "/dev/null");
		open(STDERR, ">&", \*STDOUT);

		$ENV{POLESTARMQTT_CONFIG} = $config_file;
		$ENV{POLESTARMQTT_RUNDIR} = $runtime_dir;
		$ENV{LOG_LEVEL}           = $level;
		$ENV{LBHOMEDIR}           = $lbhomedir;
		if ($mqtt->{brokerhost}) {
			$ENV{POLESTARMQTT_MQTT_HOST} = $mqtt->{brokerhost};
			$ENV{POLESTARMQTT_MQTT_PORT} = $mqtt->{brokerport} || 1883;
			$ENV{POLESTARMQTT_MQTT_USER} = $mqtt->{brokeruser} // "";
			$ENV{POLESTARMQTT_MQTT_PASS} = $mqtt->{brokerpass} // "";
		}
		chdir($config_dir);
		exec($venv_python, $bridge_py, "run");
		exit 1;
	}

	write_pid($pid);
	# Give it a moment, so an immediate failure is reported.
	sleep 3;
	if (!bridge_running()) {
		wlog_err("The bridge exited right after the start. See the bridge log.");
		print "The bridge did not stay running. Check the bridge log.\n";
		return 1;
	}
	reset_failures();
	wlog_event("OK", "Bridge started (PID $pid).");
	print "Started the bridge (PID $pid).\n";
	return 0;
}

sub do_stop
{
	my ($manual) = @_;

	# Written even when nothing was running: the user asked for it to stay down.
	write_marker($stopped_marker) if ($manual);

	my $pid = read_pid();
	$pid = find_bridge_pid() if (!$pid || !process_is_bridge($pid));
	if (!$pid) {
		wlog_event("OK", "The bridge is not running.");
		print "The bridge is not running.\n";
		unlink($pid_file);
		return 0;
	}

	wlog_event("INFO", "Stopping the bridge (PID $pid).");
	kill("TERM", $pid);
	for (1 .. 20) {
		last if (!process_is_bridge($pid));
		select(undef, undef, undef, 0.25);
	}
	if (process_is_bridge($pid)) {
		wlog_warn("The bridge did not stop on TERM, sending KILL.");
		kill("KILL", $pid);
		select(undef, undef, undef, 0.5);
	}
	unlink($pid_file);

	if (process_is_bridge($pid)) {
		wlog_err("Could not stop the bridge (PID $pid).");
		print "Could not stop the bridge.\n";
		return 1;
	}
	wlog_event("OK", "Bridge stopped.");
	print "Stopped the bridge.\n";
	return 0;
}

sub do_restart
{
	my $rc = do_stop(0);
	return $rc if ($rc != 0);
	sleep 1;
	return do_start();
}

# Called every five minutes from cron. Silent unless it acts - no log call, so
# no logfile, on every "nothing to do" path.
sub do_check
{
	return 0 if (-e $stopped_marker);
	return 0 if (!bridge_installed());
	return 0 if (!credentials_set());   # fresh plugin: nothing to supervise yet

	if (bridge_running()) {
		reset_failures();
		return 0;
	}

	my $failures = read_failures() + 1;
	write_failures($failures);
	if ($failures > $max_failures) {
		wlog_err("The bridge failed $failures times in a row. Not restarting again until it is started manually.");
		return 1;
	}
	wlog_event("WARNING", "The bridge is not running (failure $failures of $max_failures). Restarting.");
	return do_start();
}

##############################################################################
# Process helpers
##############################################################################

sub bridge_logfile
{
	my $file = "$lbplogdir/bridge.log";
	make_path($lbplogdir) if (!-d $lbplogdir);
	return $file;
}

sub bridge_running
{
	my $pid = read_pid();
	return 1 if ($pid && process_is_bridge($pid));
	my $found = find_bridge_pid();
	write_pid($found) if ($found);
	return $found ? 1 : 0;
}

# Only our own instance counts: python interpreter + this plugin's script.
sub process_is_bridge
{
	my ($pid) = @_;
	return 0 if (!$pid || $pid !~ /\A\d+\z/ || !-d "/proc/$pid");
	open(my $fh, "<", "/proc/$pid/cmdline") or return 0;
	local $/;
	my $cmdline = <$fh> || "";
	close($fh);
	my @args = grep { defined($_) && $_ ne "" } split(/\0/, $cmdline);
	return 0 if (!@args);
	return 0 if ($args[0] !~ m{(?:\A|/)python[\d.]*\z});
	return (grep { $_ eq $bridge_py } @args) ? 1 : 0;
}

sub find_bridge_pid
{
	opendir(my $proc, "/proc") or return undef;
	my @pids = sort { $a <=> $b } grep { /\A\d+\z/ } readdir($proc);
	closedir($proc);
	foreach my $pid (@pids) {
		return $pid if (process_is_bridge($pid));
	}
	return undef;
}

sub read_whole_file
{
	my ($file) = @_;
	return undef if (!-e $file);
	open(my $fh, "<", $file) or return undef;
	local $/;
	my $content = <$fh>;
	close($fh);
	return $content;
}

sub read_pid
{
	my $pid = read_whole_file($pid_file);
	return undef if (!defined($pid));
	chomp($pid);
	return ($pid =~ /\A\d+\z/) ? $pid : undef;
}

sub write_pid
{
	my ($pid) = @_;
	open(my $fh, ">", $pid_file) or return;
	print $fh "$pid\n";
	close($fh);
}

sub read_failures
{
	my $count = read_whole_file($failure_file);
	return 0 if (!defined($count));
	chomp($count);
	return ($count =~ /\A\d+\z/) ? $count : 0;
}

sub write_failures
{
	my ($count) = @_;
	open(my $fh, ">", $failure_file) or return;
	print $fh "$count\n";
	close($fh);
}

sub reset_failures { unlink($failure_file) if (-e $failure_file); }

sub write_marker
{
	my ($file) = @_;
	my $fh;
	if (open($fh, ">", $file)) { print $fh "1\n"; close($fh); }
}
