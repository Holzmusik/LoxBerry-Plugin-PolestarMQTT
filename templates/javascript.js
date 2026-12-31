<script>

// Shared JavaScript for all tabs. Appended to every template, so it may use
// TMPL_VAR tags for localized strings. Data comes from ajax.cgi (relative URL).
// Structure after javascript.js of the LoxBerry MG iSMART plugin (Apache-2.0).

// Styles that are not part of the LoxBerry Design System. Neutral colours only:
// no manufacturer branding.
(function() {
	var css =
		".gwsvc{display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:10px;text-shadow:none;padding:6px 0;}" +
		".gwsvc-info{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:center;}" +
		".gwsvc-btns{display:flex;flex-wrap:wrap;gap:4px;justify-content:center;align-items:center;}" +
		".gwsvc-label{color:var(--lb-text);}" +
		".gwsvc-box{padding:7px 12px;box-sizing:border-box;border-radius:5px;background:#dfdfdf;border:1px solid #7E7E7E;min-width:130px;max-width:100%;text-align:center;color:#333;}" +
		".gwsvc-small{font-size:80%;}" +
		".gwsvc-btn{display:inline-flex;align-items:center;gap:8px;background:#f6f6f6;border:1px solid #ddd;border-radius:5px;padding:6px 12px;color:#333;font-size:12.5px;font-weight:bold;line-height:1;text-decoration:none;cursor:pointer;}" +
		".gwsvc-btn:hover{background:#ededed;}" +
		".gwsvc-ico{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;background:rgba(0,0,0,.3);color:#fff;font-size:12px;}" +
		".lb-form-label{white-space:nowrap;}" +
		".ps-mono{font-family:var(--lb-font-mono);}" +
		".ps-hint{color:var(--lb-text-muted);font-size:.9rem;line-height:1.6;margin:0 0 16px;}" +
		// Security notice: loud on purpose, it is about location and remote control.
		".ps-warning{background:#fdecea;border:1px solid #d0021b;border-left:6px solid #d0021b;border-radius:5px;padding:12px 16px;margin:0 0 20px;color:#5c1210;text-shadow:none;font-size:.9rem;line-height:1.55;}" +
		".ps-warning p{margin:0 0 8px;}.ps-warning p:last-child{margin-bottom:0;}" +
		".ps-warning-title{font-weight:700;color:#d0021b;text-transform:uppercase;letter-spacing:.02em;}" +
		// Own button style: the theme's lb-btn is light-on-transparent in dark mode, invisible on the pink box.
		".ps-warning .ps-warning-actions{text-align:right;margin:4px 0 0;}" +
		".ps-warning a.ps-warning-ack{display:inline-block;padding:5px 14px;border:1px solid #d0021b;border-radius:5px;background:#fff;" +
			"color:#d0021b;font-weight:600;font-size:.85rem;line-height:1.3;text-decoration:none;text-shadow:none;cursor:pointer;}" +
		".ps-warning a.ps-warning-ack:hover{background:#d0021b;color:#fff;}" +
		".ps-warning-show{margin:0 0 14px;font-size:.85rem;}.ps-warning-show a{color:#f5a3a3;text-decoration:none;}.ps-warning-show a:hover{text-decoration:underline;}" +
		".ps-pin{max-width:420px;margin:0 auto;padding:16px;border:1px solid var(--lb-border,#ccc);border-radius:5px;text-align:center;}" +
		".ps-pin-row{display:flex;gap:8px;align-items:center;margin:10px 0;}.ps-pin-row .lb-input{flex:1;min-width:0;}" +
		// Dashboard
		".ps-hero{display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:28px;padding:22px 16px;margin:0 0 20px;border-radius:14px;" +
			"background:linear-gradient(135deg,#1d2127 0%,#2b323b 100%);color:#f2f4f6;text-shadow:none;}" +
		".ps-ring{position:relative;width:150px;height:150px;flex:0 0 auto;}" +
		".ps-ring svg{width:100%;height:100%;transform:rotate(-90deg);}" +
		".ps-ring circle{fill:none;stroke-width:9;}" +
		".ps-ring-bg{stroke:rgba(255,255,255,.14);}" +
		".ps-ring-fg{stroke:#9ad04c;stroke-linecap:round;stroke-dasharray:326.7;stroke-dashoffset:326.7;transition:stroke-dashoffset .8s ease,stroke .4s;}" +
		".ps-ring-text{position:absolute;inset:0;display:flex;align-items:baseline;justify-content:center;padding-top:44px;font-size:2.7rem;font-weight:300;letter-spacing:-.02em;}" +
		".ps-ring-text small{font-size:1.1rem;margin-left:2px;opacity:.7;}" +
		".ps-hero-info{display:flex;flex-direction:column;gap:10px;min-width:200px;}" +
		".ps-chip-row{display:flex;flex-wrap:wrap;gap:6px;}" +
		".ps-chip{display:inline-block;padding:3px 11px;border-radius:999px;background:rgba(255,255,255,.12);font-size:.8rem;letter-spacing:.03em;text-transform:uppercase;}" +
		".ps-chip.ok{background:#3d6b1d;}.ps-chip.err{background:#a3182b;}.ps-chip.warn{background:#8a5a0a;}" +
		".ps-range{font-size:2rem;font-weight:300;}.ps-range small{font-size:1rem;opacity:.7;}" +
		".ps-age{font-size:.8rem;opacity:.65;}" +
		// Vehicle picture (16:9 PNG with transparent background). "rot" = top
		// view turned upright (front up), like in the Polestar app: the box is
		// portrait, the image inside is turned 90 degrees clockwise.
		".ps-car{flex:1 1 340px;max-width:560px;display:flex;align-items:center;justify-content:center;}" +
		".ps-car img{display:block;width:100%;height:auto;}" +
		".ps-car.rot{flex:0 0 auto;width:180px;height:320px;position:relative;}" +
		".ps-car.rot img{position:absolute;width:320px;left:50%;top:50%;transform:translate(-50%,-50%) rotate(90deg);}" +
		".ps-car-preview{display:flex;justify-content:center;margin-top:12px;padding:14px;border-radius:14px;" +
			"background:linear-gradient(135deg,#1d2127 0%,#2b323b 100%);}" +
		".ps-modes{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;}" +
		".ps-modes .lb-btn.active{background:#2b323b;border-color:#2b323b;color:#fff;}" +
		// Columns filled by vCards (each card into the shortest one): the cards differ a lot in height
		// (exterior/health are long), a grid would leave big gaps.
		".ps-cards{display:flex;gap:14px;align-items:flex-start;margin:0 0 20px;}" +
		".ps-col{flex:1 1 0;min-width:0;display:flex;flex-direction:column;gap:14px;}" +
		".ps-card{border:1px solid var(--lb-border,#ddd);border-radius:10px;padding:12px 14px;background:var(--lb-bg-card,transparent);}" +
		".ps-card h3{margin:0 0 8px;font-size:.8rem;text-transform:uppercase;letter-spacing:.06em;color:var(--lb-text-muted);}" +
		".ps-row{display:flex;justify-content:space-between;gap:12px;padding:3px 0;border-bottom:1px dashed rgba(128,128,128,.2);font-size:.9rem;}" +
		".ps-row:last-child{border-bottom:0;}.ps-k{color:var(--lb-text-muted);flex:1 1 auto;min-width:0;}" +
		// Values keep their width (enum names like DISCONNECTED must not break mid-word); only a value wider than the
		// card breaks, the label wraps instead.
		".ps-v{font-family:var(--lb-font-mono);text-align:right;flex:0 0 auto;max-width:65%;overflow-wrap:anywhere;}" +
		".ps-empty{text-align:center;color:var(--lb-text-muted);padding:20px;}" +
		// Account line and one block per vehicle.
		".ps-account{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:10px 16px;margin:0 0 14px;border-radius:10px;" +
			"background:linear-gradient(135deg,#1d2127 0%,#2b323b 100%);color:#f2f4f6;text-shadow:none;font-size:.9rem;}" +
		".ps-account-label{font-weight:700;}.ps-account-err{opacity:.85;}.ps-account-lib{margin-left:auto;opacity:.6;font-size:.8rem;}" +
		".ps-veh{margin:0 0 28px;}.ps-veh .ps-hero{margin-bottom:10px;}" +
		".ps-veh-title{display:flex;align-items:center;gap:8px;font-size:1.05rem;font-weight:600;}" +
		".ps-veh-name{font-size:1.25rem;font-weight:700;}" +
		".ps-veh-title.has-name .ps-veh-model{font-weight:400;opacity:.75;}" +
		".ps-veh-id{font-family:var(--lb-font-mono);font-size:.75rem;font-weight:400;opacity:.7;padding:1px 7px;border:1px solid rgba(255,255,255,.3);border-radius:4px;}" +
		".ps-mode-hint{text-align:center;}.ps-all{margin-top:10px;}" +
		// Settings: vehicle editor
		".ps-vrow{border:1px solid var(--lb-border,#ddd);border-radius:10px;padding:10px 14px;margin:0 0 12px;}" +
		".ps-vrow-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;}" +
		".ps-found{border:1px dashed var(--lb-border,#bbb);border-radius:8px;padding:8px 12px;margin:0 0 12px;font-size:.9rem;}" +
		".ps-found-title{font-weight:700;margin-bottom:4px;}.ps-found-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:3px 0;}";
	var style = document.createElement("style");
	style.textContent = css;
	document.head.appendChild(style);
})();

