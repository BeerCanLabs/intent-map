"""Deterministic, 100% self-contained interactive HTML renderer."""
from __future__ import annotations

import json
from html import escape
from core.classify import (
    NO_PAUSE_NOTE, SYSTEM_DEFINITION, USER_FACING_DEFINITION, classify_action, demo_execution, user_sees_of,
)
from render.layout import all_decisions_of, is_skipped_acceptance as _skipped
from render.svg import render_svg, completion_palette, progress_palette
from render.layout import (
    completion_tracking_active, completion_counts, progress_counts,
    demo_sign_off, waiting_demos_of, format_iso_date,
)
from render.theme import resolve_theme
from core.version import version_footer_text
from core.outputs import OUTPUT_KIND_LABELS, resolve_output_link
from core.handoff import (
    cold_read_of, cold_read_rows, cold_read_summary, contract_has_detail, defined_terms_of, demo_labels,
    edge_cases_of, is_marked, schema_format_of, schema_text,
)
from core.validate import is_safe_link


_INTERACTIVE_JS = r"""
(function () {
  var data = JSON.parse(document.getElementById("map-data").textContent);
  var completionActive = COMPLETION_ACTIVE;
  var derivedEl = document.getElementById("map-derived");
  var derived = derivedEl ? JSON.parse(derivedEl.textContent) : {};
  var panel = document.getElementById("detail-panel");
  var cards = Array.prototype.slice.call(document.querySelectorAll(".map-card"));
  var edgeEls = Array.prototype.slice.call(document.querySelectorAll(".edge-path"));
  var selectedId = null;

  // Only https:// URLs with a host and relative links (no scheme, not //host) become links.
  // Anything else, such as javascript:, data:, http:, file:, or embedded whitespace/control
  // characters, is shown as plain text. Mirrors core.validate.is_safe_link.
  function safeHref(value) {
    if (typeof value !== "string") return false;
    var text = value.trim();
    if (!text || text.length > 300) return false;
    if (/[\s\\]/.test(text) || /[\u0000-\u001f\u007f]/.test(text)) return false;
    if (text.indexOf("//") === 0) return false;
    var m = /^([a-zA-Z][a-zA-Z0-9+.\-]*):/.exec(text);
    if (m) {
      if (m[1].toLowerCase() !== "https") return false;
      try {
        var u = new URL(text);
        return u.protocol === "https:" && !!u.hostname;
      } catch (e) {
        return false;
      }
    }
    return true;
  }

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function setExpanded(cid, open) {
    cards.forEach(function (c) {
      c.setAttribute("aria-expanded", (open && c.getAttribute("data-card-id") === cid) ? "true" : "false");
    });
  }

  function cardById(cid) {
    for (var i = 0; i < cards.length; i++) {
      if (cards[i].getAttribute("data-card-id") === cid) return cards[i];
    }
    return null;
  }

  function clearSelection(returnFocus) {
    var prev = selectedId;
    selectedId = null;
    setExpanded(null, false);
    cards.forEach(function (c) { c.classList.remove("is-selected"); });
    edgeEls.forEach(function (e) { e.classList.remove("is-connected", "is-dimmed"); });
    panel.hidden = true;
    panel.innerHTML = "";
    document.body.classList.remove("tray-open");
    if (returnFocus && prev) {
      var el = cardById(prev);
      if (el) el.focus();
    }
  }

  function renderEpicDetail(demo, accent) {
    var lanes = data.lanes || [];
    var lane = null;
    for (var i = 0; i < lanes.length; i++) {
      if (lanes[i].id === demo.lane_id) { lane = lanes[i]; break; }
    }
    var edges = data.edges || [];
    var incoming = edges.filter(function (e) { return e.to === demo.id; });
    var outgoing = edges.filter(function (e) { return e.from === demo.id; });
    var byId = {};
    (data.demos || []).forEach(function (d) { byId[d.id] = d; });

    var meta = derived[demo.id] || {};
    var execKind = normExec(meta.execution || demo.execution);
    var execLower = execKind === "SYSTEM" ? "system" : "user-facing";
    var execLabel = execName(execKind);
    var actionKinds = meta.action_kinds || [];
    var userSees = meta.user_sees || [];
    var statusHtml = demo.status
      ? '<span class="html-pill neutral">' + esc(demo.status) + '</span>'
      : "";
    // Completion is progress on an approved map; shown only when tracking is active.
    var outputHref = (meta && meta.output_href) ? meta.output_href : ""; /*v0130-only*/
    var doneHtml = (completionActive && demo.completed === true) /*done-only*/
      ? '<span class="html-pill done-pill"><svg class="done-pill-icon" viewBox="0 0 12 12" width="12" height="12" aria-hidden="true" focusable="false"><circle cx="6" cy="6" r="6" fill="currentColor" opacity="0.0"/><path d="M 1.6 6.3 L 4.6 9.2 L 10.4 2.8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Completed</span></span>' /*done-only*/
      : ""; /*done-only*/
    if (doneHtml && outputHref) { /*v0130-only*/ /*done-only*/
      doneHtml = '<a class="html-pill done-pill done-pill-link" href="' + esc(outputHref) + '" rel="noopener noreferrer"><svg class="done-pill-icon" viewBox="0 0 12 12" width="12" height="12" aria-hidden="true" focusable="false"><circle cx="6" cy="6" r="6" fill="currentColor" opacity="0.0"/><path d="M 1.6 6.3 L 4.6 9.2 L 10.4 2.8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Completed · Open output</span></a>'; /*v0130-only*/ /*done-only*/
    } /*v0130-only*/ /*done-only*/
    function fmtIsoDate(val) { /*v060-only*/
      var s = String(val || "").trim(); /*v060-only*/
      var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s); /*v060-only*/
      if (!m) return s; /*v060-only*/
      var months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]; /*v060-only*/
      var mo = parseInt(m[2], 10); /*v060-only*/
      var dy = parseInt(m[3], 10); /*v060-only*/
      return (mo >= 1 && mo <= 12) ? (dy + " " + months[mo - 1] + " " + m[1]) : s; /*v060-only*/
    } /*v060-only*/
    var progressPillHtml = ""; /*v060-only*/
    var progressBlockHtml = ""; /*v060-only*/
    if (completionActive && demo.completed !== true && demo.progress && (demo.progress.state === "in_progress" || demo.progress.state === "waiting")) { /*v060-only*/
      var pr = demo.progress; /*v060-only*/
      if (pr.state === "in_progress") { /*v060-only*/
        progressPillHtml = '<span class="html-pill inprog-pill"><svg class="done-pill-icon" viewBox="0 0 12 12" width="12" height="12" aria-hidden="true" focusable="false"><circle cx="6" cy="6" r="4.5" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M 6 1.5 A 4.5 4.5 0 0 0 6 10.5 Z" fill="currentColor"/></svg><span>In progress</span></span>'; /*v060-only*/
        progressBlockHtml = '<div class="progress-callout progress-callout-inprog"><strong>In progress</strong>' + (pr.since ? ' <span class="callout-meta">Since ' + esc(fmtIsoDate(pr.since)) + '</span>' : '') + '</div>'; /*v060-only*/
      } else { /*v060-only*/
        progressPillHtml = '<span class="html-pill wait-pill"><svg class="done-pill-icon" viewBox="0 0 12 12" width="12" height="12" aria-hidden="true" focusable="false"><path d="M 2.5 1.8 L 9.5 1.8 M 2.5 10.2 L 9.5 10.2 M 3.3 1.8 L 3.3 3.6 L 6 6 L 8.7 3.6 L 8.7 1.8 M 3.3 10.2 L 3.3 8.4 L 6 6 L 8.7 8.4 L 8.7 10.2" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Waiting</span></span>'; /*v060-only*/
        progressBlockHtml = '<div class="progress-callout progress-callout-wait"><strong>Waiting on ' + esc(pr.waiting_on) + '</strong>: ' + esc(pr.reason) + (pr.since ? '<div class="callout-meta">Since ' + esc(fmtIsoDate(pr.since)) + '</div>' : '') + '</div>'; /*v060-only*/
      } /*v060-only*/
    } /*v060-only*/
    var signOffBlockHtml = ""; /*v060-only*/
    if (completionActive && demo.completed === true && demo.sign_off && demo.sign_off.by && demo.sign_off.at) { /*v060-only*/
      var so = demo.sign_off; /*v060-only*/
      var who = so.on_behalf_of ? (so.by + " for " + so.on_behalf_of) : so.by; /*v060-only*/
      signOffBlockHtml = '<div class="signoff-callout"><strong>Signed off by ' + esc(who) + ', ' + esc(fmtIsoDate(so.at)) + '</strong>' + (so.note ? '<div class="callout-meta">' + esc(so.note) + '</div>' : '') + '</div>'; /*v060-only*/
    } /*v060-only*/

    var independentHtml = ""; /*v090-only*/
    if (typeof demo.independent_because === "string" && demo.independent_because.trim()) { /*v090-only*/
      independentHtml = '<div class="detail-block detail-independent"><h3>Independent because</h3>' + /*v090-only*/
        '<p>' + esc(demo.independent_because.trim()) + '</p></div>'; /*v090-only*/
    } /*v090-only*/
    var sampleHtml = "";
    if (demo.sample_output) {
      var sHead = typeof demo.sample_output === "object" ? (demo.sample_output.heading || "Sample Output") : "Sample Output";
      var sBody = typeof demo.sample_output === "object" ? (demo.sample_output.body || "") : String(demo.sample_output);
      sampleHtml = '<div class="detail-block"><h3>' + esc(sHead) + '</h3>' +
        '<pre class="sample-output">' + esc(sBody) + '</pre></div>';
    }
    sampleHtml = independentHtml + sampleHtml; /*v090-only*/

    var criteriaHtml = "";
    if (demo.acceptance_criteria && demo.acceptance_criteria.length) {
      var items = demo.acceptance_criteria.map(function (c) {
        return "<li>" + esc(c) + "</li>";
      }).join("");
      criteriaHtml = '<div class="detail-block"><h3>Acceptance Criteria</h3>' +
        '<ul class="detail-list">' + items + '</ul></div>';
    }

    var edgeCases = (data.edge_cases || []).filter(function (e) { return e && e.applies_to && e.applies_to.indexOf(demo.id) !== -1; }); /*v080-only*/
    if (edgeCases.length) { /*v080-only*/
      criteriaHtml += '<div class="detail-block detail-edge-cases"><h3>Edge Cases</h3><ul class="detail-list">' + /*v080-only*/
        edgeCases.map(function (e) { return '<li><strong>' + esc(e.case) + '</strong>: ' + esc(e.expected) + '</li>'; }).join("") + /*v080-only*/
        '</ul></div>'; /*v080-only*/
    } /*v080-only*/
    var edgesHtml = "";
    if (incoming.length || outgoing.length) {
      var parts = [];
      incoming.forEach(function (e) {
        var src = byId[e.from];
        var srcLabel = src ? ("Demo " + src.demo + " (" + src.name + ")") : e.from;
        parts.push('<div class="edge-chip"><strong>From ' + esc(srcLabel) + '</strong> — ' +
          esc(e.label) + '<span class="edge-intent">' + esc(e.intent) + '</span></div>');
      });
      outgoing.forEach(function (e) {
        var dst = byId[e.to];
        var dstLabel = dst ? ("Demo " + dst.demo + " (" + dst.name + ")") : e.to;
        parts.push('<div class="edge-chip"><strong>To ' + esc(dstLabel) + '</strong> — ' +
          esc(e.label) + '<span class="edge-intent">' + esc(e.intent) + '</span></div>');
      });
      edgesHtml = '<div class="detail-block"><h3>Connected Edges</h3>' + parts.join("") + '</div>';
    }

    // Human gates & actions are listed separately from the verification actions, and only when
    // the demo has human_steps[], so demos without them show the same tray as before.
    var humanSteps = Array.isArray(demo.human_steps) ? demo.human_steps.filter(function (h) { return h && typeof h === "object"; }) : [];
    var humanHtml = "";
    if (humanSteps.length) {
      var kindLabel = { "approval": "Approval", "decision": "Decision", "manual-action": "Manual action", "acceptance": "Acceptance" };
      var whenLabel = { "before": "Hard stop \u00b7 Before", "if-needed": "If needed" };
      var verifyItems = (demo.actions || []).map(function (a, i) {
        return '<li><span class="hs-badge hs-exec">' + esc(execName(normExec(actionKinds[i] || a.execution))) + '</span> ' + esc(a.summary) + '</li>';
      }).join("");
      var stepItems = humanSteps.map(function (h) {
        var k = String(h.kind || "");
        var w = String(h.when || "");
        var skipped = k === "acceptance" && h.skippable === true;
        var extra = "";
        if (h.reason) extra += '<span class="hs-meta"><strong>Why:</strong> ' + esc(h.reason) + '</span>';
        if (skipped && h.risk_acknowledged) extra += '<span class="hs-meta hs-risk"><strong>Risk acknowledged:</strong> ' + esc(h.risk_acknowledged) + '</span>';
        if (h.owner) extra += '<span class="hs-meta"><strong>Owner:</strong> ' + esc(h.owner) + '</span>';
        return '<li class="hs-item"><span class="hs-badges">' +
          '<span class="hs-badge hs-kind hs-kind-' + esc(k) + '">' + esc(kindLabel[k] || k) + '</span>' +
          '<span class="hs-badge hs-when ' + (skipped ? "hs-skipped" : (w === "before" ? "hs-hard" : "hs-cond")) + '">' + esc(skipped ? "Skipped \u00b7 risk acknowledged" : (whenLabel[w] || w)) + '</span></span>' +
          '<span class="hs-summary">' + esc(h.summary) + '</span>' + extra + '</li>';
      }).join("");
      humanHtml =
        '<div class="detail-block verify-block"><h3>Verification actions</h3>' +
          '<p class="hs-note">These checks prove the completed work and decide the demo\'s classification.</p>' +
          '<ul class="detail-list hs-list">' + verifyItems + '</ul></div>' +
        '<div class="detail-block human-steps-block" id="tray-human-steps"><h3>Human gates &amp; actions</h3>' +
          '<p class="hs-note">Approvals, decisions and manual steps around this demo. They are not part of the demo and do not change its classification.</p>' +
          '<ul class="detail-list hs-list hs-steps">' + stepItems + '</ul></div>';
    }

    var outputHtml = ""; /*v0130-only*/
    if (demo.output && typeof demo.output === "object") { /*v0130-only*/
      var kindLabels = { "code": "Code", "decision-record": "Decision record", "report": "Report", "dataset": "Dataset", "document": "Document" }; /*v0130-only*/
      var oKind = kindLabels[demo.output.kind] || String(demo.output.kind || ""); /*v0130-only*/
      var oLoc = String(demo.output.location || ""); /*v0130-only*/
      var locHtml = outputHref ? ('<a class="output-link" href="' + esc(outputHref) + '" rel="noopener noreferrer">' + esc(outputHref) + '</a>') : ('<span class="output-placeholder">' + esc(oLoc) + '</span>'); /*v0130-only*/
      outputHtml = '<div class="detail-block output-block"><h3>Output</h3><p><strong>' + esc(oKind) + '</strong> · ' + locHtml + '</p><p><strong>Done test:</strong> ' + esc(demo.output.done_test || "") + '</p></div>'; /*v0130-only*/
    } /*v0130-only*/
    var testCasesHtml = ""; /*v0130-only*/
    if (Array.isArray(demo.test_cases) && demo.test_cases.length) { /*v0130-only*/
      testCasesHtml = '<div class="detail-block test-cases-block"><h3>Test cases</h3><ul class="detail-list">' + demo.test_cases.map(function (tc) { return '<li><strong>Given</strong> ' + esc(tc.given || "") + ', <strong>expect</strong> ' + esc(tc.expect || "") + '</li>'; }).join("") + '</ul></div>'; /*v0130-only*/
    } /*v0130-only*/
    var decisionsHtml = ""; /*v0111-only*/
    Array.prototype.slice.call(document.querySelectorAll(".decision-tag-more")).forEach(function (more) { /*v0111-only*/
      if (more.getAttribute("data-decision-demo") !== demo.id) return; /*v0111-only*/
      var all = Array.isArray(data.upfront_decisions) ? data.upfront_decisions.filter(function (u) { return u && typeof u === "object"; }) : []; /*v0111-only*/
      var items = []; /*v0111-only*/
      all.forEach(function (u, idx) { /*v0111-only*/
        if (!Array.isArray(u.applies_to) || u.applies_to.indexOf(demo.id) === -1) return; /*v0111-only*/
        var code = (typeof u.code === "string" && u.code) ? u.code : "D" + (idx + 1); /*v0111-only*/
        var answered = u.status === "answered"; /*v0111-only*/
        var text = "<strong>" + esc(code) + "</strong> (" + (answered ? "answered" : "open") + "): " + esc(u.question || ""); /*v0111-only*/
        if (answered && u.answer) text += "<br><strong>Answer:</strong> " + esc(u.answer); /*v0111-only*/
        items.push("<li>" + text + "</li>"); /*v0111-only*/
      }); /*v0111-only*/
      decisionsHtml = '<div class="detail-block detail-decisions"><h3>Decisions (' + items.length + ')</h3><ul class="detail-list">' + items.join("") + "</ul></div>"; /*v0111-only*/
    }); /*v0111-only*/
    panel.innerHTML =
      '<div class="detail-header">' +
        '<div>' +
          '<div class="detail-coord" style="color:' + esc(accent) + '">Demo ' + esc(demo.demo) +
            ' · Phase ' + esc(demo.phase) + ' · ' + esc(lane ? lane.name : demo.lane_id) + '</div>' +
          '<h2 class="detail-title" id="detail-title">' + esc(demo.name) + '</h2>' +
        '</div>' +
        '<div class="detail-badges">' +
          '<span class="html-pill exec-pill ' + esc(execLower) + '">' + execIcon(execKind) + '<span>' + esc(execLabel) + '</span></span>' +
          doneHtml +
          progressPillHtml + /*v060-only*/
          statusHtml +
          '<button type="button" class="close-btn" id="close-detail" aria-label="Close demo details">Close</button>' +
        '</div>' +
      '</div>' +
      progressBlockHtml + /*v060-only*/
      signOffBlockHtml + /*v060-only*/
      decisionsHtml + /*v0111-only*/
      '<div class="detail-grid">' +
        '<div class="detail-block">' +
          '<h3>Value Statement</h3>' +
          '<p>' + esc(demo.value_statement || demo.demo_line) + '</p>' +
          '<h3>What you should expect from this demo</h3>' +
          '<p>' + esc(demo.observable) + '</p>' +
          '<h3>Demo Type</h3>' +
          (execKind === "SYSTEM"
            ? '<p><strong>System</strong> — This result happens behind the scenes; people using the product normally do not see it.</p>' +
              '<p class="exec-note">It is shown through checks such as a query, a log, or a test, and can be marked done automatically.</p>'
            : '<p><strong>User-facing</strong> — Someone using the product normally would see or experience this result.</p>' +
              '<div class="exec-note"><p>What a person can see:</p><ul class="detail-list">' +
              userSees.map(function (s) { return '<li>' + esc(s) + '</li>'; }).join("") +
              '</ul><p>Being User-facing does not make work wait for anyone to look at this. It can be checked and marked done automatically, and later work keeps moving.</p>' +
              (humanSteps.some(function (h) { return h.kind === "acceptance" && h.skippable !== true; })
                ? '<p>This demo also has a separate acceptance gate, listed under Human gates &amp; actions.</p>' : '') +
              '</div>') +
        '</div>' +
        '<div>' + outputHtml + testCasesHtml + sampleHtml + criteriaHtml + humanHtml + edgesHtml + '</div>' + /*v0130-only*/
        '<div>' + sampleHtml + criteriaHtml + humanHtml + edgesHtml + '</div>' + /*legacy-detail-grid*/
      '</div>';
  }

  function renderInitiativeDetail(epic, accent) {
    var tracks = data.tracks || [];
    var track = null;
    for (var i = 0; i < tracks.length; i++) {
      if (tracks[i].id === epic.track_id) { track = tracks[i]; break; }
    }
    var edges = data.edges || [];
    var incoming = edges.filter(function (e) { return e.to === epic.id; });
    var outgoing = edges.filter(function (e) { return e.from === epic.id; });
    var byId = {};
    (data.epics || []).forEach(function (ep) { byId[ep.id] = ep; });

    var statePill = epic.approval_state
      ? '<span class="html-pill neutral">' + esc(String(epic.approval_state).toUpperCase()) + '</span>'
      : "";
    var mapRef = "";
    if (typeof epic.epic_map === "string" && epic.epic_map) {
      mapRef = safeHref(epic.epic_map)
        ? '<p><a href="' + esc(epic.epic_map.trim()) + '">Epic Map: ' + esc(epic.epic_map) + ' →</a></p>'
        : '<p>Epic Map: ' + esc(epic.epic_map) + '</p>';
    } else if (epic.epic_map && epic.epic_map.url) {
      mapRef = safeHref(epic.epic_map.url)
        ? '<p><a href="' + esc(String(epic.epic_map.url).trim()) + '" target="_blank" rel="noopener">Open Epic Map →</a></p>'
        : '<p>Epic Map: ' + esc(epic.epic_map.url) + '</p>';
    }

    var edgeItems = [];
    incoming.forEach(function (e) {
      var src = byId[e.from];
      edgeItems.push('<div class="edge-chip"><strong>After ' + esc(src ? src.title : e.from) + '</strong> — ' +
        esc(e.label) + '<span class="edge-intent">' + esc(e.intent) + '</span></div>');
    });
    outgoing.forEach(function (e) {
      var dst = byId[e.to];
      edgeItems.push('<div class="edge-chip"><strong>Unblocks ' + esc(dst ? dst.title : e.to) + '</strong> — ' +
        esc(e.label) + '<span class="edge-intent">' + esc(e.intent) + '</span></div>');
    });

    var coordPrefix = epic.kind === "workstream"
      ? (epic.number != null ? ("Workstream · #" + esc(epic.number)) : (epic.child_issues && epic.child_issues.length ? ("Workstream · " + epic.child_issues.length + " issues") : "Workstream"))
      : (epic.number != null ? ("Epic #" + esc(epic.number)) : esc(epic.id));
    var childHtml = "";
    if (epic.child_issues && epic.child_issues.length) {
      childHtml = '<div class="detail-block"><h3>Child Issues</h3><p>' +
        epic.child_issues.map(function (c) { return '<code>' + esc(c) + '</code>'; }).join(" ") + '</p></div>';
    }
    panel.innerHTML =
      '<div class="detail-header">' +
        '<div>' +
          '<div class="detail-coord" style="color:' + esc(accent) + '">' + coordPrefix +
            ' · Layer ' + esc(epic.layer) + ' · ' + esc(track ? track.name : epic.track_id) + '</div>' +
          '<h2 class="detail-title" id="detail-title">' + esc(epic.title) + '</h2>' +
        '</div>' +
        '<div class="detail-badges">' +
          statePill +
          '<button type="button" class="close-btn" id="close-detail" aria-label="Close demo details">Close</button>' +
        '</div>' +
      '</div>' +
      '<div class="detail-grid">' +
        '<div class="detail-block">' +
          '<h3>Client-Facing Outcome</h3>' +
          '<p>' + esc(epic.summary || epic.outcome || "") + '</p>' +
          childHtml +
          mapRef +
        '</div>' +
        '<div class="detail-block">' +
          '<h3>Cross-Epic Dependencies</h3>' +
          (edgeItems.length ? edgeItems.join("") : "<p>No cross-epic dependencies.</p>") +
        '</div>' +
      '</div>';
  }

  function normExec(kind) {
    return (kind === "SYSTEM" || kind === "DETERMINISTIC") ? "SYSTEM" : "USER_FACING";
  }

  function execName(kind) {
    return kind === "SYSTEM" ? "System" : "User-facing";
  }

  function execIcon(kind) {
    if (kind === "SYSTEM") {
      return '<svg class="pill-icon" data-icon="gear" viewBox="0 0 11 11" width="11" height="11" aria-hidden="true" focusable="false">' +
        '<circle cx="5.5" cy="5.5" r="4.1" fill="none" stroke="currentColor" stroke-width="1.9" stroke-dasharray="1.6 1.62"/><circle cx="5.5" cy="5.5" r="3.0" fill="none" stroke="currentColor" stroke-width="1.3"/><circle cx="5.5" cy="5.5" r="0.9" fill="currentColor"/></svg>';
    }
    return '<svg class="pill-icon" data-icon="eye" viewBox="0 0 11 11" width="11" height="11" aria-hidden="true" focusable="false">' +
      '<path d="M 0.6 5.5 C 1.9 3.2 3.6 2.1 5.5 2.1 C 7.4 2.1 9.1 3.2 10.4 5.5 C 9.1 7.8 7.4 8.9 5.5 8.9 C 3.6 8.9 1.9 7.8 0.6 5.5 Z" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/><circle cx="5.5" cy="5.5" r="1.6" fill="currentColor"/></svg>';
  }

  function selectCard(cardEl) {
    var cid = cardEl.getAttribute("data-card-id");
    if (selectedId === cid) {
      clearSelection(false);
      return;
    }
    selectedId = cid;
    setExpanded(cid, true);
    cards.forEach(function (c) {
      if (c.getAttribute("data-card-id") === cid) {
        c.classList.add("is-selected");
      } else {
        c.classList.remove("is-selected");
      }
    });
    edgeEls.forEach(function (e) {
      var connected = (e.getAttribute("data-from") || "").split(" ").indexOf(cid) >= 0 || (e.getAttribute("data-to") || "").split(" ").indexOf(cid) >= 0;
      e.classList.toggle("is-connected", connected);
      e.classList.toggle("is-dimmed", !connected);
    });

    var accent = cardEl.getAttribute("data-accent") || "#1084FE";
    if (data.kind === "initiative-map") {
      var epics = data.epics || [];
      for (var i = 0; i < epics.length; i++) {
        if (epics[i].id === cid) { renderInitiativeDetail(epics[i], accent); break; }
      }
    } else {
      var demos = data.demos || [];
      for (var j = 0; j < demos.length; j++) {
        if (demos[j].id === cid) { renderEpicDetail(demos[j], accent); break; }
      }
    }
    panel.hidden = false;
    document.body.classList.add("tray-open");
    var closeBtn = document.getElementById("close-detail");
    if (closeBtn) closeBtn.addEventListener("click", function () { clearSelection(true); });
  }

  Array.prototype.slice.call(document.querySelectorAll(".hs-demo-link")).forEach(function (btn) {
    btn.addEventListener("click", function () {
      var target = cardById(btn.getAttribute("data-demo-id"));
      if (!target) return;
      if (selectedId !== target.getAttribute("data-card-id")) selectCard(target);
      if (target.scrollIntoView) target.scrollIntoView({ block: "nearest", inline: "nearest" });
    });
  });

  function highlightDecision(code) {
    var row = code ? document.getElementById("decision-" + code) : null;
    Array.prototype.slice.call(document.querySelectorAll(".decision-row.is-highlighted")).forEach(function (r) { r.classList.remove("is-highlighted"); });
    if (row) row.classList.add("is-highlighted");
  }
  Array.prototype.slice.call(document.querySelectorAll("a.decision-tag-link")).forEach(function (a) {
    a.addEventListener("click", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      var tag = a.querySelector(".decision-tag");
      var code = tag ? tag.getAttribute("data-upfront-code") : "";
      var target = (code && document.getElementById("decision-" + code)) || document.getElementById("decisions");
      if (target && target.scrollIntoView) target.scrollIntoView({ behavior: "smooth", block: "center" });
      highlightDecision(code);
    });
  });
  Array.prototype.slice.call(document.querySelectorAll(".waiting-row")).forEach(function (row) { /*v060-only*/
    function jumpToDemo(ev) { /*v060-only*/
      ev.stopPropagation(); /*v060-only*/
      var target = cardById(row.getAttribute("data-demo-id")); /*v060-only*/
      if (!target) return; /*v060-only*/
      if (selectedId !== target.getAttribute("data-card-id")) selectCard(target); /*v060-only*/
      if (target.scrollIntoView) target.scrollIntoView({ behavior: "smooth", block: "center", inline: "nearest" }); /*v060-only*/
    } /*v060-only*/
    row.addEventListener("click", jumpToDemo); /*v060-only*/
    row.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); jumpToDemo(ev); } }); /*v060-only*/
  }); /*v060-only*/
  Array.prototype.slice.call(document.querySelectorAll(".waiting-summary-link")).forEach(function (el) { /*v060-only*/
    function jumpToWaiting(ev) { /*v060-only*/
      ev.stopPropagation(); /*v060-only*/
      var sec = document.getElementById("waiting"); /*v060-only*/
      if (sec && sec.scrollIntoView) sec.scrollIntoView({ behavior: "smooth", block: "start" }); /*v060-only*/
    } /*v060-only*/
    el.addEventListener("click", jumpToWaiting); /*v060-only*/
    el.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); jumpToWaiting(ev); } }); /*v060-only*/
  }); /*v060-only*/
  Array.prototype.slice.call(document.querySelectorAll(".decision-demo-link, .upfront-demo-link")).forEach(function (g) {
    function go(ev) {
      ev.stopPropagation();
      var target = cardById(g.getAttribute("data-demo-id"));
      if (!target) return;
      if (selectedId !== target.getAttribute("data-card-id")) selectCard(target);
      if (target.scrollIntoView) target.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
    g.addEventListener("click", go);
    g.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(ev); } });
  });

  function openFromMarker(markerEl) {
    var target = cardById(markerEl.getAttribute("data-card-id"));
    if (!target) return;
    if (selectedId !== target.getAttribute("data-card-id")) selectCard(target);
    var section = document.getElementById("tray-human-steps");
    if (section && section.scrollIntoView) section.scrollIntoView({ block: "nearest" });
  }
  Array.prototype.slice.call(document.querySelectorAll(".human-marker")).forEach(function (markerEl) {
    markerEl.addEventListener("click", function (ev) { ev.stopPropagation(); openFromMarker(markerEl); });
    markerEl.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); openFromMarker(markerEl); }
    });
  });

  Array.prototype.slice.call(document.querySelectorAll(".decision-tag-more")).forEach(function (more) { /*v0111-only*/
    function openDecisions(ev) { /*v0111-only*/
      ev.stopPropagation(); /*v0111-only*/
      var target = cardById(more.getAttribute("data-decision-demo")); /*v0111-only*/
      if (target && selectedId !== target.getAttribute("data-card-id")) selectCard(target); /*v0111-only*/
      var list = panel.querySelector(".detail-decisions"); /*v0111-only*/
      if (list && list.scrollIntoView) list.scrollIntoView({ block: "nearest" }); /*v0111-only*/
    } /*v0111-only*/
    more.addEventListener("click", openDecisions); /*v0111-only*/
    more.addEventListener("keydown", function (ev) { /*v0111-only*/
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); ev.stopPropagation(); openDecisions(ev); } /*v0111-only*/
    }); /*v0111-only*/
  }); /*v0111-only*/
  cards.forEach(function (cardEl) {
    cardEl.addEventListener("click", function () { selectCard(cardEl); });
    cardEl.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        selectCard(cardEl);
      }
    });
  });

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && selectedId) clearSelection(true);
  });

  // Clicking outside the tray (and not on a demo card) closes it.
  document.addEventListener("click", function (ev) {
    if (!selectedId) return;
    if (panel.contains(ev.target)) return;
    if (ev.target.closest && ev.target.closest(".map-card")) return;
    if (ev.target.closest && ev.target.closest(".hs-demo-link")) return;
    if (ev.target.closest && ev.target.closest(".human-marker")) return;
    if (ev.target.closest && ev.target.closest(".upfront-demo-link")) return;
    if (ev.target.closest && ev.target.closest(".decision-tag-more")) return; /*v0111-only*/
    if (ev.target.closest && ev.target.closest(".decision-tag-link")) return;
    clearSelection(false);
  });
})();
"""


