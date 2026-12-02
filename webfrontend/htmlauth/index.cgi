#!/usr/bin/perl

# Polestar MQTT web interface.
#
# LoxBerry Design System (lb-* classes), not jQuery Mobile: the fourth argument
# to lbheader() is "nojqm". Tabs are selected through ?form=, one template per
# tab; all data comes from ajax.cgi. Structure after index.cgi of the LoxBerry
# MG iSMART plugin (Michael Schlenstedt, Apache-2.0).

use strict;
use warnings;
use CGI;
use LoxBerry::System;
use LoxBerry::Web;
use LoxBerry::Log;

my $cgi = CGI->new;
my $q   = $cgi->Vars;

my $version = LoxBerry::System::pluginversion();

$q->{form} = "vehicle" if (!$q->{form});

my $template;
my $templateout;
my %L;

if ($q->{form} eq "settings") {
	$template = LoxBerry::System::read_file("$lbptemplatedir/tab_settings.html");
	&preparetemplate();
}
elsif ($q->{form} eq "update") {
	$template = LoxBerry::System::read_file("$lbptemplatedir/tab_update.html");
	&preparetemplate();
}
elsif ($q->{form} eq "logfiles") {
	$template = LoxBerry::System::read_file("$lbptemplatedir/tab_logfiles.html");
	&preparetemplate();
	$templateout->param("LOGLIST", LoxBerry::Web::loglist_html());
}
else {
	$q->{form} = "vehicle";
	$template = LoxBerry::System::read_file("$lbptemplatedir/tab_vehicle.html");
	&preparetemplate();
}

&printtemplate();
exit;

sub preparetemplate
{
	# The shared JavaScript runs through HTML::Template too, so it can use
	# <TMPL_VAR> for localized strings.
	$template .= LoxBerry::System::read_file("$lbptemplatedir/javascript.js");

	$templateout = HTML::Template->new_scalar_ref(
		\$template,
		global_vars       => 1,
		loop_context_vars => 1,
		die_on_bad_params => 0,
	);
	%L = LoxBerry::System::readlanguage($templateout, "language.ini");

	our %navbar;
	my $i = 10;
	foreach my $tab (["vehicle", "TAB_VEHICLE"], ["settings", "TAB_SETTINGS"],
	                 ["update", "TAB_UPDATE"], ["logfiles", "TAB_LOGFILES"]) {
		$navbar{$i}{Name}   = $L{"COMMON.$tab->[1]"};
		$navbar{$i}{URL}    = "index.cgi?form=$tab->[0]";
		$navbar{$i}{active} = 1 if ($q->{form} eq $tab->[0]);
		$i += 10;
	}
	return();
}

sub printtemplate
{
	LoxBerry::Web::lbheader($L{'COMMON.PLUGIN_TITLE'} . " V$version",
		"https://github.com/Holzmusik/LoxBerry-Plugin-PolestarMQTT", "", "nojqm");
	print LoxBerry::Log::get_notifications_html($lbpplugindir);
	print $templateout->output();
	LoxBerry::Web::lbfooter();
	return();
}