var brInterval = null;

$(function() {
	if (document.getElementById("br-service")) {
		brServiceRender();
		brServiceStatus();
		brInterval = window.setInterval(brServiceStatus, 5000);
	}

	if (document.getElementById("ps-warning-ack")) { warnInit(); }

	// Vehicle tab: reads the snapshot, so a short interval is cheap.
	if (document.getElementById("ps-vehicles")) {
		vehicleRefresh();
		window.setInterval(vehicleRefresh, 10000);
		// The number of value columns depends on the width.
		var resizeTimer = null;
		$(window).on("resize", function() { window.clearTimeout(resizeTimer); resizeTimer = window.setTimeout(vehicleRefresh, 300); });
	}

	// Settings tab: nothing is loaded before the SecurePIN has been accepted.
	if (document.getElementById("securepin_block")) {
		$("#check_securepin").click(pinCheck);
		// Same session key as the core's own pages: one entry unlocks all.
		$("#securepin").val(sessionStorage.getItem("securePIN") || "");
		if ($("#securepin").val()) { pinCheck(); }
		else { $("#securepin_block").fadeIn(); }
	}

	if (document.getElementById("upg-btn")) {
		upgVersions(false);
	}
});

// ========================================================= SECURITY NOTICE

// The notice on the vehicle tab can be hidden once read. What is stored is a
// fingerprint of its text, so a changed notice shows up again.
var warnKey = "polestarmqtt.warning_read";

function warnHash() {
	var t = $("#ps-warning").text().replace(/\s+/g, " "), h = 5381;
	for (var i = 0; i < t.length; i++) { h = ((h * 33) ^ t.charCodeAt(i)) >>> 0; }
	return String(h);
}

function warnStore(value) {
	try { if (value) { localStorage.setItem(warnKey, value); } else { localStorage.removeItem(warnKey); } } catch (e) { /* private mode */ }
}

function warnInit() {
	var read = null;
	try { read = localStorage.getItem(warnKey); } catch (e) { /* private mode */ }
	if (read && read === warnHash()) { $("#ps-warning").hide(); $("#ps-warning-show").show(); }
	$("#ps-warning-ack").on("click", function() {
		warnStore(warnHash());
		$("#ps-warning").slideUp(150, function() { $("#ps-warning-show").show(); });
		return false;
	});
	$("#ps-warning-show a").on("click", function() {
		warnStore(null);
		$("#ps-warning-show").hide();
		$("#ps-warning").slideDown(150);
		return false;
	});
}

// ================================================================== HELPERS

function gwEsc(value) {
	return $("<div>").text(value == null ? "" : value).html();
}

// Coloured status line under a button: green = ok, red = error, blue = neutral.
function gwStatusLine(sel, text, kind) {
	var color = kind === "ok" ? "#4a9e2f" : (kind === "error" ? "#c0392b" : "#2274c6");
	$(sel).text(text).css({ display: "block", "text-align": "center", "margin-top": "0.5em", color: color });
}

// =========================================================== SERVICE BLOCK

var brSvc = {
	LABEL:   "<TMPL_VAR COMMON.SERVICE_LABEL>",
	START:   "<TMPL_VAR COMMON.SERVICE_START>",
	RESTART: "<TMPL_VAR COMMON.SERVICE_RESTART>",
	STOP:    "<TMPL_VAR COMMON.SERVICE_STOP>",
	STOPPED: "<TMPL_VAR COMMON.SERVICE_STOPPED>",
	UNKNOWN: "<TMPL_VAR COMMON.SERVICE_UNKNOWN>",
	WORKING: "<TMPL_VAR COMMON.SERVICE_WORKING>",
	FAILED:  "<TMPL_VAR COMMON.SERVICE_FAILED>",
	NOTINST: "<TMPL_VAR COMMON.SERVICE_NOTINSTALLED>"
};

function brServiceRender() {
	document.getElementById("br-service").innerHTML =
		'<div class="gwsvc">' +
			'<div class="gwsvc-info">' +
				'<div class="gwsvc-label">' + gwEsc(brSvc.LABEL) + '</div>' +
				'<div id="br-svc-icon"></div>' +
				'<div class="gwsvc-box" id="br-svc-box">' + gwEsc(brSvc.UNKNOWN) + '</div>' +
			'</div>' +
			'<div class="gwsvc-btns">' +
				'<a href="#" class="gwsvc-btn" onclick="brServiceRun(\'br-start\', true); return false;"><span class="gwsvc-ico"><i class="pi pi-play"></i></span>' + gwEsc(brSvc.START) + '</a>' +
				'<a href="#" class="gwsvc-btn" onclick="brServiceRun(\'br-restart\', true); return false;"><span class="gwsvc-ico"><i class="pi pi-refresh"></i></span>' + gwEsc(brSvc.RESTART) + '</a>' +
				'<a href="#" class="gwsvc-btn" onclick="brServiceRun(\'br-stop\', false); return false;"><span class="gwsvc-ico"><i class="pi pi-times"></i></span>' + gwEsc(brSvc.STOP) + '</a>' +
			'</div>' +
		'</div><hr><br>';
	brServiceIcon("unknown");
}

function brServiceIcon(kind) {
	var m = kind === "ok"    ? { i: "pi-check", bg: "#6dac20" }
	      : kind === "error" ? { i: "pi-times", bg: "#d0021b" }
	      : kind === "warn"  ? { i: "pi-exclamation-triangle", bg: "#f5a623" }
	      :                    { i: "pi-question", bg: "#9e9e9e" };
	$("#br-svc-icon").html('<button type="button" tabindex="-1" class="lb-btn lb-btn-icon"' +
		' style="pointer-events:none; display:inline-flex; align-items:center; justify-content:center;' +
		' width:30px; height:30px; padding:0; margin:0; font-size:16px; line-height:1; box-sizing:border-box;' +
		' background:' + m.bg + '; border-color:' + m.bg + '; color:#fff">' +
		'<i class="pi ' + m.i + '"></i></button>');
}

