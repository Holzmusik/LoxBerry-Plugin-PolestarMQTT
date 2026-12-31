#!/usr/bin/perl

# AJAX endpoint for the web interface. Returns JSON. Mutating actions require
# POST; error messages are returned as keys and localized in the browser.
# Structure after webfrontend/htmlauth/ajax.cgi of the LoxBerry MG iSMART
# plugin (Michael Schlenstedt, Apache-2.0).

use strict;
use warnings;
use CGI;
use JSON::PP;
use POSIX ();
use IPC::Open2;
use File::Path qw(make_path);
use LoxBerry::System;
use lib $lbpbindir;
use LoxBerry::IO;
use PolestarMQTT qw(plugin_config installed_version bridge_installed snapshot derive_log_level pt_trim);

# Uploads are a CA certificate (a few KB) at most.
$CGI::POST_MAX = 1024 * 1024;
my $cgi    = CGI->new;
my $q      = $cgi->Vars;
my $action = $q->{action} || "";

my $watchdog    = "$lbpbindir/watchdog.pl";
my $pkg         = "$lbpbindir/polestar_pkg.sh";
my $bridge_py   = "$lbpbindir/polestar_bridge.py";
my $venv_python = "$lbhomedir/data/plugins/$lbpplugindir/venv/bin/python";
my $config_file = "$lbpconfigdir/config.json";
my $mqtttls_py  = "$lbpbindir/mqtttls.py";
my $ca_file     = "$lbpconfigdir/mqtt-ca.pem";

my $rundir        = "/var/run/shm/$lbpplugindir";
my $update_pid    = "$rundir/update.pid";
my $update_result = "$rundir/update.result";

my @MODES = qw(away home charging);

print $cgi->header(-type => "application/json", -charset => "utf-8", -expires => "now");

my $response = { ok => JSON::PP::false };

sub is_post { return (($ENV{REQUEST_METHOD} || "") eq "POST"); }
sub need_post { return { ok => JSON::PP::false, error_key => "UI_POST_REQUIRED" }; }
sub bool { return $_[0] ? JSON::PP::true : JSON::PP::false; }

##############################################################################
# SecurePIN
##############################################################################
#
# The configuration holds the Polestar ID, and the same ID can locate and
# command the car. The LoxBerry login alone is not enough for that, so reading
# or writing it, and the manual mode switch, need the SecurePIN as a second
# factor. Checked on the SERVER: a hidden form would protect nothing, anyone
# logged in could call this CGI directly. check_securepin() sleeps on failure,
# so it is called once per request and never cached.

sub securepin_ok
{
	my ($pin) = @_;
	return 0 if (!defined($pin) || $pin eq "");
	my $result = LoxBerry::System::check_securepin($pin);
	return (!defined($result) || $result == 0) ? 1 : 0;
}

sub require_pin
{
	my ($pin, $handler) = @_;
	return $handler->() if (securepin_ok($pin));
	return { ok => JSON::PP::false, error_key => "UI_PIN_REQUIRED" };
}

##############################################################################
# Bridge process
##############################################################################

sub br_status
{
	my (undef, $out) = LoxBerry::System::execute(command => "$watchdog --action=pid 2>/dev/null");
	$out = "" if (!defined($out));
	my ($pid) = $out =~ /(\d+)/;
	return {
		ok        => JSON::PP::true,
		running   => bool($pid),
		pid       => $pid ? int($pid) : 0,
		installed => bool(bridge_installed()),
	};
}

sub br_action
{
	my ($what) = @_;
	LoxBerry::System::execute(command => "$watchdog --action=$what 2>&1");
	return br_status();
}

##############################################################################
# Vehicle dashboard: the snapshot the bridge keeps on the RAM disk. No MQTT
# client needed here, and no extra load on the broker.
##############################################################################

