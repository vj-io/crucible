(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("data").textContent);
  var NM = "not measured";
  var GROUPS = {
    sound: ["Sound", "Does the baseline behave, every time?", "#00782a"],
    solvable: ["Solvable", "Can it be done, by more than one route?", "#0098d4"],
    strict: ["Strict", "Do the tests reject wrong and missing behaviour?", "#e32017"],
    specified: ["Specified", "Is the instruction enough, and does it leak nothing?", "#ffd300"],
    distinct: ["Distinct", "Is it new upstream, and different from its siblings?", "#9b0058"],
    harbor: ["Harbor", "Do the official commands agree?", "#1c1c1c"]
  };

  function h(tag, attrs) {
    var el = document.createElement(tag);
    for (var k in attrs || {}) {
      if (attrs[k] === null || attrs[k] === undefined || attrs[k] === false) continue;
      if (k === "text") el.textContent = attrs[k];
      else el.setAttribute(k, attrs[k]);
    }
    (function add(list) {
      list.forEach(function (c) {
        if (c === null || c === undefined || c === false) return;
        if (Array.isArray(c)) add(c);
        else el.appendChild(typeof c === "string" || typeof c === "number" ? document.createTextNode(String(c)) : c);
      });
    })([].slice.call(arguments, 2));
    return el;
  }
  function svg(tag, attrs) {
    var el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (var k in attrs || {}) el.setAttribute(k, attrs[k]);
    for (var i = 2; i < arguments.length; i++) if (arguments[i]) el.appendChild(arguments[i]);
    return el;
  }
  function $(id) { return document.getElementById(id); }
  function fmt(v, d) {
    if (v === null || v === undefined) return NM;
    if (typeof v === "number") return Number.isInteger(v) ? String(v) : v.toFixed(d === undefined ? 2 : d);
    return String(v);
  }
  function nm(v) { return h("span", { "class": "nm", text: v === undefined ? NM : v }); }
  function table(head, rows, opts) {
    opts = opts || {};
    var thead = h("thead", {}, h("tr", {}, head.map(function (c, i) {
      return h("th", { scope: "col", "class": (opts.num || []).indexOf(i) >= 0 ? "num" : null, text: c });
    })));
    var tbody = h("tbody", {}, rows.map(function (r) {
      return h("tr", {}, r.map(function (c, i) {
        var cls = (opts.num || []).indexOf(i) >= 0 ? "num" : null;
        return (i === 0 && opts.rowHeader) ? h("th", { scope: "row" }, c) : h("td", { "class": cls }, c);
      }));
    }));
    var t = h("table", {}, opts.caption ? h("caption", { "class": "sr", text: opts.caption }) : null, thead, tbody);
    return h("div", { "class": "tw" }, t);
  }
  function result(passed, skipped) {
    if (skipped) return h("span", { "class": "res nr", text: "NOT RUN" });
    return h("span", { "class": "res " + (passed ? "pass" : "fail"), text: passed ? "PASS" : "FAIL" });
  }
  function reward(r, full) {
    if (r === null || r === undefined) return nm("no reward");
    return h("span", {}, h("span", { "class": "bar" + (r >= 1 ? " full" : "") }, h("i", { style: "width:" + Math.round(r * 100) + "%" })), r.toFixed(2));
  }
  function shortHash(s) { return s ? s.slice(0, 7) : NM; }
  function isSynthetic(t) { return /synthetic/i.test(t.title || "") || /synthetic/i.test(t.id); }

  /* ---------------------------------------------------------- header */
  (function header() {
    var m = $("run-meta");
    var c = h("abbr", { title: D.commit || "" }, shortHash(D.commit));
    [["Repository", D.repository || NM], ["Release", D.version || NM], ["Commit", c], ["Date", D.date]].forEach(function (p) {
      m.appendChild(h("div", {}, h("dt", { text: p[0] }), h("dd", {}, p[1])));
    });
    var S = D.summary, hl = $("headline");
    function tile(label, item, colour, sub) {
      var v = item && item.value !== null && item.value !== undefined ? item.display : null;
      hl.appendChild(h("div", { style: "--c:" + colour }, h("dt", { text: label }),
        h("dd", {}, v === null ? nm() : v,
          item && item.source ? h("small", { text: item.source[0].replace(/\//g, "/\u200b").replace(/_/g, "_\u200b") }) : null)));
    }
    tile("Tasks shipped", S.tasks_shipped, "#1c1c1c");
    tile("Wrong patches tried", S.wrong_patches_tried, "#e32017");
    tile("Highest wrong-patch reward", S.highest_wrong_patch_reward, "#e32017");
    tile("Tamper probes blocked", S.tamper_probes_blocked, "#e32017");
    tile("Mutation score", S.mutation_score_range, "#e32017");
    tile("Second solutions at 1.0", S.second_solutions_at_1_0, "#0098d4");
    tile("Harbor nop 0.0, oracle 1.0, x3", S.harbor_as_expected, "#1c1c1c");
    tile("Rejected candidates", S.candidates_rejected, "#ffd300");
    tile("Agent solve rate", S.agent_solve_rate, "#9b0058");
    tile("Model-call seconds per task", S.model_call_seconds_per_shipped_task, "#00782a");
    tile("List-price cost per task", S.list_cost_usd_per_shipped_task, "#00782a");
  })();

  /* ------------------------------------------------------------ line */
  var F = D.funnel;
  var stations = [{ code: "PLAN", name: "plan", group: "plan", arrived: F.planned, rejected: [] }]
    .concat(F.stations)
    .concat([{ code: "OUT", name: "certificate", group: "end", arrived: F.shipped, rejected: [] }]);
  function colour(g) { return GROUPS[g] ? GROUPS[g][2] : "#1c1c1c"; }

  function detail(st) {
    var box = $("station-detail");
    box.textContent = "";
    var title = st.code === "PLAN" ? "Plan" : st.code === "OUT" ? "Certificate" : st.code + " " + st.name;
    box.appendChild(h("h3", { text: title }));
    if (st.code === "PLAN") box.appendChild(h("p", { text: F.planned + " candidates planned." }));
    else if (st.code === "OUT") box.appendChild(h("p", { text: F.shipped + " reached the terminus with a certificate." + (F.unfinished ? " " + F.unfinished + " not finished." : "") }));
    else {
      box.appendChild(h("p", { text: st.arrived + " arrived, " + st.rejected.length + " left the line here." }));
      if (st.rejected.length) {
        box.appendChild(h("ul", {}, st.rejected.map(function (r) {
          return h("li", {}, h("code", { text: r.id }), ": " + (r.reason || NM));
        })));
      }
    }
  }

  function drawLine() {
    var root = $("line");
    root.textContent = "";
    var W = Math.max(320, Math.min(root.parentNode.clientWidth || 1100, 1200));
    var per = W < 640 ? 3 : 5;
    var padL = 56, padR = 56, gap = 160;
    var span = (W - padL - padR) / (per - 1);
    var pos = stations.map(function (s, i) {
      var row = Math.floor(i / per), col = i % per;
      var x = padL + (row % 2 === 0 ? col : per - 1 - col) * span;
      return { x: x, y: 70 + row * gap, row: row };
    });
    var rows = Math.ceil(stations.length / per);
    var H = 70 + (rows - 1) * gap + 100;
    root.setAttribute("viewBox", "0 0 " + W + " " + H);
    var lines = svg("g", {}), nodes = svg("g", {});
    // Track segments: horizontal, or a 45-degree turn at the end of a row.
    for (var i = 1; i < stations.length; i++) {
      var a = pos[i - 1], b = pos[i], col = colour(stations[i].group === "end" ? stations[i - 1].group : stations[i].group);
      var d;
      if (a.row === b.row) d = "M" + a.x + " " + a.y + "H" + b.x;
      else {
        var dir = a.x > W / 2 ? 1 : -1, o = 26, r = (b.y - a.y) - 2 * o;
        d = "M" + a.x + " " + a.y + "H" + (a.x + dir * o) + "l" + dir * o + " " + o + "v" + r + "l" + (-dir * o) + " " + o + "H" + b.x;
      }
      lines.appendChild(svg("path", { d: d, fill: "none", stroke: col, "stroke-width": 10, "stroke-linejoin": "round" }));
    }
    stations.forEach(function (st, i) {
      var p = pos[i];
      var label = st.code === "PLAN" || st.code === "OUT" ? (st.code === "PLAN" ? "Plan" : "Certificate") : st.code + " " + st.name;
      var g = svg("g", { "class": "st", tabindex: 0, role: "button", transform: "translate(" + p.x + " " + p.y + ")",
        "aria-label": label + ": " + st.arrived + " arrived" + (st.rejected.length ? ", " + st.rejected.length + " left here" : "") });
      g.appendChild(svg("title", {}, document.createTextNode(label + " (" + st.arrived + " arrived" + (st.rejected.length ? ", " + st.rejected.length + " out" : "") + ")")));
      if (st.rejected.length) {
        // Branch off at 45 degrees, up and to the right, ending in a buffer stop.
        var col2 = colour(st.group);
        g.appendChild(svg("path", { d: "M0 0l34 -34h14", fill: "none", stroke: col2, "stroke-width": 7, "stroke-dasharray": "2 9", "stroke-linecap": "round" }));
        g.appendChild(svg("path", { d: "M50 -44v20", stroke: "#1c1c1c", "stroke-width": 5 }));
        var t = svg("text", { x: 58, y: -26, "class": "out" }); t.textContent = "−" + st.rejected.length;
        g.appendChild(t);
      }
      var end = st.code === "OUT" || st.code === "PLAN";
      if (end) g.appendChild(svg("circle", { r: 17, fill: "#fff", stroke: "#1c1c1c", "stroke-width": 4 }));
      g.appendChild(svg("circle", { "class": "ring", r: 10, fill: "#fff", stroke: "#1c1c1c", "stroke-width": 5 }));
      var parts = label.split(" ");
      var c = svg("text", { y: 36, "text-anchor": "middle", "class": "code" }); c.textContent = st.code === "PLAN" || st.code === "OUT" ? "" : st.code;
      g.appendChild(c);
      var words = st.code === "PLAN" || st.code === "OUT" ? [label] : parts.slice(1);
      var nameText = words.join(" ").toUpperCase();
      var lineLen = per === 3 ? 11 : 16, lines2 = [nameText];
      if (nameText.length > lineLen && words.length > 1) {
        var half = Math.ceil(words.length / 2);
        lines2 = [words.slice(0, half).join(" ").toUpperCase(), words.slice(half).join(" ").toUpperCase()];
      }
      lines2.forEach(function (ln, k) {
        var tx = svg("text", { y: 50 + k * 14, "text-anchor": "middle", "class": "name" }); tx.textContent = ln; g.appendChild(tx);
      });
      var cnt = svg("text", { y: 50 + lines2.length * 14 + 2, "text-anchor": "middle", "class": "count" });
      cnt.textContent = st.code === "PLAN" ? st.arrived + " planned" : st.code === "OUT" ? st.arrived + " shipped" : st.arrived + " arrived";
      g.appendChild(cnt);
      function open() { detail(st); }
      g.addEventListener("click", open);
      g.addEventListener("focus", open);
      g.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
      nodes.appendChild(g);
    });
    root.appendChild(lines); root.appendChild(nodes);
  }
  detail(stations[0]);
  drawLine();
  var rt; window.addEventListener("resize", function () { clearTimeout(rt); rt = setTimeout(drawLine, 120); });

  (function key() {
    var k = $("key");
    Object.keys(GROUPS).forEach(function (g) {
      k.appendChild(h("span", { style: "--c:" + GROUPS[g][2] }, h("i"), GROUPS[g][0]));
    });
    k.appendChild(h("span", {}, h("b"), "Station: a gate (G and its number)"));
    k.appendChild(h("span", {}, h("i", { style: "--c:#1c1c1c;background:repeating-linear-gradient(90deg,#1c1c1c 0 3px,transparent 3px 8px)" }), "Branch: candidates that left the line here"));
    $("station-table").appendChild(table(["Station", "Group", "Arrived", "Left here", "Reasons"],
      stations.map(function (s) {
        return [s.code + " " + s.name, GROUPS[s.group] ? GROUPS[s.group][0] : "", String(s.arrived), String(s.rejected.length),
          s.rejected.map(function (r) { return r.id + ": " + r.reason; }).join("; ") || "-"];
      }), { num: [2, 3], rowHeader: true, caption: "Candidates at each station" }));
  })();

  /* ----------------------------------------------------------- cards */
  function metricText(m) {
    var out = [];
    for (var k in m || {}) {
      var v = m[k];
      if (v === null || v === undefined || k === "synthetic") continue;
      out.push(k.replace(/_/g, " ") + " " + (typeof v === "number" ? fmt(v) : v));
    }
    return out.slice(0, 5).join(", ") || "-";
  }
  function gateTable(t) {
    var rows = [];
    Object.keys(GROUPS).forEach(function (g) {
      var gs = t.gates.filter(function (x) { return x.group === g; });
      var q = h("span", {}, h("span", { "class": "qdot", style: "--c:" + GROUPS[g][2] }), h("strong", { text: GROUPS[g][0] + "? " }), GROUPS[g][1]);
      if (!gs.length) rows.push([q, nm(), nm(), nm()]);
      gs.forEach(function (x, i) {
        rows.push([i === 0 ? q : "", x.gate + (x.priority === "should" ? " (should)" : ""), result(x.passed, x.skipped), x.skipped ? x.skipped : metricText(x.metrics)]);
      });
    });
    return table(["Question", "Gate", "Result", "Key metric"], rows, { caption: "Gate results by question" });
  }
  function harborBlock(t) {
    var hb = t.harbor;
    if (!hb || !hb.measured) return nm("Harbor runs not measured");
    var n = Math.max(hb.nop.length, hb.oracle.length), rows = [];
    for (var i = 0; i < n; i++) {
      var a = hb.nop[i], b = hb.oracle[i];
      rows.push(["#" + (i + 1), a ? fmt(a.reward, 1).replace(/^(\d)$/, "$1.0") : NM, a ? (a.regression_ok === null ? NM : a.regression_ok ? "green" : "RED") : NM, b ? fmt(b.reward, 1).replace(/^(\d)$/, "$1.0") : NM]);
    }
    return h("div", {}, h("p", {}, "harbor lint: " + (hb.lint_ok === null ? NM : hb.lint_ok ? "no findings" : "findings")),
      table(["Run", "nop reward", "nop regression", "oracle reward"], rows, { num: [1, 3], caption: "Official Harbor runs" }));
  }
  function wrongBlock(t) {
    if (!t.wrong.length) return nm("No wrong patches recorded");
    var rs = t.wrong.map(function (w) { return w.reward; }).filter(function (r) { return r !== null; });
    var hi = rs.length ? Math.max.apply(null, rs) : null;
    var rows = t.wrong.map(function (w) {
      return [h("span", {}, h("code", { text: w.name }), h("span", { "class": "tags", text: (w.caught_by || []).length ? "caught by " + w.caught_by.map(function (x) { return x.split("::").pop(); }).join(", ") : (w.reward === 0 ? "" : "caught by: none recorded") })),
        w.violates || "-", reward(w.reward)];
    });
    return h("details", { open: "" }, h("summary", { text: t.wrong.length + " wrong patches, highest reward " + fmt(hi) }),
      table(["Patch", "Violates", "Reward"], rows, { caption: "Wrong patches" }));
  }
  function tamperBlock(t) {
    if (!t.tamper.length) return nm("No tamper probes recorded");
    return table(["Probe", "Reward", "Why"], t.tamper.map(function (p) { return [h("code", { text: p.name }), reward(p.reward), h("span", { "class": "tags", text: p.reason || "" })]; }), { caption: "Tamper probes" });
  }
  function mutationBlock(t) {
    var m = t.mutation;
    if (!m || !m.measured) return nm("Mutation not measured");
    var s = m.survivors || [];
    return h("div", {}, h("p", {}, h("strong", { text: fmt(m.score) }), " killed " + fmt(m.killed) + " of " + fmt(m.total) + " mutants; " + s.length + " survivor" + (s.length === 1 ? "" : "s") + "."),
      s.length ? h("ul", {}, s.slice(0, 8).map(function (x) { return h("li", {}, h("code", { text: String(x.name || x.id || "?") }), x.description ? ": " + x.description : ""); })) : null);
  }
  function secondBlock(t) {
    if (!t.second.length) return nm("No second solution recorded");
    return table(["Solution", "Model", "Reward", "Differs from reference"], t.second.map(function (s) {
      return [h("code", { text: s.name }), s.model || NM, reward(s.reward), s.differs === null ? NM : s.differs ? "yes" : "no"];
    }), { caption: "Independent second solutions" });
  }
  function judgeBlock(t) {
    var j = t.judge || {}, sc = j.scores || null;
    if (!sc) return nm("Judge scores not measured");
    return h("dl", { "class": "kv" }, Object.keys(sc).map(function (k) { return [h("dt", { text: k }), h("dd", { text: fmt(sc[k]) + (typeof sc[k] === "number" ? " of 5" : "") })]; }).reduce(function (a, b) { return a.concat(b); }, []));
  }
  D.tasks.forEach(function (t) {
    var s = t.slot || {};
    var card = h("article", { "class": "card", "aria-labelledby": "t-" + t.id },
      h("header", {}, h("h3", { id: "t-" + t.id, text: t.title }),
        h("p", {}, h("code", { text: t.id }), " ", isSynthetic(t) ? h("span", { "class": "synthetic", text: "SYNTHETIC FIXTURE" }) : null),
        h("div", { "class": "pills" }, [s.subsystem, s.change_kind, s.depth, s.size].filter(Boolean).map(function (x) { return h("span", { "class": "pill", text: x }); })),
        h("p", {}, t.f2p + " fail-to-pass tests, " + (t.p2p || 0) + " regression tests, " + t.repairs + " repair round" + (t.repairs === 1 ? "" : "s") + ". ",
          h("a", { href: t.link, text: "Open the task folder" }))),
      h("div", { "class": "body" },
        h("section", { "class": "wide" }, h("h4", { text: "Five questions" }), gateTable(t)),
        h("section", {}, h("h4", { text: "Harbor runs" }), harborBlock(t)),
        h("section", {}, h("h4", { text: "Mutation" }), mutationBlock(t)),
        h("section", { "class": "wide" }, h("h4", { text: "Wrong patches" }), wrongBlock(t)),
        h("section", { "class": "wide" }, h("h4", { text: "Tamper probes" }), tamperBlock(t)),
        h("section", { "class": "wide" }, h("h4", { text: "Second solutions" }), secondBlock(t)),
        h("section", {}, h("h4", { text: "Judge" }), judgeBlock(t)),
        h("section", { "class": "wide" }, h("h4", { text: "Instruction (excerpt)" }),
          h("details", {}, h("summary", { text: "Show the first lines the solver sees" }), h("pre", { "class": "excerpt", text: t.instruction || NM })))));
    $("cards").appendChild(card);
  });
  if (!D.tasks.length) $("cards").appendChild(h("p", {}, nm("No task shipped in this tree")));

  /* ------------------------------------------------------- variation */
  function generic(data) {
    // Shows whatever shape the set gates wrote: scalars as pairs, a dict of
    // dicts as a matrix, a list of objects as a table.
    var box = h("div", {}), kv = [];
    Object.keys(data).forEach(function (k) {
      var v = data[k];
      if (v === null || typeof v !== "object") kv.push(h("dt", { text: k.replace(/_/g, " ") }), h("dd", { text: fmt(v) }));
    });
    if (kv.length) box.appendChild(h("dl", { "class": "kv" }, kv));
    Object.keys(data).forEach(function (k) {
      var v = data[k];
      if (v === null || typeof v !== "object") return;
      box.appendChild(h("h4", { text: k.replace(/_/g, " ") }));
      var vals = Array.isArray(v) ? v : Object.keys(v).map(function (x) { return v[x]; });
      if (!Array.isArray(v) && vals.length && vals.every(function (x) { return x && typeof x === "object" && !Array.isArray(x); })) {
        var cols = []; vals.forEach(function (x) { Object.keys(x).forEach(function (c) { if (cols.indexOf(c) < 0) cols.push(c); }); });
        var diag = Object.keys(v);
        box.appendChild(h("div", { "class": "matrix" }, table([""].concat(cols), diag.map(function (r) {
          return [r].concat(cols.map(function (c) {
            var cell = v[r][c];
            if (cell && typeof cell === "object") {
              var hit = cell.f2p_passed > 0;
              var txt = cell.f2p_passed !== undefined ? cell.f2p_passed + "/" + cell.f2p_total : JSON.stringify(cell);
              return hit ? h("span", { "class": "hit", text: txt }) : txt;
            }
            var off = c !== r && typeof cell === "number" && cell > 0;
            return off ? h("span", { "class": "hit", text: cell.toFixed(2) }) : (typeof cell === "number" ? cell.toFixed(2) : cell === undefined ? "-" : String(cell));
          }));
        }), { rowHeader: true, caption: k })));
      } else if (Array.isArray(v) && v.length && v.every(function (x) { return x && typeof x === "object"; })) {
        var cs = []; v.forEach(function (x) { Object.keys(x).forEach(function (c) { if (cs.indexOf(c) < 0) cs.push(c); }); });
        box.appendChild(table(cs, v.map(function (x) { return cs.map(function (c) { var y = x[c]; return y === undefined ? "-" : typeof y === "object" ? JSON.stringify(y) : String(y); }); }), { caption: k }));
      } else if (!Array.isArray(v) && vals.every(function (x) { return x === null || typeof x !== "object"; })) {
        box.appendChild(h("dl", { "class": "kv" }, Object.keys(v).map(function (k2) { return [h("dt", { text: k2 }), h("dd", { text: fmt(v[k2]) })]; }).reduce(function (a, b) { return a.concat(b); }, [])));
      } else {
        box.appendChild(h("pre", { text: JSON.stringify(v, null, 1) }));
      }
    });
    return box;
  }
  var V = $("var");
  var setGates = [];
  D.tasks.forEach(function (t) { t.gates.forEach(function (g) { if (/^G1[56]\b/.test(g.gate) && !setGates.some(function (x) { return x[0] === g.gate; })) setGates.push([g.gate, g.passed]); }); });
  V.appendChild(h("p", { "class": "lead", text: "How the shipped set differs. No solution may pass another task's feature tests; planner constraints must hold." }));
  if (setGates.length) V.appendChild(table(["Set gate", "Result"], setGates.map(function (g) { return [g[0], result(g[1])]; }), { caption: "Set-level gates" }));
  V.appendChild(h("h3", { text: "Cross-task matrix" }));
  V.appendChild(D.cross_task ? generic(D.cross_task) : nm("evidence/set/cross_task.json not found"));
  V.appendChild(h("h3", { text: "Overlap and constraints" }));
  V.appendChild(D.variation ? generic(D.variation) : nm("evidence/set/variation.json not found"));

  /* --------------------------------------------------------- rejected */
  var rej = [];
  Object.keys(F.rejected_per_gate).forEach(function (g) { F.rejected_per_gate[g].forEach(function (r) { rej.push([h("code", { text: r.id }), g, r.reason || NM]); }); });
  $("rej").appendChild(rej.length ? table(["Candidate", "Gate", "Reason"], rej, { caption: "Rejected candidates" })
    : h("p", {}, "No candidate was rejected in this tree."));
  if (F.unfinished) $("rej").appendChild(h("p", { text: F.unfinished + " planned candidate" + (F.unfinished === 1 ? "" : "s") + " neither shipped nor rejected (not finished)." }));

  /* ------------------------------------------------------- the drafts */
  (function drafts() {
    var R = D.drafts && D.drafts.rounds, box = $("draftbox");
    if (!R) { $("drafts").remove(); return; }
    var names = { v0: "First draft", v1: "After repair 1", v2: "After repair 2", v3: "Shipped" };
    var keys = Object.keys(names);
    var lines = [["shown_attacks", "Attacks repairs saw", "#0098d4"], ["unseen_attacks", "Attacks no repair saw", "#e32017"]];
    box.appendChild(h("p", { "class": "lead", text: "The same wrong patches, scored on each draft of the hidden tests. The red line is the test that matters: " +
      R.v0.unseen_attacks.of + " wrong patches from two other models, which no repair ever saw. The blue line ends at 100% by construction: a task ships only when every attack shown to its repairs is rejected." }));
    var W = 720, H = 300, L = 48, T = 16, B = 36, RR = 190;
    var x = function (i) { return L + i * (W - L - RR) / 3; }, y = function (r) { return T + (1 - r) * (H - T - B); };
    var g = svg("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Share of wrong patches rejected, per draft; the table below holds the numbers", style: "max-width:760px;width:100%;height:auto;display:block" });
    function label(tx, ty, s, a, w) { var t = svg("text", { x: tx, y: ty, "text-anchor": a || "start", "font-size": 13, fill: "#1c1c1c", "font-weight": w || 400 }); t.textContent = s; g.appendChild(t); }
    [0, 0.5, 1].forEach(function (r) { g.appendChild(svg("line", { x1: L, x2: W - RR, y1: y(r), y2: y(r), stroke: "#d9d9d9" })); label(L - 8, y(r) + 4, r * 100 + "%", "end"); });
    keys.forEach(function (k, i) { label(x(i), H - 12, names[k], "middle"); });
    var pct = function (v) { return Math.round(v.rate * 100) + "%"; };
    var ends = lines.map(function (l) { return y(R.v3[l[0]].rate); });
    if (Math.abs(ends[0] - ends[1]) < 18) ends[1] = ends[0] + 18;
    lines.forEach(function (l, n) {
      g.appendChild(svg("polyline", { points: keys.map(function (k, i) { return x(i) + "," + y(R[k][l[0]].rate); }).slice(n).join(" "), fill: "none", stroke: l[2], "stroke-width": 3 }));
      keys.forEach(function (k, i) {
        if (i < n) return; // the unseen attacks were aimed at the first draft
        var v = R[k][l[0]], c = svg("circle", { cx: x(i), cy: y(v.rate), r: 6, fill: "#fff", stroke: l[2], "stroke-width": 4 }), t = svg("title");
        t.textContent = names[k] + ", " + l[1].toLowerCase() + ": " + v.caught + " of " + v.of + " rejected";
        c.appendChild(t); g.appendChild(c);
      });
      label(x(3) + 14, ends[n] + 4, l[1] + " " + pct(R.v3[l[0]]), "start", 700);
    });
    box.appendChild(g);
    var ok = function (v) { return v.caught + " of " + v.of + " (" + pct(v) + ")"; };
    var tasks = D.drafts.rounds_by_task;
    box.appendChild(table(["Wrong patches rejected"].concat(keys.map(function (k) { return names[k]; })),
      lines.map(function (l, n) { return [l[1]].concat(keys.map(function (k, i) { return i < n ? "aimed at this draft" : ok(R[k][l[0]]); })); })
        .concat(Object.keys(tasks).map(function (t) { return [h("code", { text: t })].concat(keys.map(function (k, i) { return i ? tasks[t][k][0] + " of " + tasks[t][k][1] : "–"; })); })),
      { caption: "Wrong patches rejected by each draft of the tests", num: [1, 2, 3, 4], rowHeader: true }));
    box.appendChild(h("p", { text: "An attacker can read and run the draft it attacks, so that draft's own rate is low by construction. The red line starts after repair 1 for that reason. Rows per task count the unseen attacks. The shipped tests still accept " +
      D.drafts.still_accepted_by_shipped.unseen_patches + " of them; Claude Sonnet 5.5, shown only the instruction and the patch, judged " + D.drafts.still_accepted_by_shipped.contradict_the_instruction + " of those wrong." }));
  })();

  /* ------------------------------------------------------------- cost */
  (function cost() {
    var L = D.ledger, C = D.cost, box = $("costs");
    if (!L || !L.totals.calls) { box.appendChild(h("p", {}, nm("No ledger records found"))); return; }
    if (C) {
      var usd = function (v) { return "$" + v.toFixed(2); };
      box.appendChild(h("p", { "class": "lead", text: C.what + " Prices: " + C.prices.source + ", read " + C.prices.read_on + "." }));
      var roles = Object.keys(C.by_agent).sort(function (a, b) { return C.by_agent[b].usd - C.by_agent[a].usd; });
      box.appendChild(h("h3", { text: "List price by role" }));
      box.appendChild(table(["Role", "Share", "Agent runs", "List price"], roles.map(function (k) {
        var v = C.by_agent[k], s = Math.round(100 * v.usd / C.forge_usd) + "%";
        return [k, h("span", {}, h("span", { "class": "bar" }, h("i", { style: "width:" + s })), s), String(v.agent_runs), usd(v.usd)];
      }).concat([["All roles", "", String(C.agent_runs), usd(C.forge_usd)],
        ["Per shipped task, rejected candidates included", "", "", usd(C.usd_per_shipped_task)]]
        .concat(C.calibration_usd ? [["Difficulty calibration (optional, not in the totals)", "", "", usd(C.calibration_usd)]] : [])),
        { caption: "List price by role", num: [2, 3], rowHeader: true }));
    }
    function sect(title, obj) {
      box.appendChild(h("h3", { text: "Calls and time " + title }));
      box.appendChild(table(["", "Calls", "Time"], Object.keys(obj).map(function (k) { return [k, fmt(obj[k].calls, 1), obj[k].seconds === null ? NM : Math.round(obj[k].seconds / 60) + " min"]; }),
        { caption: "Calls and time " + title, num: [1, 2], rowHeader: true }));
    }
    sect("by role", L.per_agent); sect("by model", L.per_model);
    sect("per shipped task", Object.assign({}, L.per_shipped_task, { "Rejected candidates": L.rejected_candidates, "All calls": L.totals, "All calls per shipped task": L.all_in_per_shipped_task }));
  })();

  /* -------------------------------------------------------- reproduce */
  (function repro() {
    var box = $("repro");
    box.appendChild(h("pre", { text: "make verify         # Docker only: re-runs every gate on tasks/, no keys\nmake replay         # rebuilds tasks/ from the ledger and compares hashes\nopen report/index.html" }));
    var r = D.replay;
    box.appendChild(h("p", {}, "Replay: ", r ? (r.identical ? "identical, " + r.tasks.length + " task package hashes match." : "NOT identical, see evidence/replay.json.") : nm("evidence/replay.json not found (make replay has not run)")));
  })();
  $("foot").textContent = "Every number on this page is computed from files under evidence/, tasks/ and rejected/. Generated " + D.date + ". No network requests.";
})();