function brServiceBox(style, html) { $("#br-svc-box").attr("style", style).html(html); }

function brServiceFailed() {
	brServiceBox("background:#dfdfdf; color:#f5a623", gwEsc(brSvc.FAILED));
	brServiceIcon("warn");
}

function brServiceShow(data) {
	if (data && data.ok && data.running && data.pid) {
		brServiceBox("background:#6dac20; color:black", '<span class="gwsvc-small">PID: ' + gwEsc(data.pid) + '</span>');
		brServiceIcon("ok");
	} else if (data && data.ok && !data.installed) {
		brServiceBox("background:#dfdfdf; color:#333", gwEsc(brSvc.NOTINST));
		brServiceIcon("warn");
	} else if (data && data.ok) {
		brServiceBox("background:#d0021b; color:white", gwEsc(brSvc.STOPPED));
		brServiceIcon("error");
	} else {
		brServiceFailed();
	}
}

function brServiceStatus() {
	$.ajax({ url: "ajax.cgi", type: "GET", dataType: "json", data: { action: "br-status" } })
		.done(brServiceShow)
		.fail(brServiceFailed);
}

var brBusy = false;

// Start and restart wait a few seconds in the watchdog to see whether the
// bridge stays alive; the badge stays grey meanwhile.
function brServiceRun(action, pollForStart) {
	if (brBusy) { return; }
	brSetBusy(true);
	clearInterval(brInterval);
	brServiceBox("background:#9e9e9e; color:white", gwEsc(brSvc.WORKING));
	brServiceIcon("unknown");
	$.ajax({ url: "ajax.cgi", type: "POST", dataType: "json", data: { action: action } })
		.done(function(data) {
			if (pollForStart && data && data.ok && !data.running) { brPollRunning(0); return; }
			brServiceShow(data);
			brFinishAction();
		})
		.fail(function() { brServiceFailed(); brFinishAction(); });
}

function brPollRunning(attempt) {
	if (attempt > 5) { brServiceStatus(); brFinishAction(); return; }
	window.setTimeout(function() {
		$.ajax({ url: "ajax.cgi", type: "GET", dataType: "json", data: { action: "br-status" } })
			.done(function(data) {
				if (data && data.ok && data.running) { brServiceShow(data); brFinishAction(); }
				else { brPollRunning(attempt + 1); }
			})
			.fail(function() { brPollRunning(attempt + 1); });
	}, 2500);
}

function brFinishAction() {
	brSetBusy(false);
	brInterval = window.setInterval(brServiceStatus, 5000);
	if (document.getElementById("ps-vehicles")) { vehicleRefresh(); }
}

function brSetBusy(on) {
	brBusy = !!on;
	$(".gwsvc-btn").css({ "pointer-events": on ? "none" : "", opacity: on ? "0.5" : "" });
}

// ============================================================ VEHICLE TAB

var vText = {
	NOTHING:   "<TMPL_VAR POLESTAR.VEH_NOTHING>",
	AGE_NOW:   "<TMPL_VAR POLESTAR.VEH_AGE_NOW>",
	AGE:       "<TMPL_VAR POLESTAR.VEH_AGE>",
	ST_ONLINE: "<TMPL_VAR POLESTAR.STATE_ONLINE>",
	ST_CONN:   "<TMPL_VAR POLESTAR.STATE_CONNECTING>",
	ST_AUTH:   "<TMPL_VAR POLESTAR.STATE_AUTH_ERROR>",
	ST_NOVEH:  "<TMPL_VAR POLESTAR.STATE_NO_VEHICLE>",
	ST_ERR:    "<TMPL_VAR POLESTAR.STATE_ERROR>",
	ST_UNCONF: "<TMPL_VAR POLESTAR.STATE_UNCONFIGURED>",
	MODE:      "<TMPL_VAR POLESTAR.MODE_LABEL>",
	MODE_AWAY: "<TMPL_VAR POLESTAR.MODE_AWAY>",
	MODE_HOME: "<TMPL_VAR POLESTAR.MODE_HOME>",
	MODE_CHG:  "<TMPL_VAR POLESTAR.MODE_CHARGING>",
	MODE_SET:  "<TMPL_VAR POLESTAR.MODE_SET_OK>",
	MODE_FAIL: "<TMPL_VAR POLESTAR.MODE_SET_FAILED>",
	PIN_ASK:   "<TMPL_VAR POLESTAR.PIN_ENTER_SHORT>",
	ALL_VALUES:  "<TMPL_VAR POLESTAR.VEH_ALL_VALUES>",
	LIB:         "<TMPL_VAR POLESTAR.VEH_LIB>",
	ST_OFFLINE:  "<TMPL_VAR POLESTAR.STATE_OFFLINE>",
	ST_NOTFOUND: "<TMPL_VAR POLESTAR.STATE_NOT_FOUND>"
};

// Per-vehicle keys that have their own place in the block, not in the cards.
var vSkip = { state: 1, mode: 1, last_poll: 1, last_update: 1, "info/image_url": 1, "info/image_rotate": 1 };

function vHuman(key) {
	return key.replace(/_/g, " ").replace(/\b\w/g, function(c) { return c.toUpperCase(); });
}

// First matching key of the list of patterns, skipping target/limit values.
function vFind(values, patterns) {
	var keys = Object.keys(values);
	for (var p = 0; p < patterns.length; p++) {
		for (var i = 0; i < keys.length; i++) {
			if (patterns[p].test(keys[i]) && !/(target|limit|timer|amp)/i.test(keys[i])) { return keys[i]; }
		}
	}
	return null;
}

function vNum(v) {
	var n = parseFloat(v);
	return isNaN(n) ? null : n;
}

function vSetRing(block, percent) {
	var circ = 326.7;
	var p = Math.max(0, Math.min(100, percent));
	var fg = block.find(".ps-ring-fg")[0];
	fg.style.strokeDashoffset = circ * (1 - p / 100);
	fg.style.stroke = p <= 15 ? "#e0584a" : (p <= 30 ? "#e8a33d" : "#9ad04c");
}

function vChip(el, text, kind) {
	$(el).text(text).removeClass("ok err warn").addClass(kind || "");
}

// Shows the car picture in `box` (an element or selector with an img inside).
// Only touches src when it changed, so the periodic refresh does not reload it.
function vImage(box, image) {
	box = $(box);
	if (!image || !image.url) { box.hide(); return; }
	var img = box.find("img");
	if (img.attr("src") !== image.url) {
		img.off("error").on("error", function() { box.hide(); });
		img.attr("src", image.url);
	}
	box.toggleClass("rot", image.rotate === 90).css("display", "flex");
}

// [text, chip class, online?] for the account state.
function vAccountState(s) {
	var m = { online: [vText.ST_ONLINE, "ok", true], connecting: [vText.ST_CONN, "warn"],
		auth_error: [vText.ST_AUTH, "err"], no_vehicle: [vText.ST_NOVEH, "warn"],
		error: [vText.ST_ERR, "err"], unconfigured: [vText.ST_UNCONF, "warn"] };
	return m[s] || [s || vText.ST_UNCONF, "warn"];
}

// Vehicle ids in a stable order: configured ones first (settings order), then
// what the bridge found or still knows from this run.
function vIds(data, v) {
	var ids = (data.configured || []).slice();
	var add = function(id) { if (id && ids.indexOf(id) < 0) { ids.push(id); } };
	try { JSON.parse(v.vehicles || "[]").forEach(function(x) { add(x && x.id); }); } catch (e) { /* not yet */ }
	Object.keys(v).sort().forEach(function(k) {
		var m = /^([a-z0-9][a-z0-9_-]*)\/state$/.exec(k);
		if (m) { add(m[1]); }
	});
	return ids;
}