def _handoff_table(sid: str, title: str, intro: str, headers: tuple[str, ...], rows: list[str]) -> str:
    table = ""
    if rows:
        ths = "".join(f'<th scope="col">{escape(h)}</th>' for h in headers)
        table = (
            f'<div class="table-wrap"><table class="contract-table handoff-table">'
            f'<thead><tr>{ths}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        )
    return (
        f'<section class="contract-section handoff-section" id="{sid}" aria-labelledby="{sid}-title">'
        f'<h2 id="{sid}-title">{escape(title)}</h2>'
        f'<p class="human-steps-intro">{escape(intro)}</p>{table}</section>'
    )


def _demo_link(did: str, label: str) -> str:
    return f'<button type="button" class="decision-demo-link" data-demo-id="{escape(did)}">{escape(label)}</button>'


def _handoff_sections(doc: dict) -> tuple[str, str]:
    """(Defined terms + Edge cases, Cold-read check) HTML for an Epic Map."""
    spec = []
    terms = defined_terms_of(doc)
    if terms:
        rows = [
            f'<tr><td class="handoff-key">{escape(str(t.get("term", "")))}</td>'
            f'<td>{escape(str(t.get("definition", "")))}</td></tr>' for t in terms
        ]
        spec.append(_handoff_table("defined-terms", "Defined terms", "What these terms mean everywhere in this map.",
                                   ("Term", "Definition"), rows))
    cases = edge_cases_of(doc)
    if cases:
        labels = demo_labels(doc)
        rows = []
        for e in cases:
            ap = e.get("applies_to") or []
            where = ", ".join(_demo_link(str(a), labels.get(a, str(a))) for a in ap) if ap else '<span class="hs-none">Whole map</span>'
            rows.append(
                f'<tr><td class="handoff-key">{escape(str(e.get("case", "")))}</td>'
                f'<td>{escape(str(e.get("expected", "")))}</td><td class="handoff-where">{where}</td></tr>'
            )
        spec.append(_handoff_table("edge-cases", "Edge cases", "Boundaries, exclusions and partial matches, and what should happen.",
                                   ("Case", "Expected behavior", "Applies to"), rows))
    cold = ""
    cr = cold_read_of(doc)
    if cr is not None:
        rows = []
        for r in cold_read_rows(doc):
            where = _demo_link(r["demo_id"], r["where"]) if r["demo_id"] else escape(r["where"])
            cls = "cold-status cold-open" if r["open"] else "cold-status"
            res = f'<span class="{cls}">{escape(r["status"])}</span>' + (
                f'<span class="cold-resolution">{escape(r["resolution"])}</span>' if r["resolution"] else "")
            rows.append(f'<tr><td class="handoff-key handoff-where">{where}</td><td>{escape(r["question"])}</td><td>{res}</td></tr>')
        cold = _handoff_table("cold-read", "Cold-read check", cold_read_summary(doc, format_iso_date(cr.get("at"))),
                              ("Where", "What a fresh reader would guess", "Resolution"), rows)
    return "\n  ".join(spec), cold


def _contract_detail_html(item: dict, marked: bool) -> str:
    if not (contract_has_detail(item) or (marked and item.get("notes"))):
        return ""
    bits = []
    if item.get("notes"):
        bits.append(f'<p class="contract-notes"><strong>Notes:</strong> {escape(str(item["notes"]))}</p>')
    url = item.get("schema_url")
    if url:
        shown = escape(str(url))
        link = (f'<a class="contract-schema-link" href="{shown}" rel="noopener noreferrer">{shown}</a>'
                if is_safe_link(url) else shown)
        bits.append(f'<p class="contract-link"><strong>Schema link:</strong> {link}</p>')
    if "schema" in item:
        fmt = escape(schema_format_of(item))
        name = escape(str(item.get("name", "")))
        bits.append(
            f'<details class="contract-schema"><summary>View full schema for {name} ({fmt})</summary>'
            f'<pre class="sample-output contract-schema-body">{escape(schema_text(item.get("schema")))}</pre></details>'
        )
    return f'<tr class="contract-detail-row"><td colspan="5">{"".join(bits)}</td></tr>'


_HANDOFF_CSS = (
    ".handoff-table th:nth-child(2), .handoff-table td:nth-child(2) { min-width: 0; white-space: normal; }\n"
    ".handoff-table td { overflow-wrap: anywhere; line-height: 1.45; }\n"
    ".handoff-key { font-weight: 700; color: var(--text); }\n"
    "#defined-terms .handoff-key { width: 24%; }\n"
    "#edge-cases .handoff-key { width: 34%; }\n"
    ".handoff-where { width: 16%; }\n"
    ".cold-status { display: block; font-weight: 700; color: var(--text); }\n"
    ".cold-status.cold-open { display: inline-block; padding: 0 8px; border: 1.5px dashed var(--text); border-radius: 999px; }\n"
    ".cold-resolution { display: block; margin-top: 2px; }\n"
    ".contract-has-detail td { border-bottom: none; }\n"
    ".contract-detail-row td { padding-top: 0; }\n"
    ".contract-notes, .contract-link { margin: 0 0 6px; font-size: 12.5px; overflow-wrap: anywhere; }\n"
    ".contract-notes { color: var(--text-muted); }\n"
    ".contract-schema-link { color: var(--text); font-family: var(--mono); font-size: 12px; text-decoration: underline; }\n"
    ".contract-schema summary { cursor: pointer; font-weight: 700; font-size: 12.5px; color: var(--text); }\n"
    ".contract-schema-body { margin: 8px 0 4px; max-height: 720px; overflow: auto; }\n"
)


def _enrich_doc(doc: dict) -> dict:
    """Ensure every epic-map demo carries computed execution & execution_reasons."""
    out = json.loads(json.dumps(doc))
    if out.get("kind", "epic-map") == "epic-map":
        for d in out.get("demos") or []:
            ex, reasons = demo_execution(d.get("actions"))
            d["execution"] = ex
            d["execution_reasons"] = reasons
    return out


def _script_json(value: object) -> str:
    """JSON for a script element. No text in it can end the script, start a comment or look like a tag."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return "<\\/".join(part.replace("<", "\\u003c") for part in text.split("</"))


def render_html(
    doc: dict,
    *,
    theme=None,
    show_pills: bool = True,
    show_title: bool = True,
    show_footer: bool = True,
) -> str:
    """Render a validated epic-map-v3 view or initiative-map-v1 document to self-contained HTML."""
    resolved = resolve_theme(theme)
    if not resolved["ok"]:
        raise ValueError("Invalid theme: " + "; ".join(resolved["errors"]))
    th = resolved["theme"]
    colors = th["colors"]
    shapes = th["shapes"]
    font = th["typography"]["fontFamily"]
    mono = th["typography"]["monoFamily"]

    enriched = _enrich_doc(doc)
    done_pal = completion_palette(colors)
    prog_pal = progress_palette(colors)
    done_c, in_prog_c, wait_c, _total_c = progress_counts(doc)
    show_done = done_c > 0
    has_progress = (in_prog_c + wait_c) > 0
    has_sign_off = completion_tracking_active(doc) and any(
        demo_sign_off(d) is not None for d in (doc.get("demos") or []) if isinstance(d, dict)
    )
    has_v060 = has_progress or has_sign_off
    has_v0130 = (
        isinstance(doc.get("output_home"), str) and bool(doc["output_home"].strip())
    ) or any(
        isinstance(d, dict) and (isinstance(d.get("output"), dict) or bool(d.get("test_cases")))
        for d in (doc.get("demos") or [])
    )
    js_code = _INTERACTIVE_JS
    if has_v0130:
        js_code = "".join(line for line in js_code.splitlines(keepends=True) if "legacy-detail-grid" not in line)
    else:
        js_code = "".join(line.replace(" /*legacy-detail-grid*/", "") for line in js_code.splitlines(keepends=True) if "v0130-only" not in line)
    if not any(e.get("applies_to") for e in edge_cases_of(doc)):
        js_code = "".join(line for line in js_code.splitlines(keepends=True) if "v080-only" not in line)
    if not any(
        isinstance(d, dict) and isinstance(d.get("independent_because"), str) and d["independent_because"].strip()
        for d in (doc.get("demos") or [])
    ):
        # Maps without independence reasons keep byte-identical HTML: drop the v0.9.0-only lines.
        js_code = "".join(line for line in js_code.splitlines(keepends=True) if "v090-only" not in line)
    if not has_v060:
        # Maps without progress or sign_off omit the progress and sign-off lines.
        js_code = "".join(line for line in js_code.splitlines(keepends=True) if "v060-only" not in line)
    if not (show_done or has_v060):
        # Maps with no completed demos or progress keep byte-identical HTML: drop the completion-only lines.
        js_code = "".join(line for line in js_code.splitlines(keepends=True) if "COMPLETION_ACTIVE" not in line and "doneHtml" not in line and "Completion is progress" not in line and "done-only" not in line)
    else:
        js_code = js_code.replace("COMPLETION_ACTIVE", "true")
    done_css_vars = (
        f'  --done-fill: {done_pal["fill"]};\n  --done-ink: {done_pal["ink"]};\n' if show_done else ""
    )
    if has_v060:
        done_css_vars += (
            f'  --inprog-fill: {prog_pal["inProgress"]["fill"]};\n'
            f'  --inprog-ink: {prog_pal["inProgress"]["ink"]};\n'
            f'  --wait-fill: {prog_pal["waiting"]["fill"]};\n'
            f'  --wait-ink: {prog_pal["waiting"]["ink"]};\n'
        )
    done_css_rules = (
        ".html-pill.done-pill {\n  background: var(--done-fill);\n  color: var(--done-ink);\n  border-color: var(--done-fill);\n}\n"
        ".done-pill-icon { flex: none; }\n" if show_done else ""
    )
    if has_v060:
        if not show_done:
            done_css_rules += ".done-pill-icon { flex: none; }\n"
        done_css_rules += (
            ".html-pill.inprog-pill {\n  background: var(--inprog-fill);\n  color: var(--inprog-ink);\n  border-color: var(--inprog-fill);\n}\n"
            ".html-pill.wait-pill {\n  background: var(--wait-fill);\n  color: var(--wait-ink);\n  border-color: var(--wait-fill);\n}\n"
            ".progress-callout, .signoff-callout {\n  margin: 0 0 14px;\n  padding: 10px 14px;\n  border-radius: 8px;\n  font-size: 13px;\n  line-height: 1.45;\n  background: var(--surface-subtle);\n  border-left: 4px solid var(--border);\n}\n"
            ".progress-callout-inprog { border-left-color: var(--inprog-fill); }\n"
            ".progress-callout-wait { border-left-color: var(--wait-fill); }\n"
            ".signoff-callout { border-left-color: var(--done-fill); }\n"
            ".callout-meta { margin-top: 3px; font-size: 12px; color: var(--text-muted); }\n"
            ".waiting-section {\n  margin-top: 20px;\n  background: var(--surface);\n  border: 1.5px solid var(--wait-fill);\n  border-radius: 12px;\n  padding: 18px 20px;\n}\n"
            ".waiting-section h2 { margin: 0 0 4px; font-size: 16px; font-weight: 800; color: var(--text); }\n"
            ".waiting-section .section-intro { margin: 0 0 12px; font-size: 12.5px; color: var(--text-muted); }\n"
            ".waiting-table { width: 100%; border-collapse: collapse; font-size: 13px; }\n"
            ".waiting-table th { text-align: left; font-size: 10.5px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); padding: 8px 10px; border-bottom: 1px solid var(--border); }\n"
            ".waiting-table td { padding: 10px; border-bottom: 1px solid var(--border); vertical-align: top; }\n"
            ".waiting-table tr:last-child td { border-bottom: none; }\n"
            ".waiting-row { cursor: pointer; }\n"
            ".waiting-row:hover, .waiting-row:focus-visible { background: var(--surface-subtle); outline: none; }\n"
            ".waiting-demo-link { appearance: none; background: none; border: none; padding: 0; font: inherit; font-weight: 700; color: var(--text); text-decoration: underline; text-underline-offset: 2px; cursor: pointer; text-align: left; }\n"
            ".waiting-demo-name { display: block; font-size: 12px; color: var(--text-muted); margin-top: 2px; }\n"
            ".waiting-on-cell { font-weight: 700; color: var(--wait-fill); }\n"
            ".waiting-since-cell { white-space: nowrap; color: var(--text-muted); font-size: 12.5px; }\n"
        )
    marked = doc.get("kind", "epic-map") == "epic-map" and is_marked(doc)
    contracts = doc.get("shared_contract") if isinstance(doc.get("shared_contract"), list) else []
    if doc.get("kind", "epic-map") == "epic-map" and (
        marked or defined_terms_of(doc) or edge_cases_of(doc) or cold_read_of(doc) is not None
        or any(contract_has_detail(c) for c in contracts)
    ):
        done_css_rules += _HANDOFF_CSS
    if has_v0130:
        if show_done:
            done_css_rules += (
                ".demo-done-check-link { cursor: pointer; }\n"
                ".demo-done-check-link:focus-visible .demo-done-check-bg { stroke-width: 2.6; }\n"
                ".html-pill.done-pill-link { text-decoration: none; }\n"
                ".html-pill.done-pill-link:hover, .html-pill.done-pill-link:focus-visible { text-decoration: underline; }\n"
            )
        done_css_rules += (
            ".output-link { color: var(--text); text-decoration: underline; text-underline-offset: 2px; word-break: break-word; }\n"
            ".output-placeholder { color: var(--text-muted); font-style: italic; }\n"
        )

    svg_markup = render_svg(enriched, theme=th, show_pills=show_pills, show_title=show_title, embedded=True)
    if 'class="decision-tag decision-tag-more"' not in svg_markup:
        # Pages whose decision chips all fit keep byte-identical HTML.
        js_code = "".join(line for line in js_code.splitlines(keepends=True) if "v0111-only" not in line)
    kind = enriched.get("kind", "epic-map")
    if kind == "initiative-map":
        page_title = f'Intent Map · {enriched["initiative"]["id"]} — {enriched["initiative"]["title"]}'
    else:
        ep = enriched["epic"]
        ref = f'#{ep["number"]} ' if ep.get("number") is not None else ""
        page_title = f'Intent Map · Epic Map {ref}— {ep["title"]}'

    int_b = colors["badges"]["USER_FACING"]
    det_b = colors["badges"]["SYSTEM"]

    from render.layout import map_heading
    heading_title, heading_sub = map_heading(enriched)
    legend_html = ""
    if kind == "epic-map" and show_pills:
        legend_html = (
            '<ul class="legend-inline sr-only" aria-label="Demo type legend">'
            f'<li>User-facing: {escape(USER_FACING_DEFINITION)}</li>'
            f'<li>System: {escape(SYSTEM_DEFINITION)}</li>'
            f'<li>{escape(NO_PAUSE_NOTE)}</li>'
            '</ul>'
        )

    embedded_json = _script_json(doc)
    derived_map: dict[str, dict] = {}
    if kind == "epic-map":
        for d in enriched.get("demos") or []:
            if "id" in d:
                derived_map[d["id"]] = {
                    "execution": d.get("execution"),
                    "execution_reasons": d.get("execution_reasons") or [],
                    "action_kinds": [classify_action(a)[0] for a in d.get("actions") or []],
                    "user_sees": user_sees_of(d.get("actions")),
                }
                if has_v0130:
                    href = resolve_output_link(doc, d)
                    if href:
                        derived_map[d["id"]]["output_href"] = href
    derived_json = _script_json(derived_map)

    banner_html = ""
    if kind == "initiative-map":
        banner_html = (
            '<div class="initiative-banner" role="note" aria-label="Initiative map notice">'
            '<strong>Informational only. No approval gate.</strong> '
            'Each epic below is approved on its own epic map before implementation begins.'
            '</div>'
        )

    from render.layout import lane_color_map
    lane_colors = lane_color_map(enriched.get("lanes") or [], th) if kind == "epic-map" else {}

    def slice_chip(slice_id: str) -> str:
        sid = str(slice_id)
        color = lane_colors.get(sid)
        if not color:
            return f'<span class="slice-chip slice-chip-plain">{escape(sid)}</span>'
        return (
            f'<span class="slice-chip" data-slice-id="{escape(sid)}" style="--chip-accent: {escape(color)}">'
            f'<span class="slice-chip-dot" aria-hidden="true"></span>{escape(sid)}</span>'
        )

    intent_html = ""
    if heading_sub:
        intent_html = (
            '<section class="intent-block intent-section" id="intent" aria-labelledby="intent-title">'
            '<h2 id="intent-title" class="intent-eyebrow">Intent</h2>'
            f'<p class="intent-statement">{escape(heading_sub)}</p>'
            '</section>'
        )

    waiting_html = ""
    if kind == "epic-map":
        wrows_data = waiting_demos_of(enriched)
        if wrows_data:
            wrows = []
            for wd, wprog in wrows_data:
                wid = escape(str(wd.get("id", "")))
                wnum = escape(str(wd.get("demo", "")))
                wname = escape(str(wd.get("name", "")))
                won = escape(str(wprog.get("waiting_on", "")))
                wreason = escape(str(wprog.get("reason", "")))
                wsince = escape(format_iso_date(wprog.get("since"))) if wprog.get("since") else "&mdash;"
                wrows.append(
                    f'<tr class="waiting-row" data-demo-id="{wid}" role="button" tabindex="0" '
                    f'aria-label="Jump to Demo {wnum}: {wname}">'
                    f'<td><button type="button" class="waiting-demo-link" tabindex="-1">Demo {wnum}</button>'
                    f'<span class="waiting-demo-name">{wname}</span></td>'
                    f'<td class="waiting-on-cell">{won}</td>'
                    f'<td>{wreason}</td>'
                    f'<td class="waiting-since-cell">{wsince}</td>'
                    '</tr>'
                )
            waiting_html = (
                '<section class="waiting-section" id="waiting" aria-labelledby="waiting-title">'
                '<h2 id="waiting-title">Waiting</h2>'
                '<p class="section-intro">Demos blocked on someone or something outside this map. Longest waiting first. Click a row to jump to its card.</p>'
                '<table class="waiting-table"><thead><tr>'
                '<th scope="col">Demo</th><th scope="col">Waiting on</th><th scope="col">Reason</th><th scope="col">Since</th>'
                '</tr></thead><tbody>'
                + "".join(wrows)
                + '</tbody></table></section>'
            )

    decisions_html = ""
    if kind == "epic-map":
        all_dec = all_decisions_of(enriched)
        if all_dec:
            open_upfront = sum(1 for r in all_dec if r["scope"] == "upfront" and r["status"] == "open")
            dec_intro = (
                "All decisions for this map, with their dependencies and expected inputs. "
                + ("Open upfront decisions have no inline dependencies and must be answered before approving this map."
                   if open_upfront else "Upfront decisions have no inline dependencies; in-line decisions depend on prior demo work.")
            )
            drows = []
            for r in all_dec:
                if r["scope"] == "upfront":
                    st = r["status"]
                    code = escape(r["code"])
                    id_cell = f'<span class="dcode-badge dcode-{st}">{code}</span>'
                    st_cell = f'<span class="dstatus-pill dstatus-{st}">{"ANSWERED" if st == "answered" else "OPEN"}</span>'
                    chips_html = ""
                    if r["options"]:
                        chips_html = '<div class="decision-options">' + "".join(
                            f'<span class="decision-opt">{escape(o)}</span>' for o in r["options"]
                        ) + "</div>"
                    ans_html = (
                        f'<span class="decision-answer"><strong>Answer:</strong> {escape(r["answer"])}</span>'
                        if r["answer"] else ""
                    )
                    dec_cell = (
                        f'<span class="decision-q">{escape(r["title"])}</span>'
                        + (f'<span class="hs-reason">{escape(r["detail"])}</span>' if r["detail"] else "")
                        + chips_html
                        + ans_html
                    )
                    dep_cell = '<span class="dep-none">None (upfront)</span>'
                    row_cls = f'decision-row decision-upfront decision-{st}'
                    row_extra = f' data-upfront-code="{code}"'
                else:
                    is_hard = r["when"] == "before"
                    id_cell = (
                        '<span class="hs-when hs-hard">Hard stop</span>'
                        if is_hard else '<span class="hs-when hs-cond">If needed</span>'
                    )
                    st_cell = '<span class="dstatus-inline">In-line</span>'
                    dec_cell = (
                        f'<span class="decision-q">{escape(r["title"])}</span>'
                        + (f'<span class="hs-reason">{escape(r["detail"])}</span>' if r["detail"] else "")
                    )
                    dep_html = escape(r["dependencies_text"])
                    for dep_did, dep_lbl in r["dependency_demos"]:
                        btn = f'<button type="button" class="decision-demo-link" data-demo-id="{escape(dep_did)}">{escape(dep_lbl)}</button>'
                        dep_html = dep_html.replace(escape(dep_lbl), btn, 1)
                    dep_cell = f'<span class="dep-inline">{dep_html}</span>'
                    row_cls = "decision-row decision-inline"
                    row_extra = ""

                inp_cell = escape(r["expected_input"]) if r["expected_input"] else '<span class="hs-none">&mdash;</span>'
                if r["applies"]:
                    app_cell = ", ".join(
                        f'<button type="button" class="decision-demo-link" data-demo-id="{escape(did)}">{escape(lbl)}</button>'
                        for did, lbl in r["applies"]
                    )
                else:
                    app_cell = '<span class="hs-none">Whole map</span>'
                own_cell = escape(r["owner"]) if r["owner"] else '<span class="hs-none">&mdash;</span>'
                drows.append(
                    f'<tr class="{row_cls}" id="{escape(r["row_id"])}"{row_extra}>'
                    f'<td class="dec-col-id">{id_cell}</td>'
                    f'<td class="dec-col-status">{st_cell}</td>'
                    f'<td class="dec-col-q">{dec_cell}</td>'
                    f'<td class="dec-col-deps">{dep_cell}</td>'
                    f'<td class="dec-col-input">{inp_cell}</td>'
                    f'<td class="dec-col-applies">{app_cell}</td>'
                    f'<td class="dec-col-owner">{own_cell}</td>'
                    '</tr>'
                )
            decisions_html = (
                f'<section class="contract-section decisions-section{" decisions-has-open" if open_upfront else ""}" '
                'id="decisions" aria-labelledby="decisions-title">'
                '<h2 id="decisions-title">Decisions</h2>'
                f'<p class="human-steps-intro">{escape(dec_intro)}</p>'
                '<div class="table-wrap"><table class="contract-table decisions-table">'
                '<caption class="sr-only">All decisions for this map, including upfront decisions with no inline dependencies and in-line decisions with their dependencies and expected inputs.</caption>'
                '<thead><tr>'
                '<th scope="col">#</th>'
                '<th scope="col">Status</th>'
                '<th scope="col">Decision</th>'
                '<th scope="col">Dependencies</th>'
                '<th scope="col">Expected input</th>'
                '<th scope="col">Applies to</th>'
                '<th scope="col">Owner</th>'
                '</tr></thead>'
                f'<tbody>{"".join(drows)}</tbody>'
                '</table></div></section>'
            )

    contract_html = ""
    if kind == "epic-map" and enriched.get("shared_contract"):
        rows = []
        for item in enriched["shared_contract"]:
            consumer_ids = item.get("consumers") or []
            consumers = " ".join(slice_chip(c) for c in consumer_ids)
            val = item.get("value_or_signature") or item.get("value") or ""
            detail = _contract_detail_html(item, marked)
            rows.append(
                ('<tr class="contract-has-detail">' if detail else "<tr>") +
                f'<td><code>{escape(item["name"])}</code></td>'
                f'<td>{escape(item["kind"])}</td>'
                f'<td><code>{escape(val)}</code></td>'
                f'<td>{slice_chip(item["owner_slice"])}</td>'
                f'<td><span class="slice-chips">{consumers}</span></td>'
                "</tr>" + detail
            )
        contract_html = (
            '<section class="contract-section" aria-labelledby="shared-contract-title">'
            '<h2 id="shared-contract-title">Shared Contract</h2>'
            '<div class="table-wrap"><table class="contract-table">'
            '<caption class="sr-only">Names, schemas and settings shared across slices, with the slice that owns each and the slices that consume it.</caption><thead><tr><th scope="col">Name</th><th scope="col">Kind</th><th scope="col">Value / Signature</th><th scope="col">Owner Slice</th><th scope="col">Consumers</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody>'
            '</table></div></section>'
        )

    spec_html, cold_html = _handoff_sections(enriched) if kind == "epic-map" else ("", "")

    human_html = ""
    if kind == "epic-map":
        kind_labels = {"approval": "Approval", "decision": "Decision", "manual-action": "Manual action", "acceptance": "Acceptance"}
        when_labels = {"before": "Hard stop \u00b7 Before", "if-needed": "If needed"}
        # Not inside the f-strings below: Python before 3.12 takes no backslash there.
        skipped_label = "Skipped \u00b7 risk acknowledged"
        no_owner = '<span class="hs-none">&mdash;</span>'
        hrows = []
        for d in sorted((d for d in enriched.get("demos") or [] if isinstance(d, dict)), key=lambda d: d.get("demo") or 0):
            steps = d.get("human_steps")
            if not isinstance(steps, list):
                continue
            for h in steps:
                if not isinstance(h, dict):
                    continue
                k = str(h.get("kind") or "")
                w = str(h.get("when") or "")
                owner = h.get("owner")
                hrows.append(
                    "<tr>"
                    f'<td class="hs-demo-cell"><button type="button" class="hs-demo-link" data-demo-id="{escape(str(d.get("id", "")))}" '
                    f'aria-label="Open details for Demo {escape(str(d.get("demo", "")))}">Demo {escape(str(d.get("demo", "")))}</button>'
                    f'<span class="hs-demo-name">{escape(str(d.get("name", "")))}</span></td>'
                    f'<td><span class="hs-badge hs-kind hs-kind-{escape(k)}">{escape(kind_labels.get(k, k))}</span></td>'
                    f'<td><span class="hs-badge hs-when {"hs-skipped" if _skipped(h) else ("hs-hard" if w == "before" else "hs-cond")}">'
                    f'{escape(skipped_label if _skipped(h) else when_labels.get(w, w))}</span></td>'
                    f'<td class="hs-needed">{escape(str(h.get("summary") or ""))}'
                    + (f'<span class="hs-reason">{escape(str(h["reason"]))}</span>' if h.get("reason") else "")
                    + (f'<span class="hs-reason hs-risk"><strong>Risk acknowledged:</strong> {escape(str(h["risk_acknowledged"]))}</span>'
                       if _skipped(h) and h.get("risk_acknowledged") else "")
                    + "</td>"
                    f'<td>{escape(str(owner)) if owner else no_owner}</td>'
                    "</tr>"
                )
        if hrows:
            human_html = (
                '<section class="contract-section human-steps-section" id="human-gates" aria-labelledby="human-steps-title">'
                '<h2 id="human-steps-title">Human Gates &amp; Actions</h2>'
                '<p class="human-steps-intro">Approvals, decisions and manual steps that people handle around a demo. '
                'They are not part of the demo itself and do not change its User-facing or System label.</p>'
                '<div class="table-wrap"><table class="contract-table human-steps-table">'
                '<caption class="sr-only">Human approvals, decisions and manual actions, with the demo each belongs to, when it is needed, and who handles it.</caption>'
                '<thead><tr><th scope="col">Demo</th><th scope="col">Kind</th><th scope="col">When</th><th scope="col">Needed</th><th scope="col">Owner</th></tr></thead>'
                f'<tbody>{"".join(hrows)}</tbody>'
                '</table></div></section>'
            )

    next_line = "\n  "
    footer_html = (
        f'<footer class="map-version-footer">{escape(version_footer_text())}</footer>\n' if show_footer else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(page_title)}</title>
<style>
:root {{
  --bg: {colors["background"]};
  --surface: {colors["surface"]};
  --surface-subtle: {colors["surfaceSubtle"]};
  --text: {colors["text"]};
  --text-muted: {colors["textMuted"]};
  --border: {colors["panelBorder"]};
  --code-bg: {colors["codeBg"]};
  --arrow: {colors["arrow"]};
  --arrow-active: {colors["arrowActive"]};
{done_css_vars}  --int-fill: {int_b["fill"]};
  --int-ink: {int_b["ink"]};
  --int-border: {int_b["border"]};
  --int-sel-fill: {int_b["selectedFill"]};
  --int-sel-ink: {int_b["selectedInk"]};
  --int-sel-border: {int_b["selectedBorder"]};
  --int-sel-dot: {int_b["selectedDot"]};
  --det-fill: {det_b["fill"]};
  --det-ink: {det_b["ink"]};
  --det-border: {det_b["border"]};
  --det-sel-fill: {det_b["selectedFill"]};
  --det-sel-ink: {det_b["selectedInk"]};
  --det-sel-border: {det_b["selectedBorder"]};
  --det-sel-dot: {det_b["selectedDot"]};
  --font: {font};
  --mono: {mono};
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  padding: 20px 24px 40px;
  background: var(--bg);
  color: var(--text);
  font-family: var(--font);
  line-height: 1.5;
}}
.page-shell {{
  max-width: 1440px;
  margin: 0 auto;
}}
.initiative-banner {{
  margin: 0 0 14px;
  padding: 10px 14px;
  border-radius: 8px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  font-size: 13px;
  color: var(--text);
}}
.map-frame {{
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow-x: auto;
  padding: 6px;
}}
.epic-map-svg {{
  display: block;
  max-width: 100%;
  height: auto;
  margin: 0 auto;
}}
.sr-only {{
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}}
.page-header {{ margin: 0 0 12px; }}
.page-header h1 {{
  margin: 0;
  font-size: 20px;
  font-weight: 800;
  color: var(--text);
}}
.page-header .page-outcome {{
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--text-muted);
}}
.legend-inline {{
  display: flex;
  gap: 8px;
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}}
.map-card {{
  cursor: pointer;
  outline: none;
}}
.map-card .card-focus {{
  opacity: 0;
  pointer-events: none;
}}
.map-card:focus-visible .card-focus {{
  opacity: 1;
}}
.close-btn:focus-visible,
a:focus-visible,
button:focus-visible {{
  outline: 3px solid var(--text);
  outline-offset: 2px;
}}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{
    transition: none !important;
    animation: none !important;
  }}
}}
.map-card .card-bg {{
  transition: stroke-width 120ms ease, filter 120ms ease;
}}
.map-card:hover .card-bg,
.map-card:focus-visible .card-bg {{
  filter: drop-shadow(0 3px 8px rgba(15, 23, 42, 0.14));
}}
.map-card.is-selected .card-bg {{
  stroke-width: {shapes["selectedBorderWidth"] + 0.7};
  filter: drop-shadow(0 4px 12px rgba(15, 23, 42, 0.18));
}}
.map-card.is-selected .card-pill .pill-bg {{
  fill: var(--text);
  stroke: var(--text);
}}
.map-card.is-selected .card-pill .pill-text {{
  fill: var(--bg);
}}
.map-card.is-selected .card-pill {{
  color: var(--bg) !important;
}}
.edge-path {{
  transition: stroke 120ms ease, stroke-width 120ms ease, opacity 120ms ease;
}}
.edge-path.is-connected {{
  stroke: var(--arrow-active);
  stroke-width: 2.5;
  marker-end: url(#arrow-head-active);
}}
.edge-path.is-dimmed {{
  opacity: 0.28;
}}
.hint-bar {{
  margin: 10px 2px 0;
  font-size: 12px;
  color: var(--text-muted);
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}}
.map-version-footer {{
  margin: 14px 2px 0;
  font-size: 12px;
  color: var(--text-muted);
  text-align: right;
}}
.detail-panel {{
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  width: min(440px, 92vw);
  z-index: 50;
  overflow-y: auto;
  margin: 0;
  background: var(--surface);
  border: 0;
  border-left: 1px solid var(--border);
  border-radius: 0;
  padding: 24px 24px 32px;
  box-shadow: -8px 0 24px rgba(15, 23, 42, 0.12);
}}
.detail-panel[hidden] {{ display: none; }}
.exec-note {{ font-weight: 600; border-left: 3px solid var(--border); padding-left: 10px; }}
.detail-header {{
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  border-bottom: 1px solid var(--border);
  padding-bottom: 12px;
  margin-bottom: 14px;
}}
.detail-coord {{
  font-size: 12px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: 4px;
}}
.detail-title {{
  margin: 0;
  font-size: 18px;
  font-weight: 800;
  color: var(--text);
}}
.detail-badges {{
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}}
.html-pill {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.3px;
  border: 1px solid transparent;
}}
.html-pill.user-facing,
.html-pill.system,
.html-pill.exec-pill {{
  background: var(--surface-subtle);
  color: var(--text);
  border-color: var(--text-muted);
}}
.html-pill .pill-icon {{ flex: none; }}
.html-pill.neutral {{
  background: var(--surface-subtle);
  color: var(--text);
  border-color: var(--border);
}}
{done_css_rules}.close-btn {{
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  color: var(--text);
  border-radius: 8px;
  padding: 4px 10px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}}
.detail-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 16px;
}}
.detail-block h3 {{
  margin: 0 0 6px;
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: var(--text-muted);
}}
.detail-block p {{
  margin: 0 0 10px;
  font-size: 14px;
}}
.sample-output {{
  margin: 0 0 12px;
  padding: 12px 14px;
  border-radius: 8px;
  background: var(--code-bg);
  border: 1px solid var(--border);
  font-family: var(--mono);
  font-size: 12px;
  line-height: 1.5;
  overflow-x: auto;
  white-space: pre-wrap;
}}
.detail-list {{
  margin: 0 0 12px;
  padding-left: 18px;
  font-size: 13.5px;
}}
.detail-list li {{
  margin-bottom: 5px;
}}
.edge-chip {{
  display: block;
  padding: 8px 10px;
  margin-bottom: 6px;
  border-radius: 8px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  font-size: 13px;
}}
.edge-chip strong {{ color: var(--text); }}
.edge-chip .edge-intent {{
  display: block;
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 2px;
}}
.contract-section {{
  margin-top: 20px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px 20px;
}}
.contract-section h2 {{
  margin: 0 0 10px;
  font-size: 15px;
  font-weight: 800;
}}
.table-wrap {{ overflow-x: auto; }}
.contract-table {{
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}}
.contract-table th, .contract-table td {{
  text-align: left;
  padding: 8px 10px;
  border-bottom: 1px solid var(--border);
  vertical-align: top;
  overflow-wrap: normal;
  word-break: normal;
}}
.contract-table th:nth-child(2), .contract-table td:nth-child(2) {{
  min-width: 130px;
  white-space: nowrap;
}}
.contract-table td:nth-child(3) {{
  overflow-wrap: break-word;
}}
.contract-table th {{
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.4px;
  color: var(--text-muted);
}}
.slice-chips {{
  display: inline-flex;
  flex-wrap: wrap;
  gap: 4px;
}}
.slice-chip {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 9px 2px 7px;
  border-radius: 999px;
  border: 1.5px solid var(--chip-accent, var(--border));
  background: var(--surface);
  color: var(--text);
  font-family: var(--mono);
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1.4;
  white-space: nowrap;
  box-shadow: inset 0 0 0 999px color-mix(in srgb, var(--chip-accent, transparent) 10%, transparent);
}}
.slice-chip-dot {{
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--chip-accent, var(--text-muted));
  flex: none;
}}
.slice-chip-plain {{ border-style: dashed; }}
.human-steps-intro {{
  margin: -4px 0 12px;
  font-size: 13px;
  color: var(--text-muted);
}}
.human-steps-table td {{ vertical-align: top; }}
.human-steps-table th:nth-child(2), .human-steps-table td:nth-child(2),
.human-steps-table th:nth-child(3), .human-steps-table td:nth-child(3) {{
  min-width: 0;
  white-space: nowrap;
}}
.hs-demo-cell {{ white-space: nowrap; }}
.hs-demo-link {{
  font: inherit;
  font-weight: 700;
  color: var(--text);
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  text-decoration: underline;
  text-decoration-style: dotted;
  text-underline-offset: 3px;
}}
.hs-demo-link:focus-visible {{ outline: 3px solid var(--text); outline-offset: 2px; border-radius: 3px; }}
.hs-demo-name {{ display: block; font-size: 12px; color: var(--text-muted); white-space: normal; min-width: 120px; }}
.hs-needed {{ min-width: 260px; }}
.hs-reason {{ display: block; margin-top: 3px; font-size: 12px; color: var(--text-muted); }}
.hs-none {{ color: var(--text-muted); }}
.hs-badge {{
  display: inline-flex;
  align-items: center;
  padding: 1px 8px;
  border-radius: 4px;
  border: 1px dashed var(--text-muted);
  background: var(--surface-subtle);
  color: var(--text);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.3px;
  white-space: nowrap;
  line-height: 1.5;
}}
.hs-when {{ border-style: solid; border-color: var(--border); background: var(--surface); color: var(--text-muted); font-weight: 600; }}
.hs-exec {{ border-style: solid; border-color: var(--border); font-size: 10px; }}
.hs-note {{ font-size: 12.5px; color: var(--text-muted); }}
.hs-list {{ padding-left: 0; list-style: none; }}
.hs-list li {{ margin-bottom: 8px; }}
.hs-item {{
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface-subtle);
}}
.hs-badges {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 4px; }}
.hs-summary {{ display: block; font-size: 13.5px; }}
.hs-meta {{ display: block; margin-top: 3px; font-size: 12px; color: var(--text-muted); }}
.contract-table code {{
  font-family: var(--mono);
  font-size: 12px;
  background: var(--code-bg);
  padding: 2px 5px;
  border-radius: 4px;
}}
.hs-when.hs-hard {{
  background: #B45309;
  border: 1.6px solid #7C2D12;
  color: #FFFFFF;
  font-weight: 800;
}}
.hs-when.hs-skipped {{ border-style: solid; border-color: var(--text-muted); background: var(--surface); color: var(--text); font-weight: 700; }}
.decision-tag-link, .upfront-demo-link {{ cursor: pointer; }}
.upfront-row.is-highlighted .upfront-code {{ stroke-width: 3; }}
.upfront-row.is-highlighted {{ filter: drop-shadow(0 0 4px rgba(180, 83, 9, 0.9)); }}
.upfront-row.is-highlighted text {{ text-decoration: underline; }}
.hs-when.hs-cond {{
  background: var(--surface);
  border: 1.4px dashed #B45309;
  color: #9A3412;
  font-weight: 700;
}}
.human-marker {{ cursor: pointer; outline: none; }}
.human-marker:focus-visible .stop-gate-bg,
.human-marker:focus-visible .if-needed-bg {{ stroke-width: 3; }}
.stoppage-summary-link {{ cursor: pointer; }}
#human-gates, #decisions, #intent {{ scroll-margin-top: 16px; }}
.intent-section {{
  margin-top: 16px;
  padding: 14px 18px 14px 20px;
  border-radius: 10px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-left: 4px solid var(--text);
}}
.intent-section .intent-eyebrow {{
  margin: 0 0 6px;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 1.4px;
  text-transform: uppercase;
  color: var(--text);
}}
.intent-statement {{
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.45;
  color: var(--text);
}}
.decisions-section.decisions-has-open {{
  border-color: #B45309;
}}
.dec-col-id, .dec-col-status, .dec-col-applies {{ white-space: nowrap; }}
.decisions-table .hs-when {{ display: inline-block; padding: 2px 7px; border-radius: 5px; font-size: 11px; white-space: nowrap; }}
.dcode-badge {{
  display: inline-block;
  padding: 2px 8px;
  border-radius: 5px;
  font-size: 11.5px;
  font-weight: 800;
  white-space: nowrap;
}}
.dcode-open {{
  background: var(--surface);
  border: 1.4px dashed #B45309;
  color: #9A3412;
}}
.dcode-answered {{
  background: #DCFCE7;
  border: 1.2px solid #16A34A;
  color: #166534;
}}
.dstatus-pill {{
  display: inline-block;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 10.5px;
  font-weight: 800;
  letter-spacing: 0.3px;
  white-space: nowrap;
}}
.dstatus-open {{
  background: #B45309;
  color: #FFFFFF;
}}
.dstatus-answered {{
  background: #DCFCE7;
  border: 1px solid #16A34A;
  color: #166534;
}}
.dstatus-inline {{
  display: inline-block;
  font-size: 11.5px;
  font-weight: 700;
  color: var(--text-muted);
  white-space: nowrap;
}}
.decision-q {{
  display: block;
  font-weight: 700;
  color: var(--text);
}}
.decision-options {{
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 6px;
}}
.decision-opt {{
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11.5px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  color: var(--text);
}}
.decision-answer {{
  display: block;
  margin-top: 5px;
  font-size: 12.5px;
  color: #166534;
}}
.dep-none {{
  display: inline-block;
  padding: 2px 7px;
  border-radius: 5px;
  font-size: 11.5px;
  font-weight: 600;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  color: var(--text-muted);
  white-space: nowrap;
}}
.decision-demo-link {{
  appearance: none;
  background: none;
  border: none;
  padding: 0;
  font: inherit;
  font-weight: 700;
  color: var(--text);
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}}
.decision-demo-link:hover {{
  color: var(--arrow-active);
}}
.decision-row.is-highlighted {{
  background: rgba(180, 83, 9, 0.10);
  outline: 2px solid #B45309;
  outline-offset: -2px;
}}
</style>
</head>
<body>
<main class="page-shell" id="main">
  <header class="page-header sr-only">
    <h1>{escape(heading_title)}</h1>
    <p class="page-outcome">{escape(heading_sub)}</p>
  </header>
  {legend_html}
  {banner_html}
  <div class="map-frame">
    {svg_markup}
  </div>
  <div class="hint-bar">
    <span>Click any card to inspect its walkthrough, value statement, sample output, and connected edges. Press <strong>Esc</strong> to close.</span>
    <span>Intent Map · Theme: <strong>{escape(th["name"])}</strong></span>
  </div>
  <section id="detail-panel" class="detail-panel" role="region" aria-live="polite" aria-labelledby="detail-title" hidden></section>
  {intent_html}{(next_line + waiting_html) if waiting_html else ""}
  {decisions_html}{((next_line if decisions_html else "") + spec_html) if spec_html else ""}
  {contract_html}
  {human_html}{(next_line + cold_html) if cold_html else ""}
</main>
{footer_html}<script type="application/json" id="map-data">{embedded_json}</script>
<script type="application/json" id="map-derived">{derived_json}</script>
<script>{js_code}</script>
</body>
</html>
"""
