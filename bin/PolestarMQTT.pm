package PolestarMQTT;

# Shared helpers for the Polestar MQTT plugin: configuration, installation
# state, the runtime snapshot written by the bridge, and log level mapping.
#
# Used by bin/watchdog.pl, bin/healthcheck and webfrontend/htmlauth/ajax.cgi.
# Structure after bin/MGiSMART.pm of the LoxBerry MG iSMART plugin
# (Michael Schlenstedt, Apache-2.0).

use strict;
use warnings;
use JSON::PP;
use LoxBerry::System;

use base 'Exporter';
our @EXPORT_OK = qw(
	plugin_config
	installed_version
	bridge_installed
	snapshot
	derive_log_level
	config_dir
	data_dir
	run_dir
	pt_trim
	is_true
);

sub config_dir { return $lbpconfigdir; }
sub data_dir   { return "$lbhomedir/data/plugins/$lbpplugindir"; }
sub run_dir    { return "/var/run/shm/$lbpplugindir"; }

sub _read_json
{
	my ($file) = @_;
	return undef if (!-e $file);
	open(my $fh, "<", $file) or return undef;
	local $/;
	my $raw = <$fh>;
	close($fh);
	return undef if (!defined($raw) || $raw !~ /\S/);
	my $data = eval { JSON::PP->new->relaxed->decode($raw) };
	return undef if ($@ || ref($data) ne "HASH");
	return $data;
}

# The whole config.json, or an empty hash.
sub plugin_config { return _read_json(config_dir() . "/config.json") || {}; }

# The library version recorded by polestar_pkg.sh, or an empty string.
sub installed_version
{
	my $data = _read_json(config_dir() . "/version.json");
	return $data ? ($data->{version} // "") : "";
}

sub bridge_installed
{
	return (-x data_dir() . "/venv/bin/python") ? 1 : 0;
}

# What the bridge last wrote to state.json on the RAM disk, or undef.
# Keys: updated (epoch), pid, lib_version, values (hash of subtopic => value).
sub snapshot { return _read_json(run_dir() . "/state.json"); }

# LoxBerry log level (0-7, rising verbosity) -> Python level name.
# 0 means "deliberately EMERGE" and "never set" at the same time, so it maps to
# INFO - a fresh plugin must not run silent.
sub derive_log_level
{
	my $lb = eval { LoxBerry::System::pluginloglevel() };
	$lb = 0 if (!defined($lb) || $lb !~ /\A\d+\z/);
	return "INFO"     if ($lb == 0);
	return "CRITICAL" if ($lb <= 2);
	return "ERROR"    if ($lb == 3);
	return "WARNING"  if ($lb == 4);
	return "INFO"     if ($lb == 5);
	return "DEBUG";
}

sub pt_trim
{
	my ($s) = @_;
	return "" if (!defined($s));
	$s =~ s/\A\s+//;
	$s =~ s/\s+\z//;
	return $s;
}

sub is_true
{
	my ($v) = @_;
	return 0 if (!defined($v));
	return ($v eq "1" || $v =~ /\A(?:true|on|yes)\z/i || (ref($v) && "$v" eq "1")) ? 1 : 0;
}

1;