function vBlockHtml(id) {
	var btn = function(mode, label) {
		return '<button type="button" class="lb-btn" data-mode="' + mode + '">' + gwEsc(label) + '</button>';
	};
	return '<div class="ps-veh" data-vid="' + gwEsc(id) + '">' +
		'<div class="ps-hero">' +
			// Polestar's render of the car, loaded by the browser straight from
			// car-images.polestar.com; set per vehicle on the Settings tab.
			'<div class="ps-car" style="display:none"><img alt="" referrerpolicy="no-referrer"></div>' +
			'<div class="ps-ring"><svg viewBox="0 0 120 120" aria-hidden="true">' +
				'<circle class="ps-ring-bg" cx="60" cy="60" r="52"></circle><circle class="ps-ring-fg" cx="60" cy="60" r="52"></circle></svg>' +
				'<div class="ps-ring-text"><span class="ps-soc">–</span><small>%</small></div></div>' +
			'<div class="ps-hero-info">' +
				'<div class="ps-veh-title"><span class="ps-veh-name"></span><span class="ps-veh-model"></span><span class="ps-veh-id"></span></div>' +
				'<div class="ps-chip-row"><span class="ps-chip ps-chip-state">…</span><span class="ps-chip ps-chip-mode">…</span>' +
					'<span class="ps-chip ps-chip-charge" style="display:none"></span></div>' +
				'<div class="ps-range"><span class="ps-range-v">–</span> <small class="ps-range-unit"></small></div>' +
				'<div class="ps-age"></div>' +
			'</div>' +
		'</div>' +
		'<div class="ps-modes">' + btn("away", vText.MODE_AWAY) + btn("home", vText.MODE_HOME) + btn("charging", vText.MODE_CHG) + '</div>' +
		'<div class="ps-mode-hint" style="display:none"></div>' +
		'<details class="lb-collapsible ps-all"><summary>' + gwEsc(vText.ALL_VALUES) + '</summary>' +
			'<div class="lb-collapsible-content"><div class="ps-cards"></div></div></details>' +
	'</div>';
}

function vehicleRefresh() {
	$.ajax({ url: "ajax.cgi", type: "GET", dataType: "json", data: { action: "vehicle" } })
		.done(vRender)
		.fail(function() { vChip("#ps-chip-account", vText.ST_ERR, "err"); });
}

function vRender(data) {
	data = data || {};
	var v = (data.available && data.values) || {};
	var acc = vAccountState(data.available ? v.state : "unconfigured");
	vChip("#ps-chip-account", acc[0], acc[1]);
	$("#ps-account-err").text(v.error || "");
	$("#ps-account-lib").text(v["info/lib_version"] ? vText.LIB + " " + v["info/lib_version"] : "");

	var ids = vIds(data, v);
	var box = $("#ps-vehicles");
	box.children(".ps-veh").each(function() {
		if (ids.indexOf($(this).attr("data-vid")) < 0) { $(this).remove(); }
	});
	if (!ids.length) {
		if (!box.children(".ps-empty").length) { box.html('<div class="ps-empty">' + gwEsc(vText.NOTHING) + '</div>'); }
		return;
	}
	box.children(".ps-empty").remove();
	ids.forEach(function(id) {
		var block = box.children('.ps-veh[data-vid="' + id + '"]');
		if (!block.length) {
			block = $(vBlockHtml(id));
			block.find(".ps-modes .lb-btn").on("click", function() { modeSet($(this).attr("data-mode"), id, block); });
			box.append(block);
		}
		vVehicle(block, id, v, data, acc);
	});
}

function vVehicle(block, id, v, data, acc) {
	// This vehicle's values, keys without the "<id>/" level.
	var mine = {};
	var pre = id + "/";
	Object.keys(v).forEach(function(k) { if (k.indexOf(pre) === 0) { mine[k.substr(pre.length)] = v[k]; } });

	vImage(block.find(".ps-car"), (data.images || {})[id]);
	// Display name from the settings (free text); the id badge only when it says more.
	var name = (data.names || {})[id] || "";
	block.find(".ps-veh-name").text(name).toggle(!!name);
	block.find(".ps-veh-title").toggleClass("has-name", !!name);
	block.find(".ps-veh-model").text(mine["info/model"] || "");
	block.find(".ps-veh-id").text(id).toggle(name.toLowerCase() !== id);

	// The vehicle's own state; without a session the account state says why.
	var st = mine.state === "online" ? [vText.ST_ONLINE, "ok"]
	       : mine.state === "not_found" ? [vText.ST_NOTFOUND, "warn"]
	       : acc[2] ? [vText.ST_OFFLINE, "warn"] : acc;
	vChip(block.find(".ps-chip-state"), st[0], st[1]);

	var modeNames = { away: vText.MODE_AWAY, home: vText.MODE_HOME, charging: vText.MODE_CHG };
	vChip(block.find(".ps-chip-mode"), vText.MODE + ": " + (modeNames[mine.mode] || mine.mode || "?"));
	block.find(".ps-modes .lb-btn").removeClass("active").filter('[data-mode="' + mine.mode + '"]').addClass("active");

	// Hero: state of charge, range, charging state. The library's field names
	// are matched loosely; the cards below always show everything.
	var socKey = vFind(mine, [/charge_level$/i, /(^|\/)soc$/i, /state_of_charge/i, /battery.*(percent|level)/i]);
	var soc = socKey ? vNum(mine[socKey]) : null;
	block.find(".ps-soc").text(soc !== null ? Math.round(soc) : "–");
	vSetRing(block, soc !== null ? soc : 0);

	var rngKey = vFind(mine, [/range.*km/i, /distance_to_empty/i, /(^|\/)range/i, /range/i]);
	var rng = rngKey ? vNum(mine[rngKey]) : null;
	block.find(".ps-range-v").text(rng !== null ? Math.round(rng) : "–");
	block.find(".ps-range-unit").text(rng !== null ? "km" : "");

	var chKey = vFind(mine, [/charging_status_name$/i, /charging_state_name$/i, /charging_status$/i, /charging_state$/i]);
	var chip = block.find(".ps-chip-charge");
	if (chKey && mine[chKey] !== "" && mine[chKey] !== "0") { chip.text(String(mine[chKey]).replace(/_/g, " ")).show(); }
	else { chip.hide(); }

	// Age of the newest data of this vehicle (server clock on both sides).
	var last = Math.max(vNum(mine.last_poll) || 0, vNum(mine.last_update) || 0);
	var age = last && data.now ? data.now - last : null;
	block.find(".ps-age").text(age === null ? "" : (age < 15 ? vText.AGE_NOW : vText.AGE.replace("%s", vAge(age))));

	vCards(block.find(".ps-cards"), mine);
}

function vAge(s) {
	if (s < 90) { return Math.round(s) + " s"; }
	if (s < 5400) { return Math.round(s / 60) + " min"; }
	return Math.round(s / 3600) + " h";
}