# Vehicle picture: Polestar's render of the configured car (order page -> right
# click on the car -> copy image address). Same rules as vehicle_image_url() in
# polestar_bridge.py: only car-images.polestar.com, query string rebuilt.
my $IMAGE_RE = qr{\Ahttps://car-images\.polestar\.com/[A-Za-z0-9/_.\-]+\.png\z};
my $IMAGE_DEFAULT_ANGLE = 3;

# Vehicles: same rules as clean_vehicles() in polestar_bridge.py. The id is the
# topic level <prefix><id>/..., so it must not clash with account-level topics.
my $VEHICLE_ID_RE = qr{\A[a-z0-9][a-z0-9_-]{0,23}\z};
my $VIN_RE        = qr{\A[A-HJ-NPR-Z0-9]{17}\z};
my %RESERVED_IDS  = map { $_ => 1 } qw(set cmd info status state error vehicles cmd_result mode);
my $MAX_VEHICLES  = 5;

sub image_base
{
	my ($url) = @_;
	$url = pt_trim($url // "");
	$url =~ s/\?.*\z//s;
	return ($url =~ $IMAGE_RE) ? $url : "";
}

sub image_angle
{
	my ($a) = @_;
	return ($a // "") =~ /\A[0-5]\z/ ? int($a) : $IMAGE_DEFAULT_ANGLE;
}

sub image_rotate
{
	my ($angle, $rotate) = @_;
	# Upright top view only makes sense for the top view (angle 5).
	return ($angle == 5 && ($rotate // 0) eq "90") ? 90 : 0;
}

# Display name of a vehicle: only for the web UI, free text (upper case, spaces,
# umlauts), unlike the id, which is part of the topics. No control characters,
# at most 32 characters. The UI inserts it as text, never as HTML.
sub display_name
{
	my ($raw) = @_;
	my $name = pt_trim($raw // "");
	$name =~ s/[\x00-\x1f\x7f]//g;
	return substr($name, 0, 32);
}

# The configured vehicles, normalized. Settings from before 0.4.0 (one VIN and
# one picture directly in "polestar") appear as vehicle "car1" - the same
# migration as migrate_config() in polestar_bridge.py; written on the next save.
sub config_vehicles
{
	my ($c) = @_;
	my $ps   = ref($c->{polestar}) eq "HASH" ? $c->{polestar} : {};
	my $list = ref($c->{vehicles}) eq "ARRAY" ? $c->{vehicles} : [];
	if (!@$list && (length($ps->{vin} // "") || length($ps->{image_url} // ""))) {
		$list = [{ id => "car1", vin => $ps->{vin}, image_url => $ps->{image_url},
		           image_angle => $ps->{image_angle}, image_rotate => $ps->{image_rotate} }];
	}
	my @out;
	foreach my $e (@$list) {
		next if (ref($e) ne "HASH");
		my $angle = image_angle($e->{image_angle});
		push @out, {
			id           => lc(pt_trim($e->{id} // "")),
			name         => display_name($e->{name}),
			vin          => uc(pt_trim($e->{vin} // "")),
			image_url    => image_base($e->{image_url}),
			image_angle  => $angle,
			image_rotate => image_rotate($angle, $e->{image_rotate}),
		};
	}
	return \@out;
}

# Vehicles the bridge found in the account (its retained "vehicles" topic).
sub found_vehicles
{
	my ($snap) = @_;
	return [] if (!$snap || ref($snap->{values}) ne "HASH" || !defined($snap->{values}{vehicles}));
	my $list = eval { JSON::PP->new->decode($snap->{values}{vehicles}) };
	return (ref($list) eq "ARRAY") ? $list : [];
}

sub vehicle_status
{
	my $snap     = snapshot();
	my $vehicles = config_vehicles(plugin_config());
	# Pictures are built from config.json on every request: no PIN needed, they
	# are not secret, and they are there even before the bridge ever ran.
	my %images;
	foreach my $e (@$vehicles) {
		next if (!length($e->{image_url}));
		$images{$e->{id}} = { url => "$e->{image_url}?angle=$e->{image_angle}&w=960", rotate => $e->{image_rotate} };
	}
	my %common = (
		ok         => JSON::PP::true,
		now        => time(),
		images     => \%images,
		configured => [ map { $_->{id} } @$vehicles ],
		names      => { map { $_->{id} => $_->{name} } grep { length($_->{name}) } @$vehicles },
	);
	if (!$snap || ref($snap->{values}) ne "HASH") {
		return { %common, available => JSON::PP::false };
	}
	return {
		%common,
		available   => JSON::PP::true,
		age         => $snap->{updated} ? time() - $snap->{updated} : undef,
		lib_version => $snap->{lib_version} // "",
		values      => $snap->{values},
	};
}

# Manual mode switch (useful for testing without Loxone). Published like
# Loxone would, through LoxBerry's own MQTT helper: on <prefix><id>/set/mode
# for one vehicle, on <prefix>set/mode for all.
sub set_mode
{
	my ($mode, $vehicle) = @_;
	$mode    = lc(pt_trim($mode // ""));
	$vehicle = lc(pt_trim($vehicle // ""));
	return { ok => JSON::PP::false, error_key => "UI_MODE_INVALID" } if (!grep { $_ eq $mode } @MODES);
	return { ok => JSON::PP::false, error_key => "UI_VEHICLE_ID_INVALID" }
		if (length($vehicle) && ($vehicle !~ $VEHICLE_ID_RE || $RESERVED_IDS{$vehicle}));

	my $cfg    = plugin_config();
	my $prefix = (ref($cfg->{mqtt}) eq "HASH" ? $cfg->{mqtt}{topic_prefix} : "") || "polestar/";
	$prefix .= "/" if ($prefix !~ m{/\z});
	my $topic = length($vehicle) ? "${prefix}${vehicle}/set/mode" : "${prefix}set/mode";
	my $ok = eval { LoxBerry::IO::mqtt_set($topic, $mode); 1; };
	return { ok => JSON::PP::false, error_key => "UI_MQTT_FAILED" } if (!$ok);
	return { ok => JSON::PP::true, mode => $mode, vehicle => $vehicle };
}

##############################################################################
# Configuration
##############################################################################

sub read_config_file
{
	return {} if (!-e $config_file);
	open(my $fh, "<", $config_file) or return {};
	local $/;
	my $raw = <$fh>;
	close($fh);
	return {} if (!defined($raw) || $raw !~ /\S/);
	my $data = eval { JSON::PP->new->relaxed->decode($raw) };
	return {} if ($@ || ref($data) ne "HASH");
	return $data;
}

# Through a temporary file, so an interrupted write cannot truncate the config.
sub write_config_file
{
	my ($data) = @_;
	my $tmp = "$config_file.tmp";
	open(my $fh, ">", $tmp) or return 0;
	chmod(0600, $tmp);
	print $fh JSON::PP->new->utf8->pretty->canonical->encode($data);
	close($fh);
	return rename($tmp, $config_file) ? 1 : 0;
}

# The password goes to the bridge on STDIN (never as an argument, so it is not
# visible in "ps"); the answer is "enc:..." from AES-256-GCM with secret.key.
sub encrypt_secret
{
	my ($plain) = @_;
	return "" if (!defined($plain) || $plain eq "");
	return undef if (!-x $venv_python);
	my ($out, $in);
	my $pid = eval { open2($out, $in, $venv_python, $bridge_py, "encrypt", "--config", $config_file) };
	return undef if (!$pid);
	print $in $plain;
	close($in);
	my $enc = do { local $/; <$out> };
	close($out);
	waitpid($pid, 0);
	return undef if ($? != 0 || !defined($enc));
	$enc =~ s/\s+\z//;
	return length($enc) ? $enc : undef;
}

sub config_get
{
	my $c  = read_config_file();
	my $ps = ref($c->{polestar}) eq "HASH" ? $c->{polestar} : {};
	my $m  = ref($c->{mqtt}) eq "HASH" ? $c->{mqtt} : {};
	my $po = ref($c->{polling}) eq "HASH" ? $c->{polling} : {};
	return {
		ok => JSON::PP::true,
		# The password itself is never sent back - only whether one is stored.
		config => {
			email          => $ps->{email} // "",
			password_set   => bool(length($ps->{password} // "")),
			allow_commands => bool($ps->{allow_commands}),
			allow_unlock   => bool($ps->{allow_unlock}),
			allow_charge   => bool($ps->{allow_charge}),
			vehicles      => config_vehicles($c),
			topic_prefix   => $m->{topic_prefix} // "polestar/",
			mqtt_tls       => bool($m->{tls}),
			mqtt_tls_port  => $m->{tls_port} || 8883,
			mqtt_tls_host  => $m->{tls_host} // "",
			home_s         => $po->{home_s}         // 1800,
			away_s         => $po->{away_s}         // 900,
			charging_s     => $po->{charging_s}     // 300,
			full_refresh_s => $po->{full_refresh_s} // 3600,
			default_mode   => $c->{default_mode} // "away",
			update_channel => (($c->{update_channel} // "") eq "prerelease") ? "prerelease" : "release",
		},
		log_level => derive_log_level(),
		# What the bridge found in the account, so VINs can be assigned.
		found     => found_vehicles(snapshot()),
	};
}

sub config_set
{
	my ($json) = @_;
	my $in = eval { JSON::PP->new->decode(defined($json) ? $json : "") };
	return { ok => JSON::PP::false, error_key => "UI_AJAX_FAILED" } if ($@ || ref($in) ne "HASH");

	my %poll;
	foreach my $key (qw(home_s away_s charging_s full_refresh_s)) {
		my $v = pt_trim($in->{$key} // "");
		# Polling faster than every 30 s could keep the car awake and drain the
		# 12 V battery; refuse rather than clamp silently.
		return { ok => JSON::PP::false, error_key => "UI_POLL_INVALID", detail => $key }
			if ($v !~ /\A\d+\z/ || $v < 30 || $v > 86400);
		$poll{$key} = int($v);
	}
	my $mode = lc(pt_trim($in->{default_mode} // "away"));
	return { ok => JSON::PP::false, error_key => "UI_MODE_INVALID" } if (!grep { $_ eq $mode } @MODES);

	my $prefix = pt_trim($in->{topic_prefix} // "polestar/");
	$prefix = "polestar/" if ($prefix eq "");
	return { ok => JSON::PP::false, error_key => "UI_PREFIX_INVALID" } if ($prefix =~ /[+#\s]/);
	$prefix .= "/" if ($prefix !~ m{/\z});

	# MQTT over TLS. The host is the address the broker certificate names
	# (empty = the broker LoxBerry reports).
	my ($tls, $tls_port, $tls_host) = tls_fields($in);
	return { ok => JSON::PP::false, error_key => "UI_TLS_PORT_INVALID" } if (!defined($tls_port));
	return { ok => JSON::PP::false, error_key => "UI_TLS_HOST_INVALID" } if (!defined($tls_host));

	# Vehicles. A completely empty row is ignored; everything else must be valid.
	my $rows = ref($in->{vehicles}) eq "ARRAY" ? $in->{vehicles} : [];
	my (@vehicles, %ids, %vins);
	foreach my $e (@$rows) {
		next if (ref($e) ne "HASH");
		my $id        = lc(pt_trim($e->{id} // ""));
		my $vin       = uc(pt_trim($e->{vin} // ""));
		my $image_raw = pt_trim($e->{image_url} // "");
		my $name      = display_name($e->{name});
		next if (!length($id) && !length($vin) && !length($image_raw) && !length($name));
		return { ok => JSON::PP::false, error_key => "UI_VEHICLE_ID_INVALID", detail => $id }
			if ($id !~ $VEHICLE_ID_RE || $RESERVED_IDS{$id});
		return { ok => JSON::PP::false, error_key => "UI_VEHICLE_ID_DUP", detail => $id } if ($ids{$id}++);
		if (length($vin)) {
			return { ok => JSON::PP::false, error_key => "UI_VIN_INVALID", detail => $id } if ($vin !~ $VIN_RE);
			return { ok => JSON::PP::false, error_key => "UI_VIN_DUP", detail => $id } if ($vins{$vin}++);
		}
		# Empty = no picture. Anything else must be a car-images.polestar.com PNG.
		my $image_url = image_base($image_raw);
		return { ok => JSON::PP::false, error_key => "UI_IMAGE_INVALID", detail => $id }
			if (length($image_raw) && !length($image_url));
		my $angle = image_angle($e->{image_angle});
		push @vehicles, { id => $id, name => $name, vin => $vin, image_url => $image_url,
		                  image_angle => $angle, image_rotate => image_rotate($angle, $e->{image_rotate}) };
	}
	return { ok => JSON::PP::false, error_key => "UI_VEHICLES_MAX" } if (@vehicles > $MAX_VEHICLES);

	my $c = read_config_file();
	$c->{polestar} = {} if (ref($c->{polestar}) ne "HASH");
	$c->{mqtt}     = {} if (ref($c->{mqtt}) ne "HASH");
	$c->{polling}  = {} if (ref($c->{polling}) ne "HASH");

	$c->{polestar}{email} = pt_trim($in->{email} // "");
	$c->{polestar}{allow_commands} = bool($in->{allow_commands});
	# Unlocking is separate and only meaningful with commands enabled.
	$c->{polestar}{allow_unlock}   = bool($in->{allow_commands} && $in->{allow_unlock});
	# Charge now / stop likewise (overrides the charge schedule).
	$c->{polestar}{allow_charge}   = bool($in->{allow_commands} && $in->{allow_charge});
	# The single-vehicle keys of before 0.4.0 are replaced by the list.
	delete @{ $c->{polestar} }{qw(vin image_url image_angle image_rotate)};
	$c->{vehicles} = \@vehicles;

	if (defined($in->{password}) && length($in->{password})) {
		my $enc = encrypt_secret($in->{password});
		return { ok => JSON::PP::false, error_key => "UI_ENCRYPT_FAILED" } if (!defined($enc));
		$c->{polestar}{password} = $enc;
	}

	$c->{mqtt}{topic_prefix} = $prefix;
	$c->{mqtt}{tls}          = bool($tls);
	$c->{mqtt}{tls_port}     = $tls_port;
	$c->{mqtt}{tls_host}     = $tls_host;
	$c->{polling}{$_} = $poll{$_} foreach (keys %poll);
	$c->{default_mode} = $mode;

	return { ok => JSON::PP::false, error_key => "UI_SAVE_FAILED" } if (!write_config_file($c));
	return { ok => JSON::PP::true };
}

##############################################################################
# MQTT over TLS: CA certificate and connection test (bin/mqtttls.py)
##############################################################################

my $HOST_RE = qr{\A[A-Za-z0-9.:\-]{0,253}\z};

# Returns (tls, port, host); port or host undef when invalid.
sub tls_fields
{
	my ($in) = @_;
	my $tls  = ($in->{mqtt_tls} && $in->{mqtt_tls} ne "false") ? 1 : 0;
	my $port = pt_trim($in->{mqtt_tls_port} // "8883");
	$port = "8883" if ($port eq "");
	$port = ($port =~ /\A\d{1,5}\z/ && $port >= 1 && $port <= 65535) ? int($port) : undef;
	my $host = pt_trim($in->{mqtt_tls_host} // "");
	$host = undef if ($host !~ $HOST_RE);
	return ($tls, $port, $host);
}

# Runs mqtttls.py with the venv Python, list form (no shell), and decodes
# its single JSON line.
sub run_mqtttls
{
	my (@args) = @_;
	return { ok => JSON::PP::false, error_key => "UI_LIB_MISSING" } if (!-x $venv_python);
	my ($out, $in);
	my $pid = eval { open2($out, $in, $venv_python, $mqtttls_py, @args) };
	return { ok => JSON::PP::false, error_key => "UI_AJAX_FAILED" } if (!$pid);
	close($in);
	my $text = do { local $/; <$out> };
	close($out);
	waitpid($pid, 0);
	my $res = eval { JSON::PP->new->decode($text // "") };
	return (ref($res) eq "HASH") ? $res : { ok => JSON::PP::false, error_key => "UI_AJAX_FAILED" };
}

sub mqtt_ca_info { return run_mqtttls("ca-info", $ca_file); }

sub mqtt_ca_upload
{
	my $fh = $cgi->upload("cafile");
	return { ok => JSON::PP::false, error_key => "UI_CA_INVALID" } if (!$fh);
	my $data = "";
	binmode($fh);
	read($fh, $data, 256 * 1024 + 1);
	return { ok => JSON::PP::false, error_key => "UI_CA_INVALID" }
		if (!length($data) || length($data) > 256 * 1024);

	my $tmp = "$lbpconfigdir/.mqtt-ca-upload.$$";
	my $old = umask(0077);
	my $ok = open(my $out, ">", $tmp);
	umask($old);
	return { ok => JSON::PP::false, error_key => "UI_SAVE_FAILED" } if (!$ok);
	binmode($out);
	print $out $data;
	close($out);

	# Suggest the address the certificate names, starting from the form value
	# or the broker LoxBerry reports.
	my $host = pt_trim($q->{mqtt_tls_host} // "");
	if ($host eq "") {
		my $mqtt = eval { LoxBerry::IO::mqtt_connectiondetails() } || {};
		$host = $mqtt->{brokerhost} // "";
	}
	$host = "" if ($host !~ $HOST_RE);
	my $res = run_mqtttls("ca-import", $tmp, $ca_file, $host);
	unlink($tmp);
	$res = { ok => JSON::PP::false, error_key => "UI_CA_INVALID" } if (!$res->{ok} && !$res->{error_key});
	return $res;
}

sub mqtt_ca_remove
{
	unlink($ca_file) if (-e $ca_file);
	return { ok => bool(!-e $ca_file), present => JSON::PP::false };
}

# Tests the values from the form, so it works before saving. The broker
# credentials go to the child through the environment, never as arguments.
sub mqtt_test
{
	my ($tls, $port, $host) = tls_fields($q);
	return { ok => JSON::PP::false, error_key => "UI_TLS_PORT_INVALID" } if (!defined($port));
	return { ok => JSON::PP::false, error_key => "UI_TLS_HOST_INVALID" } if (!defined($host));
	my $mqtt = eval { LoxBerry::IO::mqtt_connectiondetails() } || {};
	local $ENV{POLESTARMQTT_MQTT_HOST} = $mqtt->{brokerhost} // "";
	local $ENV{POLESTARMQTT_MQTT_PORT} = $mqtt->{brokerport} || 1883;
	local $ENV{POLESTARMQTT_MQTT_USER} = $mqtt->{brokeruser} // "";
	local $ENV{POLESTARMQTT_MQTT_PASS} = $mqtt->{brokerpass} // "";
	my $res = run_mqtttls("mqtt-test", $config_file, $tls, $port, $host);
	$res->{tested} = JSON::PP::true;
	return $res;
}

# Only the release channel; kept out of the PIN so the Update tab need not ask.
sub set_channel
{
	my ($channel) = @_;
	$channel = (pt_trim($channel // "") eq "prerelease") ? "prerelease" : "release";
	my $c = read_config_file();
	$c->{update_channel} = $channel;
	return { ok => JSON::PP::false, error_key => "UI_SAVE_FAILED" } if (!write_config_file($c));
	return { ok => JSON::PP::true, channel => $channel };
}

##############################################################################
# Version and update
##############################################################################

# PyPI versions follow PEP 440, where a pre-release comes BEFORE its release:
# 0.4.0.dev1 < 0.4.0a1 < 0.4.0b5 < 0.4.0rc1 < 0.4.0 < 0.4.0.post1. dpkg reads
# "0.4.0b5" as 0.4.0 plus a suffix, i.e. newer than 0.4.0, and would never offer
# the release over its own beta. In dpkg syntax "~" sorts before everything,
# even the end of the string, so the pre-release markers get one ("~~" for dev,
# which comes before alpha). PyPI hands out normalized versions (a, b, rc, dev).
sub dpkg_version
{
	my ($v) = @_;
	$v = lc($v);
	$v =~ s/[._-]?dev(\d*)/~~dev$1/;
	$v =~ s/(\d)[._-]?(a|b|rc)(\d*)/$1~$2$3/;
	return $v;
}

sub version_info
{
	my ($force) = @_;
	my $current = installed_version();

	my $arg = $force ? "available force" : "available";
	my (undef, $available) = LoxBerry::System::execute(command => "$pkg $arg 2>/dev/null");
	$available = pt_trim($available // "");

	my (undef, $channel) = LoxBerry::System::execute(command => "$pkg channel 2>/dev/null");
	$channel = (pt_trim($channel // "") eq "prerelease") ? "prerelease" : "release";

	my $update = 0;
	if (length($current) && length($available)) {
		# dpkg orders version strings properly once pre-releases are marked with
		# "~" (dpkg_version); "!=" would also offer a downgrade.
		$update = 1 if (system("dpkg", "--compare-versions", dpkg_version($available), "gt",
		                       dpkg_version($current)) == 0);
	}
	elsif (!length($current) && length($available)) {
		$update = 1;
	}

	return {
		ok               => JSON::PP::true,
		current          => $current,
		available        => $available,
		channel          => $channel,
		installed        => bool(bridge_installed()),
		update_available => bool($update),
	};
}

# pip takes minutes on a Raspberry Pi, far longer than a web request may last:
# detach it and let the browser poll update_status().
sub update_run
{
	return { ok => JSON::PP::true, started => JSON::PP::true } if (update_is_running());

	make_path($rundir) if (!-d $rundir);
	unlink($update_result);

	my $pid = fork();
	return { ok => JSON::PP::false, error_key => "UI_UPDATE_START_FAILED" } if (!defined($pid));

	if ($pid == 0) {
		POSIX::setsid();
		open(STDIN, "<", "/dev/null");
		open(STDOUT, ">", "/dev/null");
		open(STDERR, ">&", \*STDOUT);
		# polestar_pkg.sh upgrade writes update.log and update.result itself and
		# restarts the bridge afterwards.
		{ exec { $pkg } $pkg, "upgrade"; }
		POSIX::_exit(255);
	}

	if (open(my $fh, ">", $update_pid)) {
		print $fh "$pid\n";
		close($fh);
	}
	return { ok => JSON::PP::true, started => JSON::PP::true };
}

sub update_is_running
{
	return 0 if (!-e $update_pid);
	open(my $fh, "<", $update_pid) or return 0;
	my $pid = <$fh>;
	close($fh);
	$pid = "" if (!defined($pid));
	chomp($pid);
	return 0 if ($pid !~ /\A\d+\z/);
	return (-d "/proc/$pid") ? 1 : 0;
}

sub update_status
{
	my $running = update_is_running();
	my $rc;
	if (!$running && -e $update_result) {
		if (open(my $fh, "<", $update_result)) {
			my $line = <$fh>;
			close($fh);
			chomp($line) if (defined($line));
			$rc = $line if (defined($line) && $line =~ /\A\d+\z/);
		}
	}
	return {
		ok       => JSON::PP::true,
		running  => bool($running),
		finished => bool(!$running && defined($rc)),
		success  => bool(defined($rc) && $rc == 0),
	};
}

##############################################################################
# Dispatch
##############################################################################

if    ($action eq "br-status")   { $response = br_status(); }
elsif ($action eq "br-start")    { $response = is_post() ? br_action("start")   : need_post(); }
elsif ($action eq "br-stop")     { $response = is_post() ? br_action("stop")    : need_post(); }
elsif ($action eq "br-restart")  { $response = is_post() ? br_action("restart") : need_post(); }
elsif ($action eq "vehicle")     { $response = vehicle_status(); }
elsif ($action eq "set-mode") {
	$response = is_post() ? require_pin($q->{secpin}, sub { set_mode($q->{mode}, $q->{vehicle}) }) : need_post();
}
elsif ($action eq "checksecpin") {
	my $result = LoxBerry::System::check_securepin($q->{secpin});
	$response = { ok => JSON::PP::true, error => defined($result) ? int($result) : 0 };
}
elsif ($action eq "config-get")  { $response = require_pin($q->{secpin}, \&config_get); }
elsif ($action eq "config-set") {
	$response = is_post() ? require_pin($q->{secpin}, sub { config_set($q->{config}) }) : need_post();
}
elsif ($action eq "mqtt-ca-info") {
	$response = is_post() ? require_pin($q->{secpin}, \&mqtt_ca_info) : need_post();
}
elsif ($action eq "mqtt-ca-upload") {
	$response = is_post() ? require_pin($q->{secpin}, \&mqtt_ca_upload) : need_post();
}
elsif ($action eq "mqtt-ca-remove") {
	$response = is_post() ? require_pin($q->{secpin}, \&mqtt_ca_remove) : need_post();
}
elsif ($action eq "mqtt-test") {
	$response = is_post() ? require_pin($q->{secpin}, \&mqtt_test) : need_post();
}
elsif ($action eq "set-channel") { $response = is_post() ? set_channel($q->{channel}) : need_post(); }
elsif ($action eq "version-info")    { $response = version_info(0); }
elsif ($action eq "version-refresh") { $response = is_post() ? version_info(1) : need_post(); }
elsif ($action eq "update-run")      { $response = is_post() ? update_run() : need_post(); }
elsif ($action eq "update-status")   { $response = update_status(); }
else { $response = { ok => JSON::PP::false, error_key => "UI_UNKNOWN_ACTION" }; }

print JSON::PP->new->utf8->canonical->encode($response);
exit;