// One card per first path segment; all values, nothing hidden.
function vCards(target, v) {
	var groups = {};
	Object.keys(v).sort().forEach(function(k) {
		if (vSkip[k]) { return; }
		var parts = k.split("/");
		var g = parts.length > 1 ? parts[0] : "misc";
		var name = parts.length > 1 ? parts.slice(1).join(" / ") : k;
		(groups[g] = groups[g] || []).push([name, v[k]]);
	});
	var names = Object.keys(groups);
	if (!names.length) {
		target.html('<div class="ps-empty" style="flex:1">' + gwEsc(vText.NOTHING) + '</div>');
		return;
	}
	// Column count from the vehicle block's width (the cards' own box has no
	// width while "All values" is closed); then each card, in alphabetical
	// order, goes into the column that is shortest so far. Heights are
	// estimated from the rows (long labels wrap), so it works while hidden.
	var width = target.closest(".ps-veh").width() || target.width() || 1100;
	var n = Math.max(1, Math.floor((width + 14) / 274));   // also with few cards: they keep their width
	var cols = [], height = [];
	for (var i = 0; i < n; i++) { cols.push(""); height.push(0); }
	names.forEach(function(g) {
		var html = '<div class="ps-card"><h3>' + gwEsc(vHuman(g)) + '</h3>', h = 2.5;
		groups[g].forEach(function(r) {
			var label = vHuman(r[0]);
			h += label.length > 26 ? 1.7 : 1;
			html += '<div class="ps-row"><span class="ps-k">' + gwEsc(label) + '</span><span class="ps-v">' + gwEsc(r[1]) + '</span></div>';
		});
		var c = height.indexOf(Math.min.apply(null, height));
		cols[c] += html + '</div>';
		height[c] += h + 1;
	});
	target.html(cols.map(function(c) { return '<div class="ps-col">' + c + '</div>'; }).join(""));
}

// Manual mode switch for one vehicle (for testing without Loxone); needs the
// SecurePIN. Published like Loxone would, on <prefix><id>/set/mode.
function modeSet(mode, id, block) {
	var pin = sessionStorage.getItem("securePIN") || window.prompt(vText.PIN_ASK) || "";
	if (!pin) { return; }
	var hint = block.find(".ps-mode-hint");
	$.ajax({ url: "ajax.cgi", type: "POST", dataType: "json", data: { action: "set-mode", mode: mode, vehicle: id, secpin: pin } })
		.done(function(data) {
			if (data && data.ok) {
				gwStatusLine(hint, vText.MODE_SET, "ok");
				window.setTimeout(vehicleRefresh, 1500);
			} else { gwStatusLine(hint, vText.MODE_FAIL, "error"); }
		})
		.fail(function() { gwStatusLine(hint, vText.MODE_FAIL, "error"); });
}

// ================================================================ SECUREPIN

var pinMsg = {
	WAIT:   "<TMPL_VAR POLESTAR.PIN_CHECKING>",
	WRONG:  "<TMPL_VAR POLESTAR.PIN_WRONG>",
	LOCKED: "<TMPL_VAR POLESTAR.PIN_LOCKED>",
	FAILED: "<TMPL_VAR POLESTAR.PIN_FAILED>"
};

// The accepted PIN for this page; every request that touches the configuration
// carries it, because ajax.cgi verifies it again server-side.
var accPin = null;

function pinKeyPress(event) {
	event = event || window.event;
	if (event.keyCode === 13) { $("#check_securepin").click(); return false; }
	return true;
}

function pinCheck() {
	var pin = $("#securepin").val();
	if (!pin) { return; }
	$("#check_securepin").prop("disabled", true);
	$("#check_hint").css("color", "#2274c6").text(pinMsg.WAIT);

	$.ajax({ url: "ajax.cgi", type: "POST", dataType: "json", data: { action: "checksecpin", secpin: pin } })
		.done(function(data) {
			if (!data || data.error) {
				var msg = (data && data.error === 3) ? pinMsg.LOCKED : pinMsg.WRONG;
				$("#check_hint").css("color", "#c0392b").text(msg);
				sessionStorage.removeItem("securePIN");
				$("#securepin_block").fadeIn();
				return;
			}
			accPin = pin;
			sessionStorage.setItem("securePIN", pin);
			$("#check_hint").html("&nbsp;");
			$("#securepin_block").fadeOut(function() { $("#main_content").fadeIn(); });
			setLoad();
		})
		.fail(function() {
			$("#check_hint").css("color", "#c0392b").text(pinMsg.FAILED);
			$("#securepin_block").fadeIn();
		})
		.always(function() { $("#check_securepin").prop("disabled", false); });
}

// ============================================================= SETTINGS TAB

var setMsg = {
	SAVING:        "<TMPL_VAR COMMON.HINT_SAVING>",
	SAVING_FAILED: "<TMPL_VAR COMMON.HINT_SAVING_FAILED>",
	SAVED_RESTART: "<TMPL_VAR COMMON.HINT_SAVED_RESTART>",
	SHOW:          "<TMPL_VAR POLESTAR.SET_PASSWORD_SHOW>",
	HIDE:          "<TMPL_VAR POLESTAR.SET_PASSWORD_HIDE>",
	PW_STORED:     "<TMPL_VAR POLESTAR.SET_PASSWORD_STORED>",
	PW_HELP:       "<TMPL_VAR POLESTAR.SET_PASSWORD_HELP>",
	V_TITLE:       "<TMPL_VAR POLESTAR.SET_VEHICLE>",
	V_ID:          "<TMPL_VAR POLESTAR.SET_VEHICLE_ID>",
	V_ID_HELP:     "<TMPL_VAR POLESTAR.SET_VEHICLE_ID_HELP>",
	V_NAME:        "<TMPL_VAR POLESTAR.SET_VEHICLE_NAME>",
	V_NAME_HELP:   "<TMPL_VAR POLESTAR.SET_VEHICLE_NAME_HELP>",
	V_VIN:         "<TMPL_VAR POLESTAR.SET_VIN>",
	V_VIN_HELP:    "<TMPL_VAR POLESTAR.SET_VIN_HELP>",
	V_IMG:         "<TMPL_VAR POLESTAR.SET_IMAGE_URL>",
	V_IMG_HELP:    "<TMPL_VAR POLESTAR.SET_IMAGE_URL_HELP>",
	V_ANGLE:       "<TMPL_VAR POLESTAR.SET_IMAGE_ANGLE>",
	V_REMOVE:      "<TMPL_VAR POLESTAR.SET_VEHICLE_REMOVE>",
	V_FOUND:       "<TMPL_VAR POLESTAR.SET_VEHICLES_FOUND>",
	V_TAKE:        "<TMPL_VAR POLESTAR.SET_VEHICLE_TAKE>",
	SET_IMAGE_ANGLE_0:  "<TMPL_VAR POLESTAR.SET_IMAGE_ANGLE_0>",
	SET_IMAGE_ANGLE_1:  "<TMPL_VAR POLESTAR.SET_IMAGE_ANGLE_1>",
	SET_IMAGE_ANGLE_2:  "<TMPL_VAR POLESTAR.SET_IMAGE_ANGLE_2>",
	SET_IMAGE_ANGLE_3:  "<TMPL_VAR POLESTAR.SET_IMAGE_ANGLE_3>",
	SET_IMAGE_ANGLE_4:  "<TMPL_VAR POLESTAR.SET_IMAGE_ANGLE_4>",
	SET_IMAGE_ANGLE_5:  "<TMPL_VAR POLESTAR.SET_IMAGE_ANGLE_5>",
	SET_IMAGE_ANGLE_5R: "<TMPL_VAR POLESTAR.SET_IMAGE_ANGLE_5R>",
	CA_NONE:       "<TMPL_VAR POLESTAR.SET_TLS_CA_NONE>",
	CA_VALID:      "<TMPL_VAR POLESTAR.SET_TLS_CA_VALID>",
	CA_FOR:        "<TMPL_VAR POLESTAR.SET_TLS_CA_FOR>",
	CA_PICK:       "<TMPL_VAR POLESTAR.SET_TLS_CA_PICK>",
	CA_STORED:     "<TMPL_VAR POLESTAR.SET_TLS_CA_STORED>",
	CA_HOST_SET:   "<TMPL_VAR POLESTAR.SET_TLS_CA_HOST_SET>",
	TESTING:       "<TMPL_VAR POLESTAR.SET_TLS_TESTING>",
	TEST_OK:       "<TMPL_VAR POLESTAR.SET_TLS_TEST_OK>",
	TEST_PLAIN:    "<TMPL_VAR POLESTAR.SET_TLS_TEST_PLAIN>"
};

// Connection test outcome (bin/mqtttls.py classify / mqtt_test).
var setTestKind = {
	cert_name:    "<TMPL_VAR POLESTAR.TLS_ERR_CERT_NAME>",
	cert_unknown: "<TMPL_VAR POLESTAR.TLS_ERR_CERT_UNKNOWN>",
	cert_expired: "<TMPL_VAR POLESTAR.TLS_ERR_CERT_EXPIRED>",
	tls:          "<TMPL_VAR POLESTAR.TLS_ERR_TLS>",
	refused:      "<TMPL_VAR POLESTAR.TLS_ERR_REFUSED>",
	timeout:      "<TMPL_VAR POLESTAR.TLS_ERR_TIMEOUT>",
	dns:          "<TMPL_VAR POLESTAR.TLS_ERR_DNS>",
	network:      "<TMPL_VAR POLESTAR.TLS_ERR_NETWORK>",
	auth:         "<TMPL_VAR POLESTAR.TLS_ERR_AUTH>",
	other:        "<TMPL_VAR POLESTAR.TLS_ERR_OTHER>"
};

var setErr = {
	UI_POLL_INVALID:    "<TMPL_VAR POLESTAR.UI_POLL_INVALID>",
	UI_MODE_INVALID:    "<TMPL_VAR POLESTAR.UI_MODE_INVALID>",
	UI_PREFIX_INVALID:  "<TMPL_VAR POLESTAR.UI_PREFIX_INVALID>",
	UI_IMAGE_INVALID:   "<TMPL_VAR POLESTAR.UI_IMAGE_INVALID>",
	UI_VEHICLE_ID_INVALID: "<TMPL_VAR POLESTAR.UI_VEHICLE_ID_INVALID>",
	UI_VEHICLE_ID_DUP:  "<TMPL_VAR POLESTAR.UI_VEHICLE_ID_DUP>",
	UI_VIN_INVALID:     "<TMPL_VAR POLESTAR.UI_VIN_INVALID>",
	UI_VIN_DUP:         "<TMPL_VAR POLESTAR.UI_VIN_DUP>",
	UI_VEHICLES_MAX:    "<TMPL_VAR POLESTAR.UI_VEHICLES_MAX>",
	UI_ENCRYPT_FAILED:  "<TMPL_VAR POLESTAR.UI_ENCRYPT_FAILED>",
	UI_SAVE_FAILED:     "<TMPL_VAR POLESTAR.UI_SAVE_FAILED>",
	UI_TLS_PORT_INVALID: "<TMPL_VAR POLESTAR.UI_TLS_PORT_INVALID>",
	UI_TLS_HOST_INVALID: "<TMPL_VAR POLESTAR.UI_TLS_HOST_INVALID>",
	UI_CA_INVALID:      "<TMPL_VAR POLESTAR.UI_CA_INVALID>",
	UI_LIB_MISSING:     "<TMPL_VAR POLESTAR.UI_LIB_MISSING>",
	UI_PIN_REQUIRED:    "<TMPL_VAR POLESTAR.UI_PIN_REQUIRED>",
	UI_POST_REQUIRED:   "<TMPL_VAR POLESTAR.UI_POST_REQUIRED>",
	UI_UNKNOWN_ACTION:  "<TMPL_VAR POLESTAR.UI_UNKNOWN_ACTION>",
	UI_AJAX_FAILED:     "<TMPL_VAR POLESTAR.UI_AJAX_FAILED>"
};

function setTogglePassword() {
	var field = document.getElementById("set-password");
	var icon  = $("#set-password-toggle i");
	if (field.type === "password") {
		field.type = "text";
		icon.removeClass("pi-eye").addClass("pi-eye-slash");
		$("#set-password-toggle").attr("title", setMsg.HIDE);
	} else {
		field.type = "password";
		icon.removeClass("pi-eye-slash").addClass("pi-eye");
		$("#set-password-toggle").attr("title", setMsg.SHOW);
	}
}

// Unlocking and charge now/stop only make sense with commands enabled.
function setCmdChanged() {
	var on = $("#set-allowcommands").prop("checked");
	$("#set-allowunlock, #set-allowcharge").prop("disabled", !on);
	if (!on) { $("#set-allowunlock, #set-allowcharge").prop("checked", false); }
}

function setLoad() {
	$.ajax({ url: "ajax.cgi", type: "POST", dataType: "json", data: { action: "config-get", secpin: accPin } })
		.done(function(data) {
			if (!data || !data.ok || !data.config) { return; }
			var c = data.config;
			$("#set-email").val(c.email || "");
			// The stored password is never sent to the browser.
			$("#set-password").val("").attr("placeholder", c.password_set ? setMsg.PW_STORED : "");
			$("#set-defaultmode").val(c.default_mode || "away");
			$("#set-away").val(c.away_s);
			$("#set-home").val(c.home_s);
			$("#set-charging").val(c.charging_s);
			$("#set-full").val(c.full_refresh_s);
			$("#set-allowcommands").prop("checked", !!c.allow_commands);
			$("#set-allowunlock").prop("checked", !!c.allow_unlock);
			$("#set-allowcharge").prop("checked", !!c.allow_charge);
			setCmdChanged();
			$("#set-prefix").val(c.topic_prefix || "polestar/");
			$("#set-tls").prop("checked", !!c.mqtt_tls);
			$("#set-tls-port").val(c.mqtt_tls_port || 8883);
			$("#set-tls-host").val(c.mqtt_tls_host || "");
			setTlsVisibility();
			setCaInfo();
			$("#set-loglevel").text(data.log_level || "");

			$("#set-vehicles").empty();
			(c.vehicles || []).forEach(function(e) { $("#set-vehicles").append(setVehicleRow(e)); });
			if (!(c.vehicles || []).length) { setVehicleAdd(); }
			setFound(data.found || []);
		});
}

// ------------------------------------------------------------ vehicle rows --

var setAngles = [["3", "SET_IMAGE_ANGLE_3"], ["1", "SET_IMAGE_ANGLE_1"], ["0", "SET_IMAGE_ANGLE_0"],
	["2", "SET_IMAGE_ANGLE_2"], ["4", "SET_IMAGE_ANGLE_4"], ["5", "SET_IMAGE_ANGLE_5"], ["5r", "SET_IMAGE_ANGLE_5R"]];

function setVehicleRow(e) {
	e = e || {};
	var opts = setAngles.map(function(a) { return '<option value="' + a[0] + '">' + gwEsc(setMsg[a[1]]) + '</option>'; }).join("");
	var field = function(label, inner, help) {
		return '<div class="lb-form-row"><label class="lb-form-label">' + gwEsc(label) + '</label>' +
			'<div class="lb-form-field">' + inner + '</div>' + (help ? '<div class="lb-form-help">' + gwEsc(help) + '</div>' : '') + '</div>';
	};
	var row = $('<div class="ps-vrow">' +
		'<div class="ps-vrow-head"><strong class="ps-vrow-title"></strong>' +
			'<button type="button" class="lb-btn lb-btn-icon ps-vrow-del" title="' + gwEsc(setMsg.V_REMOVE) + '"><i class="pi pi-trash"></i></button></div>' +
		field(setMsg.V_ID, '<input class="lb-input ps-v-id" type="text" maxlength="24" autocomplete="off" placeholder="p4">', setMsg.V_ID_HELP) +
		field(setMsg.V_NAME, '<input class="lb-input ps-v-name" type="text" maxlength="32" autocomplete="off" placeholder="Sascha">', setMsg.V_NAME_HELP) +
		field(setMsg.V_VIN, '<input class="lb-input ps-v-vin" type="text" maxlength="17" autocomplete="off">', setMsg.V_VIN_HELP) +
		field(setMsg.V_IMG, '<input class="lb-input ps-v-img" type="text" autocomplete="off" placeholder="https://car-images.polestar.com/…/default.png">', setMsg.V_IMG_HELP) +
		field(setMsg.V_ANGLE, '<select class="lb-input ps-v-angle">' + opts + '</select>', "") +
		'<div class="ps-car-preview" style="display:none"><div class="ps-car"><img alt="" referrerpolicy="no-referrer"></div></div>' +
	'</div>');
	row.find(".ps-v-id").val(e.id || "");
	row.find(".ps-v-name").val(e.name || "");
	row.find(".ps-v-vin").val(e.vin || "");
	row.find(".ps-v-img").val(e.image_url || "");
	row.find(".ps-v-angle").val(e.image_angle == 5 && e.image_rotate == 90 ? "5r" : String(e.image_angle == null ? 3 : e.image_angle));
	row.find(".ps-v-id, .ps-v-name").on("input", setVehicleTitles);
	row.find(".ps-v-img").on("input", function() { setImagePreview(row); });
	row.find(".ps-v-angle").on("change", function() { setImagePreview(row); });
	row.find(".ps-vrow-del").on("click", function() { row.remove(); setVehicleTitles(); });
	window.setTimeout(function() { setImagePreview(row); setVehicleTitles(); }, 0);
	return row;
}

function setVehicleAdd(e) {
	if ($("#set-vehicles .ps-vrow").length >= 5) { return null; }
	var row = setVehicleRow(e);
	$("#set-vehicles").append(row);
	return row;
}

function setVehicleTitles() {
	$("#set-vehicles .ps-vrow").each(function(i) {
		var label = $.trim($(this).find(".ps-v-name").val() || "") || $.trim($(this).find(".ps-v-id").val() || "");
		$(this).find(".ps-vrow-title").text(setMsg.V_TITLE + " " + (i + 1) + (label ? " · " + label : ""));
	});
}

// Same rule as on the server: only car-images.polestar.com PNGs; the query
// string of a pasted address is dropped and rebuilt with the chosen angle.
function setImageBase(row) {
	var url = $.trim(row.find(".ps-v-img").val() || "").split("?")[0];
	return /^https:\/\/car-images\.polestar\.com\/[A-Za-z0-9\/_.\-]+\.png$/.test(url) ? url : "";
}

function setImagePreview(row) {
	var base = setImageBase(row);
	var sel = row.find(".ps-v-angle").val() || "3";
	var box = row.find(".ps-car-preview");
	if (!base) { box.hide(); return; }
	box.css("display", "flex");
	vImage(row.find(".ps-car"), { url: base + "?angle=" + (sel === "5r" ? 5 : parseInt(sel, 10)) + "&w=960",
		rotate: sel === "5r" ? 90 : 0 });
}

// Vehicles the bridge found in the account, each with a button that puts its
// VIN into a row: the row of the same id, else the first row without a VIN,
// else a new row.
function setFound(found) {
	var box = $("#set-found");
	if (!found.length) { box.hide(); return; }
	var html = '<div class="ps-found-title">' + gwEsc(setMsg.V_FOUND) + '</div>';
	found.forEach(function(f, i) {
		html += '<div class="ps-found-row"><span class="ps-mono">' + gwEsc(f.id) + '</span> ' +
			gwEsc([f.model, f.model_year].filter(Boolean).join(" ")) + ' <span class="ps-mono">' + gwEsc(f.vin) + '</span> ' +
			'<a href="#" class="lb-btn lb-btn-small" data-i="' + i + '">' + gwEsc(setMsg.V_TAKE) + '</a></div>';
	});
	box.html(html).show();
	box.find("a[data-i]").on("click", function() {
		var f = found[parseInt($(this).attr("data-i"), 10)];
		var rows = $("#set-vehicles .ps-vrow");
		if (rows.filter(function() { return $.trim($(this).find(".ps-v-vin").val()).toUpperCase() === f.vin; }).length) { return false; }
		var row = rows.filter(function() { return $.trim($(this).find(".ps-v-id").val()) === f.id; }).first();
		if (!row.length) { row = rows.filter(function() { return !$.trim($(this).find(".ps-v-vin").val()); }).first(); }
		if (!row.length) { row = setVehicleAdd(); }
		if (!row) { return false; }
		if (!$.trim(row.find(".ps-v-id").val())) { row.find(".ps-v-id").val(f.id); }
		row.find(".ps-v-vin").val(f.vin);
		setVehicleTitles();
		return false;
	});
}

function setSave() {
	var vehicles = [];
	$("#set-vehicles .ps-vrow").each(function() {
		var row = $(this);
		var sel = row.find(".ps-v-angle").val() || "3";
		vehicles.push({
			id:           $.trim(row.find(".ps-v-id").val() || ""),
			name:         $.trim(row.find(".ps-v-name").val() || ""),
			vin:          $.trim(row.find(".ps-v-vin").val() || ""),
			image_url:    $.trim(row.find(".ps-v-img").val() || ""),
			image_angle:  sel === "5r" ? "5" : sel,
			image_rotate: sel === "5r" ? "90" : "0"
		});
	});
	var payload = {
		email:          $("#set-email").val(),
		password:       $("#set-password").val(),
		default_mode:   $("#set-defaultmode").val(),
		away_s:         $("#set-away").val(),
		home_s:         $("#set-home").val(),
		charging_s:     $("#set-charging").val(),
		full_refresh_s: $("#set-full").val(),
		allow_commands: $("#set-allowcommands").prop("checked"),
		allow_unlock:   $("#set-allowunlock").prop("checked"),
		allow_charge:   $("#set-allowcharge").prop("checked"),
		topic_prefix:   $("#set-prefix").val(),
		mqtt_tls:       $("#set-tls").prop("checked"),
		mqtt_tls_port:  $("#set-tls-port").val(),
		mqtt_tls_host:  $.trim($("#set-tls-host").val() || ""),
		vehicles:       vehicles
	};

	gwStatusLine("#set-savinghint", setMsg.SAVING, "info");
	$.ajax({
		url: "ajax.cgi", type: "POST", dataType: "json",
		data: { action: "config-set", config: JSON.stringify(payload), secpin: accPin }
	})
		.done(function(data) {
			if (data && data.ok) {
				gwStatusLine("#set-savinghint", setMsg.SAVED_RESTART, "ok");
				$("#set-password").val("");
				setLoad();
				return;
			}
			var message = (data && data.error_key && setErr[data.error_key]) || setMsg.SAVING_FAILED;
			if (data && data.detail) { message += " (" + data.detail + ")"; }
			gwStatusLine("#set-savinghint", message, "error");
		})
		.fail(function() { gwStatusLine("#set-savinghint", setMsg.SAVING_FAILED, "error"); });
}

// ------------------------------------------------------------ MQTT / TLS --

function setTlsVisibility() {
	$("#set-tls-block").toggle($("#set-tls").prop("checked"));
}

function setErrText(data) {
	return (data && data.error_key && setErr[data.error_key]) || setErr.UI_AJAX_FAILED;
}

function setCaRender(data) {
	var box = $("#set-ca-info");
	if (!data || !data.ok) { box.text(setErrText(data)); return; }
	if (!data.present) { box.text(setMsg.CA_NONE); $("#set-ca-remove").hide(); return; }
	$("#set-ca-remove").show();
	if (data.error || !(data.certs || []).length) { box.text(setErr.UI_CA_INVALID); return; }
	box.html((data.certs || []).map(function(c) {
		var line = gwEsc(c.subject) + " - " + setMsg.CA_VALID + " " + gwEsc(c.not_after);
		if ((c.names || []).length) { line += " - " + setMsg.CA_FOR + " " + gwEsc(c.names.join(", ")); }
		return line;
	}).join("<br>"));
}

function setCaInfo() {
	$.ajax({ url: "ajax.cgi", type: "POST", dataType: "json", data: { action: "mqtt-ca-info", secpin: accPin } })
		.done(setCaRender)
		.fail(function() { setCaRender(null); });
}

function setCaUpload() {
	var file = $("#set-ca-file")[0].files[0];
	if (!file) { gwStatusLine("#set-mqtt-test", setMsg.CA_PICK, "error"); return; }
	var form = new FormData();
	form.append("action", "mqtt-ca-upload");
	form.append("secpin", accPin);
	form.append("mqtt_tls_host", $.trim($("#set-tls-host").val() || ""));
	form.append("cafile", file);
	$.ajax({ url: "ajax.cgi", type: "POST", dataType: "json", data: form, processData: false, contentType: false })
		.done(function(data) {
			if (!data || !data.ok) { gwStatusLine("#set-mqtt-test", setErrText(data), "error"); return; }
			$("#set-ca-file").val("");
			var text = setMsg.CA_STORED;
			if (data.suggested_host && !$.trim($("#set-tls-host").val() || "")) {
				$("#set-tls-host").val(data.suggested_host);
				text += " " + setMsg.CA_HOST_SET + " " + data.suggested_host;
			}
			gwStatusLine("#set-mqtt-test", text, "ok");
			setCaRender($.extend({ present: true }, data));
		})
		.fail(function() { gwStatusLine("#set-mqtt-test", setErr.UI_AJAX_FAILED, "error"); });
}

function setCaRemove() {
	$.ajax({ url: "ajax.cgi", type: "POST", dataType: "json", data: { action: "mqtt-ca-remove", secpin: accPin } })
		.always(setCaInfo);
}

function setMqttTest() {
	gwStatusLine("#set-mqtt-test", setMsg.TESTING, "info");
	$.ajax({
		url: "ajax.cgi", type: "POST", dataType: "json", timeout: 30000,
		data: {
			action: "mqtt-test", secpin: accPin,
			mqtt_tls: $("#set-tls").prop("checked") ? "1" : "0",
			mqtt_tls_port: $("#set-tls-port").val(),
			mqtt_tls_host: $.trim($("#set-tls-host").val() || "")
		}
	})
		.done(function(data) {
			if (data && data.ok) {
				var where = (data.host || "") + ":" + (data.port || "");
				gwStatusLine("#set-mqtt-test", (data.tls ? setMsg.TEST_OK : setMsg.TEST_PLAIN) + " (" + where + ")", data.tls ? "ok" : "info");
				return;
			}
			var text = (data && data.kind && setTestKind[data.kind]) || setErrText(data);
			if (data && data.host) { text += " (" + data.host + ":" + data.port + ")"; }
			if (data && data.detail) { text += " - " + data.detail; }
			gwStatusLine("#set-mqtt-test", text, "error");
		})
		.fail(function() { gwStatusLine("#set-mqtt-test", setErr.UI_AJAX_FAILED, "error"); });
}

// =============================================================== UPDATE TAB

var upgText = {
	NOVERSION: "<TMPL_VAR POLESTAR.UPG_MSG_NOVERSION>",
	AVAILABLE: "<TMPL_VAR POLESTAR.UPG_HINT_AVAILABLE>",
	UPTODATE:  "<TMPL_VAR POLESTAR.UPG_HINT_UPTODATE>",
	NOVERHINT: "<TMPL_VAR POLESTAR.UPG_HINT_NOVERSION>",
	NOTINST:   "<TMPL_VAR POLESTAR.UPG_HINT_NOTINSTALLED>",
	CHECKING:  "<TMPL_VAR POLESTAR.UPG_HINT_CHECKING>",
	UPGRADING: "<TMPL_VAR POLESTAR.UPG_HINT_UPGRADING>",
	OK:        "<TMPL_VAR POLESTAR.UPG_HINT_OK>",
	ERROR:     "<TMPL_VAR POLESTAR.UPG_HINT_ERROR>",
	INSTALL:   "<TMPL_VAR POLESTAR.UPG_BUTTON_INSTALL>",
	UPDATE:    "<TMPL_VAR POLESTAR.UPG_BUTTON>"
};

// "force" bypasses the cached PyPI answer (the "check now" button); the load on
// tab open uses the cache.
function upgVersions(force) {
	$("#upg-current, #upg-available").text("…");
	if (force) { gwStatusLine("#upg-version-hint", upgText.CHECKING, "info"); }
	$("#upg-check-btn").prop("disabled", true);

	$.ajax({
		url: "ajax.cgi", type: force ? "POST" : "GET", dataType: "json",
		data: { action: force ? "version-refresh" : "version-info" }
	})
		.done(function(data) {
			$("#upg-check-btn").prop("disabled", false);
			if (!data || !data.ok) { gwStatusLine("#upg-version-hint", upgText.NOVERHINT, "error"); return; }

			$("#upg-current").text(data.current || upgText.NOVERSION);
			$("#upg-available").text(data.available || upgText.NOVERSION);
			$("#upg-channel").val(data.channel || "release");
			$("#upg-btn").text(data.installed ? upgText.UPDATE : upgText.INSTALL);

			if (data.update_available) {
				$("#upg-btn").prop("disabled", false);
				gwStatusLine("#upg-version-hint", data.installed ? upgText.AVAILABLE : upgText.NOTINST, "info");
			} else {
				$("#upg-btn").prop("disabled", true);
				var known = data.current && data.available;
				gwStatusLine("#upg-version-hint", known ? upgText.UPTODATE : upgText.NOVERHINT, known ? "ok" : "error");
			}
		})
		.fail(function() {
			$("#upg-check-btn").prop("disabled", false);
			gwStatusLine("#upg-version-hint", upgText.NOVERHINT, "error");
		});
}

function upgChannelChange() {
	$.ajax({ url: "ajax.cgi", type: "POST", dataType: "json",
		data: { action: "set-channel", channel: $("#upg-channel").val() } })
		.always(function() { upgVersions(true); });
}

// pip takes minutes on a Raspberry Pi: the server detaches the run and this
// polls for the outcome. The bridge is restarted by the update itself.
function upgradeLib() {
	if ($("#upg-btn").prop("disabled")) { return; }
	$("#upg-btn").prop("disabled", true);
	$("#upg-check-btn").prop("disabled", true);
	gwStatusLine("#upg-status", upgText.UPGRADING, "info");

	$.ajax({ url: "ajax.cgi", type: "POST", dataType: "json", data: { action: "update-run" } })
		.done(function(data) { if (data && data.ok) { upgPoll(0); } else { upgFinished(false); } })
		.fail(function() { upgFinished(false); });
}

function upgPoll(attempt) {
	if (attempt > 400) { upgFinished(false); return; }
	window.setTimeout(function() {
		$.ajax({ url: "ajax.cgi", type: "GET", dataType: "json", data: { action: "update-status" } })
			.done(function(data) {
				if (!data || !data.ok) { upgFinished(false); return; }
				if (data.running) { upgPoll(attempt + 1); return; }
				if (data.finished) { upgFinished(!!data.success); return; }
				if (attempt < 5) { upgPoll(attempt + 1); } else { upgFinished(false); }
			})
			.fail(function() { upgPoll(attempt + 1); });
	}, 3000);
}

function upgFinished(ok) {
	gwStatusLine("#upg-status", ok ? upgText.OK : upgText.ERROR, ok ? "ok" : "error");
	$("#upg-check-btn").prop("disabled", false);
	upgVersions(false);
}

</script>
