"""Build the interactive, self-contained AI Council web dashboard.

When served by FastAPI (http://localhost:8000), the UI connects live to all
API endpoints (/api/health, /api/debates, /api/lab, /api/db/summary, export,
delete). When opened directly from disk as dashboard.html, it falls back
gracefully to the embedded snapshot so every tab stays readable offline.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path


def _b64(path: str | Path) -> str:
    return base64.b64encode(Path(path).read_bytes()).decode("ascii")


def _safe_json_for_script(obj: object) -> str:
    """Serialize JSON safely for embedding inside a <script> tag."""
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


CSS = r"""
:root {
  --bg: #F5F4EF;
  --surface: #FFFFFF;
  --surface-alt: #FAF9F5;
  --ink: #0F172A;
  --ink-soft: #334155;
  --muted: #64748B;
  --line: #E4E1D7;
  --line-strong: #CFCABC;
  --navy: #142D4C;
  --navy-2: #1E4268;
  --teal: #1D6B5A;
  --teal-bg: #E3F3EE;
  --rust: #BC522B;
  --rust-bg: #FCE9E1;
  --amber: #A16207;
  --amber-bg: #FEF4DB;
  --red: #991B1B;
  --red-bg: #FEE2E2;
  --slate-bg: #ECEAE2;
  --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.04);
  --shadow-md: 0 6px 20px rgba(15, 23, 42, 0.07);
  --shadow-lg: 0 18px 48px rgba(15, 23, 42, 0.16);
  --radius: 14px;
  --radius-sm: 9px;
}

* { box-sizing: border-box; }
[hidden] { display: none !important; }
html, body { margin: 0; padding: 0; }
body {
  background: var(--bg);
  color: var(--ink);
  font: 14.5px/1.58 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}

/* ---------- Top App Bar ---------- */
.topbar {
  background: linear-gradient(135deg, #0F233C 0%, #163354 58%, #1C5C4F 100%);
  color: #F8FAFC;
  border-bottom: 1px solid rgba(255,255,255,0.10);
}
.topbar-inner {
  max-width: 1200px;
  margin: 0 auto;
  padding: 20px 24px 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.brand-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
.brand {
  display: flex;
  align-items: center;
  gap: 13px;
}
.brand-mark {
  width: 40px;
  height: 40px;
  border-radius: 11px;
  background: rgba(255,255,255,0.12);
  border: 1px solid rgba(255,255,255,0.22);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.brand h1 {
  margin: 0;
  font: 700 22px/1.1 Georgia, "Times New Roman", serif;
  letter-spacing: -0.2px;
}
.brand-sub {
  margin: 3px 0 0;
  font-size: 12.8px;
  color: #CBD5E1;
}
.status-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  background: rgba(255,255,255,0.10);
  border: 1px solid rgba(255,255,255,0.20);
  color: #F1F5F9;
}
.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #F59E0B;
  box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.25);
}
.status-pill.live .status-dot {
  background: #34D399;
  box-shadow: 0 0 0 3px rgba(52, 211, 153, 0.25);
}
.status-pill.offline .status-dot {
  background: #94A3B8;
  box-shadow: 0 0 0 3px rgba(148, 163, 184, 0.25);
}

.context-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding-top: 12px;
  border-top: 1px solid rgba(255,255,255,0.12);
}
.debate-picker-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 240px;
}
.debate-picker-wrap label {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.7px;
  color: #CBD5E1;
  font-weight: 700;
  white-space: nowrap;
}
.debate-picker {
  flex: 1;
  max-width: 560px;
  background: rgba(15, 23, 42, 0.35);
  color: #F8FAFC;
  border: 1px solid rgba(255,255,255,0.22);
  border-radius: 8px;
  padding: 7px 11px;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.debate-picker option { color: var(--ink); background: #fff; }
.badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.45px;
  text-transform: uppercase;
  padding: 3px 9px;
  border-radius: 999px;
  white-space: nowrap;
}
.badge-sim { background: #BC522B; color: #fff; }
.badge-live { background: #1D6B5A; color: #fff; }
.badge-soft { background: var(--slate-bg); color: var(--ink-soft); }
.badge-teal { background: var(--teal-bg); color: var(--teal); }
.badge-amber { background: var(--amber-bg); color: var(--amber); }

/* ---------- Buttons ---------- */
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: 1px solid var(--line-strong);
  background: var(--surface);
  color: var(--ink);
  padding: 7px 13px;
  border-radius: 8px;
  font: 600 13px/1.2 inherit;
  cursor: pointer;
  transition: all 0.14s ease;
  text-decoration: none;
  white-space: nowrap;
}
.btn:hover { background: var(--surface-alt); border-color: #B4AE9D; }
.btn:disabled { opacity: 0.55; cursor: not-allowed; }
.btn-primary {
  background: var(--navy);
  color: #fff;
  border-color: var(--navy);
}
.btn-primary:hover { background: var(--navy-2); border-color: var(--navy-2); }
.btn-hero {
  background: #F8FAFC;
  color: var(--navy);
  border-color: #F8FAFC;
}
.btn-hero:hover { background: #E2E8F0; border-color: #E2E8F0; }
.btn-hero-ghost {
  background: rgba(255,255,255,0.10);
  color: #F8FAFC;
  border-color: rgba(255,255,255,0.26);
}
.btn-hero-ghost:hover { background: rgba(255,255,255,0.18); }
.btn-teal { background: var(--teal); color: #fff; border-color: var(--teal); }
.btn-teal:hover { background: #175749; border-color: #175749; }
.btn-danger { color: var(--red); border-color: #FCA5A5; background: #FFF5F5; }
.btn-danger:hover { background: var(--red-bg); }
.btn-sm { padding: 5px 10px; font-size: 12px; }

/* ---------- Primary Modes & Council Navigation ---------- */
nav.mode-switch {
  position: sticky;
  top: 0;
  z-index: 21;
  background: rgba(255,255,255,0.97);
  border-bottom: 1px solid var(--line);
  backdrop-filter: blur(8px);
}
nav.mode-switch .inner {
  max-width: 1200px;
  margin: 0 auto;
  padding: 8px 24px;
  display: flex;
  gap: 8px;
}
nav.mode-switch button {
  border: 1px solid var(--line-strong);
  background: var(--surface-alt);
  color: var(--ink-soft);
  padding: 9px 16px;
  border-radius: 9px;
  font-family: inherit;
  font-size: 13px;
  font-weight: 700;
  line-height: 1.2;
  cursor: pointer;
}
nav.mode-switch button.active {
  background: var(--navy);
  border-color: var(--navy);
  color: #fff;
}
nav.tabs {
  position: sticky;
  top: 50px;
  z-index: 20;
  background: rgba(245, 244, 239, 0.94);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--line);
}
nav.tabs .inner {
  max-width: 1200px;
  margin: 0 auto;
  padding: 8px 24px;
  display: flex;
  gap: 4px;
  overflow-x: auto;
}
nav.tabs button {
  background: transparent;
  border: 0;
  color: var(--muted);
  font: 600 13.5px/1 inherit;
  padding: 9px 14px;
  border-radius: 8px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.14s ease;
}
nav.tabs button:hover { background: #E9E6DC; color: var(--ink); }
nav.tabs button.active { background: var(--navy); color: #fff; box-shadow: var(--shadow-sm); }

/* ---------- Main Layout ---------- */
main {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px 24px 68px;
}
section.tab { display: none; animation: fadeIn 0.18s ease; }
section.tab.active { display: block; }
@keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }

.section-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
h2 {
  margin: 0;
  font: 700 24px/1.2 Georgia, "Times New Roman", serif;
  color: var(--navy);
  letter-spacing: -0.2px;
}
h3 { margin: 0; font-size: 16px; color: var(--navy); }
h4 {
  margin: 16px 0 8px;
  font-size: 11.5px;
  text-transform: uppercase;
  letter-spacing: 0.7px;
  color: var(--muted);
}
.muted { color: var(--muted); font-size: 13.3px; }
.eyebrow {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.75px;
  color: var(--rust);
  margin-bottom: 5px;
}

.card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 20px 22px;
  margin-bottom: 16px;
  box-shadow: var(--shadow-sm);
}
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
.btn-wide { width: 100%; min-height: 44px; }
.chat-thread {
  display: grid;
  gap: 10px;
  max-height: 360px;
  overflow-y: auto;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--surface-alt);
}
.chat-message {
  max-width: 92%;
  padding: 10px 12px;
  border-radius: 10px;
  background: #fff;
  border: 1px solid var(--line);
  overflow-wrap: anywhere;
}
.chat-message.user { justify-self: end; background: #EAF2FB; }
.chat-message p { margin: 3px 0 0; white-space: pre-wrap; }

/* ---------- Overview ---------- */
.verdict-banner {
  display: grid;
  grid-template-columns: 1.45fr 1fr;
  gap: 22px;
  align-items: center;
  border-left: 5px solid var(--navy);
}
.question-text {
  font: 600 20px/1.38 Georgia, "Times New Roman", serif;
  color: var(--navy);
  margin: 0;
}
.verdict-box {
  background: var(--teal-bg);
  border: 1px solid #B7E2D4;
  border-radius: 12px;
  padding: 16px 18px;
}
.verdict-title {
  font: 700 18.5px/1.28 Georgia, "Times New Roman", serif;
  color: var(--teal);
  margin: 4px 0 6px;
}
.kpis {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin-bottom: 16px;
}
.kpi {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 15px 17px;
  box-shadow: var(--shadow-sm);
}
.kpi .val {
  font: 700 24px/1.1 Georgia, "Times New Roman", serif;
  color: var(--navy);
  font-variant-numeric: tabular-nums;
}
.kpi .lbl {
  font-size: 11.2px;
  text-transform: uppercase;
  letter-spacing: 0.6px;
  color: var(--muted);
  margin-top: 5px;
  font-weight: 600;
}
.kpi .hint { font-size: 12px; color: var(--muted); margin-top: 3px; }

.callout {
  background: #FFF9EE;
  border: 1px solid #F6D8A8;
  border-left: 4px solid var(--rust);
  border-radius: 10px;
  padding: 12px 16px;
  font-size: 13.4px;
  margin-bottom: 16px;
  color: #451A03;
}
.callout.info {
  background: #F0F6FC;
  border-color: #BFDBFE;
  border-left-color: var(--navy);
  color: #1E3A5F;
}

.score-row {
  display: grid;
  grid-template-columns: minmax(120px, 190px) 1fr 44px;
  gap: 10px;
  align-items: center;
  font-size: 13.2px;
  margin: 8px 0;
}
.score-bar {
  height: 9px;
  background: #ECEAE2;
  border-radius: 99px;
  overflow: hidden;
}
.score-bar i {
  display: block;
  height: 100%;
  background: var(--teal);
  border-radius: 99px;
  transition: width 0.35s ease;
}
.score-bar.alt i { background: var(--rust); }

/* ---------- Debate Transcript ---------- */
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px 14px;
  margin-bottom: 18px;
}
.pill-group { display: flex; flex-wrap: wrap; gap: 5px; }
.filter-pill {
  border: 1px solid var(--line-strong);
  background: var(--surface-alt);
  color: var(--ink-soft);
  padding: 5px 11px;
  border-radius: 999px;
  font: 600 12.2px/1.2 inherit;
  cursor: pointer;
}
.filter-pill:hover { background: #EAE6DC; }
.filter-pill.active { background: var(--navy); color: #fff; border-color: var(--navy); }
.toolbar select, .toolbar input[type="search"] {
  border: 1px solid var(--line-strong);
  background: var(--surface);
  color: var(--ink);
  border-radius: 8px;
  padding: 6px 10px;
  font: inherit;
  font-size: 12.8px;
}
.toolbar input[type="search"] { min-width: 190px; margin-left: auto; }

.round-block { margin: 22px 0 8px; }
.round-head {
  display: flex;
  align-items: center;
  gap: 10px;
  border-bottom: 2px solid var(--navy);
  padding-bottom: 7px;
  margin-bottom: 12px;
}
.round-tag {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.7px;
  color: #fff;
  background: var(--rust);
  padding: 2px 8px;
  border-radius: 5px;
}
.round-phase {
  margin-left: auto;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--muted);
  text-transform: uppercase;
  letter-spacing: 0.6px;
}
.turns-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
}
.turn-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 15px 17px;
  box-shadow: var(--shadow-sm);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.turn-card.is-devil { border-left: 3.5px solid var(--rust); }
.turn-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  flex-wrap: wrap;
}
.agent-title { font-weight: 700; color: var(--navy); font-size: 14px; }
.reply-badge {
  display: inline-block;
  font-size: 11.5px;
  color: var(--muted);
  margin-top: 2px;
}
.turn-meta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.pos-chip {
  font-size: 11.2px;
  font-weight: 700;
  padding: 2px 9px;
  border-radius: 999px;
}
.pos-primary { background: var(--teal-bg); color: var(--teal); }
.pos-alt { background: var(--rust-bg); color: var(--rust); }
.pos-neutral { background: var(--slate-bg); color: var(--ink-soft); }
.conf-wrap {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--ink-soft);
}
.conf-bar {
  width: 56px;
  height: 6px;
  background: #E8E5DC;
  border-radius: 99px;
  overflow: hidden;
}
.conf-bar i { display: block; height: 100%; background: var(--navy); }
.turn-statement { margin: 0; font-size: 14px; color: var(--ink); line-height: 1.56; }
.claims-list {
  margin: 4px 0 0;
  padding: 9px 11px;
  list-style: none;
  background: var(--surface-alt);
  border: 1px solid #ECE9E0;
  border-radius: 9px;
  display: grid;
  gap: 6px;
}
.claims-list li { font-size: 12.8px; line-height: 1.45; }
.ev-tag {
  display: inline-block;
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.45px;
  padding: 1px 6px;
  border-radius: 4px;
  margin-right: 5px;
}
.ev-assumption { background: var(--amber-bg); color: var(--amber); }
.ev-verified { background: var(--teal-bg); color: var(--teal); }
.ev-unsupported { background: var(--red-bg); color: var(--red); }
.stance-tag {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.4px;
  padding: 1px 5px;
  border-radius: 4px;
  margin-right: 5px;
}
.stance-supports { background: #E6F4F0; color: var(--teal); }
.stance-attacks { background: #FDECE6; color: var(--rust); }

.jury-grid { display: grid; grid-template-columns: 1.45fr 1fr; gap: 22px; }
.jury-side {
  background: var(--surface-alt);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 16px 18px;
}
.jury-side ul, .jury-main ol { margin: 6px 0 10px; padding-left: 19px; font-size: 13.6px; }
.jury-side li, .jury-main li { margin-bottom: 5px; }
.verdict-headline { font: 700 21px/1.3 Georgia, "Times New Roman", serif; color: var(--navy); margin: 4px 0 8px; }

/* ---------- Interactive Graph ---------- */
.graph-shell {
  display: grid;
  grid-template-columns: 1fr 310px;
  gap: 16px;
  align-items: start;
}
.graph-canvas {
  background: #FFFFFF;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px;
  overflow-x: auto;
}
.graph-canvas svg { width: 100%; height: auto; display: block; min-width: 680px; }
.graph-node { cursor: pointer; transition: opacity 0.16s ease; }
.graph-edge { transition: opacity 0.16s ease, stroke-width 0.16s ease; }
.dimmed { opacity: 0.14 !important; }
.inspector {
  background: var(--surface-alt);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 16px;
  min-height: 220px;
}
.legend-row { display: flex; flex-wrap: wrap; gap: 14px; font-size: 12.4px; color: var(--ink-soft); margin-top: 10px; }
.legend-item { display: inline-flex; align-items: center; gap: 6px; }
.legend-line { width: 22px; height: 0; border-top: 2.5px solid var(--teal); display: inline-block; }
.legend-line.attacks { border-top-style: dashed; border-top-color: var(--rust); }
.legend-line.concedes { border-top-style: dotted; border-top-color: var(--navy); }

/* ---------- Charts & Figures ---------- */
.svg-chart { width: 100%; height: auto; display: block; }
figure { margin: 0; }
figure img { width: 100%; height: auto; display: block; border-radius: 10px; border: 1px solid var(--line); }
figcaption { font-size: 12.6px; color: var(--muted); margin-top: 8px; }

/* ---------- Lab Controls ---------- */
.lab-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: flex-end;
}
.field { display: flex; flex-direction: column; gap: 4px; }
.field label {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.6px;
  color: var(--muted);
}
.field input[type="number"],
.field input[type="text"],
.field select,
.field textarea {
  border: 1px solid var(--line-strong);
  background: var(--surface);
  color: var(--ink);
  border-radius: 8px;
  padding: 7px 11px;
  font: inherit;
  font-size: 13.5px;
}
.field textarea { resize: vertical; min-height: 68px; }
.field input[type="range"] { width: 170px; accent-color: var(--navy); }

/* ---------- Tables ---------- */
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13.2px; }
th {
  text-align: left;
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.55px;
  color: var(--muted);
  border-bottom: 1px solid var(--line-strong);
  padding: 9px 10px;
  white-space: nowrap;
}
td {
  padding: 9px 10px;
  border-bottom: 1px solid #EFECE4;
  font-variant-numeric: tabular-nums;
  vertical-align: middle;
}
tr.hl td { background: #EEF7F4; font-weight: 600; }
.tag-sig { background: var(--teal-bg); color: var(--teal); padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; }
.tag-ns { background: var(--slate-bg); color: var(--ink-soft); padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; }

code { background: #EFEDE5; padding: 1px 5px; border-radius: 4px; font-size: 12.4px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
pre {
  background: #0F172A;
  color: #E2E8F0;
  padding: 15px 17px;
  border-radius: 10px;
  overflow-x: auto;
  font-size: 12.3px;
  line-height: 1.55;
  margin: 8px 0;
}
ul.clean-list { margin: 8px 0; padding-left: 19px; }
ul.clean-list li { margin-bottom: 7px; }
.delta-pos { color: var(--teal); font-weight: 700; }
.delta-neg { color: var(--rust); font-weight: 700; }
.empty-state {
  text-align: center;
  padding: 36px 20px;
  color: var(--muted);
  border: 1px dashed var(--line-strong);
  border-radius: 12px;
  background: var(--surface-alt);
}

/* ---------- Modal ---------- */
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.52);
  backdrop-filter: blur(3px);
  display: none;
  align-items: center;
  justify-content: center;
  padding: 18px;
  z-index: 60;
}
.modal-backdrop.open { display: flex; }
.modal {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 16px;
  width: 100%;
  max-width: 640px;
  max-height: 92vh;
  overflow-y: auto;
  box-shadow: var(--shadow-lg);
}
.modal-head {
  padding: 18px 22px;
  border-bottom: 1px solid var(--line);
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.modal-body { padding: 18px 22px; display: grid; gap: 14px; }
.modal-foot {
  padding: 14px 22px;
  border-top: 1px solid var(--line);
  background: var(--surface-alt);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  border-radius: 0 0 16px 16px;
}
.modal-close {
  border: 0;
  background: transparent;
  font-size: 22px;
  line-height: 1;
  color: var(--muted);
  cursor: pointer;
  padding: 2px 6px;
}
.modal-close:hover { color: var(--ink); }
.code-copy-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  background: #0F172A;
  color: #E2E8F0;
  padding: 10px 12px;
  border-radius: 8px;
  font: 12.2px/1.4 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

/* ---------- Toast ---------- */
.toast-stack {
  position: fixed;
  right: 20px;
  bottom: 20px;
  z-index: 80;
  display: grid;
  gap: 8px;
}
.toast {
  background: #0F172A;
  color: #F8FAFC;
  padding: 10px 15px;
  border-radius: 9px;
  font-size: 13px;
  font-weight: 500;
  box-shadow: var(--shadow-md);
  border-left: 3.5px solid #34D399;
  animation: fadeIn 0.16s ease;
}
.toast.error { border-left-color: #F87171; }
.toast.warn { border-left-color: #FBBF24; }

.auth-gate {
  position: fixed;
  inset: 0;
  z-index: 100;
  display: grid;
  place-items: center;
  padding: 16px;
  background: rgba(15, 23, 42, 0.72);
}
.auth-card {
  width: min(100%, 420px);
  padding: 24px;
  border-radius: var(--radius);
  background: var(--surface);
  box-shadow: var(--shadow-lg);
}
.auth-card h2 { margin: 0 0 6px; }
.auth-card p { margin: 0 0 16px; color: var(--muted); }
.auth-card input { width: 100%; margin: 6px 0 12px; }
.auth-error { min-height: 22px; color: var(--red); }

.spinner {
  width: 14px;
  height: 14px;
  border: 2px solid rgba(255,255,255,0.35);
  border-top-color: #fff;
  border-radius: 50%;
  animation: spin 0.65s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

details summary {
  cursor: pointer;
  font-weight: 600;
  color: var(--navy);
  padding: 4px 0;
}

footer {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 24px 40px;
  color: var(--muted);
  font-size: 12.4px;
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}

@media (max-width: 960px) {
  .graph-shell, .jury-grid, .verdict-banner { grid-template-columns: 1fr; }
  .kpis { grid-template-columns: repeat(2, 1fr); }
  .grid3 { grid-template-columns: 1fr; }
}
@media (max-width: 720px) {
  .turns-grid, .grid2, .kpis { grid-template-columns: 1fr; }
  .topbar-inner, main, nav.mode-switch .inner, nav.tabs .inner, footer { padding-left: 16px; padding-right: 16px; }
  nav.mode-switch .inner { display: grid; grid-template-columns: 1fr 1fr; }
  nav.mode-switch button, nav.tabs button, .btn { min-height: 42px; }
  nav.tabs .inner { gap: 6px; }
  main { padding-top: 16px; }
  .status-actions { width: 100%; }
  .context-bar, .debate-picker-wrap { min-width: 0; width: 100%; }
  .debate-picker { min-width: 0; }
  .chat-message { max-width: 100%; }
  .toast-stack { left: 12px; right: 12px; bottom: 12px; }
  .toolbar input[type="search"] { margin-left: 0; width: 100%; }
}
"""

JS = r"""
(() => {
  const INIT = window.__INITIAL_DATA__;
  const IS_HTTP = location.protocol === 'http:' || location.protocol === 'https:';

  const state = {
    currentMode: 'council',
    currentTab: 'overview',
    apiConnected: false,
    health: null,
    debates: [],
    currentDebate: null,
    currentDebateId: null,
    lab: INIT.lab,
    dbSummary: { counts: INIT.counts, debates: [], evaluations_by_condition: [] },
    agents: INIT.agents,
    agentNames: Object.fromEntries(INIT.agents.map(a => [a.slug, a.name])),
    filters: { round: 'all', agent: 'all', evidence: 'all', query: '' },
    graphEdgeFilter: 'all',
    selectedNodeId: null,
    modalProvider: 'auto',
    runningDebate: false,
    liveStatus: null,
    liveLog: [],
    liveParticipants: [],
    builderRunning: false,
    builderResult: null,
    builderTask: '',
    builderBrief: '',
    builderStack: 'html_css_javascript',
    builderAgents: INIT.agents.filter(a => a.active !== false && a.slug !== 'jury').map(a => a.slug),
    builderProvider: 'auto',
    builderSessionId: null,
    builderSessions: [],
    builderFollowup: '',
    runningLab: false,
  };

  const esc = (s) => String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

  const fmtPct = (v) => (Number.isFinite(v) ? (v * 100).toFixed(1) + '%' : '—');
  const fmtNum = (v, d = 2) => (Number.isFinite(v) ? Number(v).toFixed(d) : '—');
  const providerLabels = {
    ollama: 'Ollama (local)',
    openai: 'OpenAI',
    gemini: 'Google Gemini',
    anthropic: 'Anthropic Claude',
    xai: 'xAI Grok',
  };
  function providerChoices() {
    const choices = [];
    if (state.health?.ollama_available) choices.push('ollama');
    Object.entries(state.health?.providers || {}).forEach(([name, status]) => {
      if (status.configured) choices.push(name);
    });
    return Array.from(new Set(choices));
  }
  const shortText = (s, n = 64) => {
    const t = String(s || '');
    return t.length > n ? t.slice(0, n - 1) + '…' : t;
  };

  function toast(msg, kind = 'ok') {
    const stack = document.getElementById('toast-stack');
    const el = document.createElement('div');
    el.className = 'toast' + (kind === 'error' ? ' error' : kind === 'warn' ? ' warn' : '');
    el.textContent = msg;
    stack.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  function setAuthGate(visible, message = '') {
    const gate = document.getElementById('auth-gate');
    if (!gate) return;
    gate.hidden = !visible;
    document.getElementById('auth-error').textContent = message;
    if (visible) document.getElementById('auth-password').focus();
  }

  async function apiFetch(url, opts = {}) {
    const res = await fetch(url, {
      headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
      ...opts,
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        detail = body.detail || detail;
      } catch (_) {}
      if (res.status === 401) setAuthGate(true, detail);
      const error = new Error(detail);
      error.status = res.status;
      throw error;
    }
    const ct = res.headers.get('content-type') || '';
    return ct.includes('application/json') ? res.json() : res.text();
  }

  function primaryAndSecondary(debate) {
    const opts = debate.options && debate.options.length
      ? debate.options
      : Object.keys((debate.jury && debate.jury.scores) || {});
    const rec = debate.jury && debate.jury.recommendation;
    const primary = opts.includes(rec) ? rec : (opts[0] || rec || 'Option A');
    const secondary = opts.find(o => o !== primary) || null;
    return { primary, secondary, options: opts };
  }

  function posClass(pos, primary) {
    if (!pos || pos === 'Undecided') return 'pos-neutral';
    return pos === primary ? 'pos-primary' : 'pos-alt';
  }

  function posShort(pos, primary) {
    if (!pos) return 'Undecided';
    if (pos === 'Undecided') return 'Undecided';
    if (pos === 'Use an existing platform') return 'Platform';
    if (pos === 'Build a custom website') return 'Custom build';
    return shortText(pos, 22);
  }

  function computeOpinionSeries(debate) {
    const { primary, secondary } = primaryAndSecondary(debate);
    const ordered = state.agents.filter(a => a.slug !== 'jury').map(a => a.slug);
    const present = [];
    for (const rnd of debate.rounds || []) {
      for (const t of rnd.turns || []) {
        if (!present.includes(t.agent)) present.push(t.agent);
      }
    }
    const agents = [
      ...ordered.filter(s => present.includes(s)),
      ...present.filter(s => !ordered.includes(s)),
    ];
    const series = {};
    agents.forEach(a => series[a] = []);
    const last = {};
    const support = [];
    const roundLabels = [];

    for (const rnd of debate.rounds || []) {
      roundLabels.push(
        rnd.phase === 'opening' ? 'Opening'
        : rnd.phase === 'final' ? 'Final'
        : `Round ${rnd.round_no}`
      );
      const turnsByAgent = {};
      for (const t of rnd.turns || []) turnsByAgent[t.agent] = t;
      for (const a of agents) {
        if (turnsByAgent[a]) last[a] = turnsByAgent[a];
        const lt = last[a];
        if (!lt) { series[a].push(null); continue; }
        const c = Number(lt.confidence ?? 0.5);
        if (lt.position === primary) series[a].push(c);
        else if (lt.position === 'Undecided' || !lt.position) series[a].push(0.5);
        else series[a].push(1 - c);
      }
      let p = 0, alt = 0, u = 0;
      for (const a of agents) {
        const pos = last[a] && last[a].position;
        if (pos === primary) p++;
        else if (!pos || pos === 'Undecided') u++;
        else alt++;
      }
      support.push({ p, alt, u });
    }
    return { primary, secondary, agents, series, support, roundLabels };
  }

  function debateStats(debate) {
    const rounds = debate.rounds || [];
    let turns = 0, claims = 0, verified = 0, assumed = 0, unsupported = 0, attacks = 0;
    for (const r of rounds) {
      for (const t of r.turns || []) {
        turns++;
        for (const c of t.claims || []) {
          claims++;
          if (c.evidence === 'verified') verified++;
          else if (c.evidence === 'unsupported') unsupported++;
          else assumed++;
          if (c.stance === 'attacks') attacks++;
        }
      }
    }
    const op = computeOpinionSeries(debate);
    const startSup = op.support[0] || { p: 0, alt: 0, u: 0 };
    const endSup = op.support[op.support.length - 1] || { p: 0, alt: 0, u: 0 };
    return { rounds: rounds.length, turns, claims, verified, assumed, unsupported, attacks, startSup, endSup, agentCount: op.agents.length };
  }

  /* ---------- Header & Picker ---------- */
  function renderHeader() {
    const pill = document.getElementById('status-pill');
    const txt = document.getElementById('status-text');
    if (state.apiConnected && state.health) {
      const connected = providerChoices();
      if (connected.length) {
        pill.className = 'status-pill live';
        txt.textContent = `AI ready · ${connected.length} provider${connected.length === 1 ? '' : 's'}`;
        pill.title = connected.map(provider => providerLabels[provider] || provider).join(', ');
      } else {
        pill.className = 'status-pill';
        txt.textContent = 'Server ready · connect an AI provider';
      }
    } else {
      pill.className = 'status-pill offline';
      txt.textContent = 'Static Snapshot · Run server for live API';
    }

    const picker = document.getElementById('debate-picker');
    picker.innerHTML = state.debates.length
      ? state.debates.map(d => {
          const tag = d.simulated ? 'SIM' : (d.model || 'LIVE');
          return `<option value="${esc(d.id)}" ${String(d.id) === String(state.currentDebateId) ? 'selected' : ''}>#${esc(d.id)} [${esc(tag)}] ${esc(shortText(d.question, 74))}</option>`;
        }).join('')
      : '<option value="">No debates yet</option>';
    picker.disabled = state.debates.length === 0;
    document.getElementById('btn-export-top').disabled = !state.currentDebate;
  }

  /* ---------- Overview ---------- */
  function renderOverview() {
    if (!state.currentDebate) {
      document.getElementById('overview-content').innerHTML = `
        <div class="card empty-state" style="padding:32px">
          <h2>No debates yet</h2>
          <p>Start a new debate and your AI team will compare the options and explain its recommendation.</p>
          <button class="btn btn-primary" id="btn-start-first-debate">+ New Debate</button>
        </div>`;
      document.getElementById('btn-start-first-debate').addEventListener('click', openModal);
      return;
    }

    const d = state.currentDebate;
    const j = d.jury || {};
    const stats = debateStats(d);
    const council = state.lab.summary.find(s => s.name === 'council') || state.lab.summary[0];
    const single = state.lab.summary.find(s => s.name === 'single') || state.lab.summary[0];
    const panel = state.lab.summary.find(s => s.name === 'panel') || state.lab.summary[0];
    const noev = state.lab.summary.find(s => s.name === 'council_no_evidence') || state.lab.summary[0];
    const { primary } = primaryAndSecondary(d);

    const scoreEntries = Object.entries(j.scores || {});
    const scoreRows = scoreEntries.map(([k, v]) => {
      const alt = k !== primary ? ' alt' : '';
      return `<div class="score-row"><span>${esc(k)}</span><div class="score-bar${alt}"><i style="width:${Math.max(0, Math.min(100, v * 100)).toFixed(0)}%"></i></div><b>${fmtNum(v, 2)}</b></div>`;
    }).join('') || '<p class="muted">No option scores recorded.</p>';

    const isSim = d.simulated !== false;
    const noticeHtml = isSim
      ? `<div class="callout"><b>Simulated result.</b> No live AI provider was called for this debate.</div>`
      : `<div class="callout info"><b>Live AI debate.</b> Created with ${esc(d.model || 'connected AI providers')} and saved in your debate history. Evidence tags are not independently verified unless a source is attached.</div>`;

    document.getElementById('overview-content').innerHTML = `
      <div class="card verdict-banner">
        <div>
          <div class="eyebrow">Your question</div>
          <h2 class="question-text">${esc(d.question)}</h2>
          ${d.context ? `<p class="muted" style="margin:8px 0 0">${esc(d.context)}</p>` : ''}
          <div style="margin-top:12px; display:flex; gap:8px; flex-wrap:wrap">
            <button class="btn btn-primary btn-sm" data-goto="debate">Read full debate</button>
            <button class="btn btn-sm" data-goto="graph">Explore argument graph</button>
            <button class="btn btn-sm" id="btn-copy-overview">Copy verdict</button>
          </div>
        </div>
        <div class="verdict-box">
          <div class="eyebrow" style="color:var(--teal)">Council recommendation</div>
          <div class="verdict-title">${esc(j.recommendation || 'Undecided')}</div>
          <p class="muted" style="margin:0; font-size:12.8px">${esc(shortText(j.headline || '', 150))}</p>
        </div>
      </div>

      <div class="kpis">
        <div class="kpi">
          <div class="val">${stats.agentCount} + 1</div>
          <div class="lbl">AI teammates</div>
          <div class="hint">${stats.rounds} rounds · ${stats.turns} responses</div>
        </div>
        <div class="kpi">
          <div class="val">${stats.startSup.p}/${stats.agentCount} → ${stats.endSup.p}/${stats.agentCount}</div>
          <div class="lbl">Team support</div>
          <div class="hint">For the recommended option</div>
        </div>
        <div class="kpi">
          <div class="val">${stats.claims}</div>
          <div class="lbl">Points and evidence</div>
          <div class="hint">${stats.verified} verified · ${stats.assumed} assumptions · ${stats.attacks} challenges</div>
        </div>
        <div class="kpi">
          <div class="val">${fmtPct(council.accuracy)}</div>
          <div class="lbl">Lab comparison (simulated)</div>
          <div class="hint">Council ${fmtPct(council.accuracy)} · one AI ${fmtPct(single.accuracy)}</div>
        </div>
      </div>

      ${noticeHtml}

      <div class="grid2">
        <div class="card" style="margin-bottom:0">
          <h3>How the council rated each option</h3>
          <p class="muted" style="margin:4px 0 12px">A higher score means the council found stronger support for that option.</p>
          ${scoreRows}
          ${j.dissent ? `<p class="muted" style="margin:14px 0 0; padding-top:12px; border-top:1px solid var(--line)"><b>Minority caveat:</b> ${esc(j.dissent)}</p>` : ''}
        </div>
        <div class="card" style="margin-bottom:0">
          <h3>Lab comparison <span class="badge badge-soft" style="margin-left:6px">Simulated</span></h3>
          <p class="muted" style="margin:4px 0 10px">Paired runs across ${esc(state.lab.meta.n_items)} synthetic items × ${esc(state.lab.meta.n_runs_per_item)} runs (ρ = ${fmtNum(state.lab.meta.shared_bias_rho, 2)}).</p>
          <ul class="clean-list" style="font-size:13.4px">
            <li><b>Single AI → Panel:</b> ${fmtPct(single.accuracy)} → ${fmtPct(panel.accuracy)} (shared bias limits blind majority voting).</li>
            <li><b>Full AI Council:</b> reaches <b>${fmtPct(council.accuracy)}</b> (+${((council.accuracy - single.accuracy) * 100).toFixed(1)} pp over single AI).</li>
            <li><b>Without evidence check:</b> drops back to <b>${fmtPct(noev.accuracy)}</b> — verification drives accuracy gains.</li>
          </ul>
          <button class="btn btn-sm" data-goto="lab" style="margin-top:8px">Open Interactive Lab →</button>
        </div>
      </div>
    `;

    document.querySelectorAll('#overview-content [data-goto]').forEach(btn => {
      btn.addEventListener('click', () => switchTab(btn.dataset.goto));
    });
    const copyBtn = document.getElementById('btn-copy-overview');
    if (copyBtn) copyBtn.addEventListener('click', copyExecutiveSummary);
  }

  /* ---------- Debate Transcript ---------- */
  function renderDebate() {
    if (!state.currentDebate) {
      document.getElementById('debate-content').innerHTML = '<div class="empty-state">Start a new debate to see what each AI says.</div>';
      return;
    }
    const d = state.currentDebate;
    const { primary } = primaryAndSecondary(d);
    const rounds = d.rounds || [];
    const agentsInDebate = [...new Set(rounds.flatMap(r => (r.turns || []).map(t => t.agent)))];

    const roundPills = [
      `<button class="filter-pill ${state.filters.round === 'all' ? 'active' : ''}" data-round="all">All rounds (${rounds.length})</button>`,
      ...rounds.map(r => `<button class="filter-pill ${String(state.filters.round) === String(r.round_no) ? 'active' : ''}" data-round="${esc(r.round_no)}">R${esc(r.round_no)} · ${esc(shortText(r.label || r.phase, 18))}</button>`)
    ].join('');

    const agentOpts = [`<option value="all">All agents</option>`, ...agentsInDebate.map(slug =>
      `<option value="${esc(slug)}" ${state.filters.agent === slug ? 'selected' : ''}>${esc(state.agentNames[slug] || slug)}</option>`
    )].join('');

    const q = state.filters.query.trim().toLowerCase();
    let visibleTurns = 0;

    const roundsHtml = rounds
      .filter(r => state.filters.round === 'all' || String(r.round_no) === String(state.filters.round))
      .map(r => {
        const turns = (r.turns || []).filter(t => {
          if (state.filters.agent !== 'all' && t.agent !== state.filters.agent) return false;
          if (state.filters.evidence !== 'all') {
            const hasEv = (t.claims || []).some(c => c.evidence === state.filters.evidence);
            if (!hasEv) return false;
          }
          if (q) {
            const blob = [
              state.agentNames[t.agent] || t.agent,
              t.statement || '',
              t.position || '',
              ...(t.claims || []).map(c => `${c.topic} ${c.text}`),
            ].join(' ').toLowerCase();
            if (!blob.includes(q)) return false;
          }
          return true;
        });
        visibleTurns += turns.length;
        if (!turns.length) return '';

        const cards = turns.map(t => {
          const conf = Math.max(0, Math.min(1, Number(t.confidence ?? 0.5)));
          const claims = (t.claims || []).map(c => `
            <li>
              <span class="ev-tag ev-${esc(c.evidence || 'assumption')}">${esc(c.evidence || 'assumption')}</span>
              <span class="stance-tag stance-${esc(c.stance || 'supports')}">${esc(c.stance || 'supports')}</span>
              <strong>${esc(c.topic || 'claim')}:</strong> ${esc(c.text)}
            </li>`).join('');
          const reply = t.replies_to
            ? `<div class="reply-badge">↳ responding to <b>${esc(state.agentNames[t.replies_to] || t.replies_to)}</b></div>`
            : '';
          return `
            <article class="turn-card ${t.agent === 'devils_advocate' ? 'is-devil' : ''}">
              <header class="turn-head">
                <div>
                  <div class="agent-title">${esc(state.agentNames[t.agent] || t.agent)}</div>
                  ${reply}
                </div>
                <div class="turn-meta">
                  <span class="pos-chip ${posClass(t.position, primary)}">${esc(posShort(t.position, primary))}</span>
                  <span class="conf-wrap" title="Self-reported confidence"><span class="conf-bar"><i style="width:${(conf * 100).toFixed(0)}%"></i></span>${conf.toFixed(2)}</span>
                </div>
              </header>
              <p class="turn-statement">${esc(t.statement)}</p>
              ${claims ? `<ul class="claims-list">${claims}</ul>` : ''}
            </article>`;
        }).join('');

        return `
          <div class="round-block">
            <div class="round-head">
              <span class="round-tag">Round ${esc(r.round_no)}</span>
              <h3>${esc(r.label || r.phase)}</h3>
              <span class="round-phase">${esc(r.phase)} · ${turns.length} turn${turns.length === 1 ? '' : 's'}</span>
            </div>
            <div class="turns-grid">${cards}</div>
          </div>`;
      }).join('');

    const j = d.jury || {};
    const listHtml = (arr) => (arr || []).length
      ? `<ul>${arr.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`
      : '<p class="muted">None recorded.</p>';
    const scoresHtml = Object.entries(j.scores || {}).map(([k, v]) => `
      <div class="score-row"><span>${esc(k)}</span><div class="score-bar${k !== primary ? ' alt' : ''}"><i style="width:${Math.max(0, Math.min(100, v * 100)).toFixed(0)}%"></i></div><b>${fmtNum(v, 2)}</b></div>
    `).join('');

    document.getElementById('debate-content').innerHTML = `
      <div class="toolbar">
        <div class="pill-group">${roundPills}</div>
        <select id="filter-agent">${agentOpts}</select>
        <select id="filter-evidence">
          <option value="all" ${state.filters.evidence === 'all' ? 'selected' : ''}>All evidence</option>
          <option value="assumption" ${state.filters.evidence === 'assumption' ? 'selected' : ''}>Assumptions only</option>
          <option value="verified" ${state.filters.evidence === 'verified' ? 'selected' : ''}>Verified only</option>
          <option value="unsupported" ${state.filters.evidence === 'unsupported' ? 'selected' : ''}>Unsupported only</option>
        </select>
        <input type="search" id="filter-query" placeholder="Search turns or claims…" value="${esc(state.filters.query)}">
        ${(state.filters.round !== 'all' || state.filters.agent !== 'all' || state.filters.evidence !== 'all' || q)
          ? '<button class="btn btn-sm" id="filter-reset">Reset</button>' : ''}
      </div>

      ${visibleTurns ? roundsHtml : '<div class="empty-state">No turns match the current filters. Try resetting filters.</div>'}

      <div class="card" style="margin-top:24px; border-top:4px solid var(--teal)">
        <div class="section-head" style="margin-bottom:14px">
          <div>
            <div class="eyebrow" style="color:var(--teal)">Final Verdict · Jury / Chairperson</div>
            <h3 class="verdict-headline">${esc(j.headline || j.recommendation || 'Final Report')}</h3>
          </div>
          <div style="display:flex; gap:8px; flex-wrap:wrap">
            <button class="btn btn-sm" id="btn-copy-jury">Copy summary</button>
            <button class="btn btn-sm" id="btn-export-md">Export .md</button>
            <button class="btn btn-sm" id="btn-export-json">Export .json</button>
          </div>
        </div>
        <div class="jury-grid">
          <div class="jury-main">
            ${j.dissent ? `<p class="muted" style="margin-top:0"><b>Dissent & caveats:</b> ${esc(j.dissent)}</p>` : ''}
            <h4>Key reasoning</h4>
            <ol>${(j.reasoning || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>No reasoning entries recorded.</li>'}</ol>
            <h4>Open questions to verify before deciding</h4>
            ${listHtml(j.open_questions)}
          </div>
          <aside class="jury-side">
            <div class="eyebrow">Option Scores</div>
            ${scoresHtml || '<p class="muted">No scores.</p>'}
            <h4>Advantages</h4>${listHtml(j.advantages)}
            <h4>Disadvantages</h4>${listHtml(j.disadvantages)}
            <h4>Risks & mitigations</h4>${listHtml(j.risks)}
          </aside>
        </div>
      </div>
    `;

    document.querySelectorAll('#debate-content [data-round]').forEach(btn => {
      btn.addEventListener('click', () => { state.filters.round = btn.dataset.round; renderDebate(); });
    });
    document.getElementById('filter-agent').addEventListener('change', (e) => { state.filters.agent = e.target.value; renderDebate(); });
    document.getElementById('filter-evidence').addEventListener('change', (e) => { state.filters.evidence = e.target.value; renderDebate(); });
    document.getElementById('filter-query').addEventListener('input', (e) => {
      state.filters.query = e.target.value;
      const pos = e.target.selectionStart;
      renderDebate();
      const inp = document.getElementById('filter-query');
      if (inp) { inp.focus(); inp.setSelectionRange(pos, pos); }
    });
    const resetBtn = document.getElementById('filter-reset');
    if (resetBtn) resetBtn.addEventListener('click', () => { state.filters = { round: 'all', agent: 'all', evidence: 'all', query: '' }; renderDebate(); });
    document.getElementById('btn-copy-jury').addEventListener('click', copyExecutiveSummary);
    document.getElementById('btn-export-md').addEventListener('click', () => exportDebate('markdown'));
    document.getElementById('btn-export-json').addEventListener('click', () => exportDebate('json'));
  }

  /* ---------- Interactive Argument Graph ---------- */
  function buildGraphLayout(graph) {
    const nodes = graph.nodes || [];
    const ids = new Set(nodes.map(n => n.id));
    const canonical = {
      da: [92, 118], ta: [92, 412],
      fa: [848, 86], ua: [848, 210], se: [848, 334], res: [848, 458],
      c_maint: [365, 86], c_fees: [365, 194], c_plugin: [365, 302], c_flex: [365, 412],
      c_upfront: [588, 86], c_ease: [588, 210], c_patch: [588, 334], c_exit: [588, 458],
    };
    const useCanonical = nodes.length > 0 && nodes.every(n => canonical[n.id]);
    const pos = {};
    if (useCanonical) {
      nodes.forEach(n => { pos[n.id] = canonical[n.id]; });
      return { pos, width: 940, height: 530, useCanonical: true };
    }
    const agents = nodes.filter(n => n.kind === 'agent');
    const claims = nodes.filter(n => n.kind !== 'agent');
    const height = Math.max(440, Math.max(agents.length, Math.ceil(claims.length / 2)) * 78 + 90);
    agents.forEach((n, i) => {
      pos[n.id] = [105, 68 + i * ((height - 130) / Math.max(1, agents.length - 1))];
    });
    const colA = claims.filter((_, i) => i % 2 === 0);
    const colB = claims.filter((_, i) => i % 2 === 1);
    colA.forEach((n, i) => {
      pos[n.id] = [440, 68 + i * ((height - 130) / Math.max(1, colA.length - 1))];
    });
    colB.forEach((n, i) => {
      pos[n.id] = [740, 68 + i * ((height - 130) / Math.max(1, colB.length - 1))];
    });
    return { pos, width: 940, height, useCanonical: false };
  }

  function renderGraph() {
    if (!state.currentDebate) {
      document.getElementById('graph-content').innerHTML = '<div class="empty-state">Start a new debate to explore how the ideas connect.</div>';
      return;
    }
    const graph = state.currentDebate.graph || { nodes: [], edges: [] };
    const nodes = graph.nodes || [];
    const edges = graph.edges || [];
    const nodeMap = Object.fromEntries(nodes.map(n => [n.id, n]));

    const filterBtns = ['all', 'supports', 'attacks', 'concedes'].map(k =>
      `<button class="filter-pill ${state.graphEdgeFilter === k ? 'active' : ''}" data-ef="${k}">${k[0].toUpperCase() + k.slice(1)}</button>`
    ).join('');

    const visibleEdges = edges.filter(e => state.graphEdgeFilter === 'all' || e.kind === state.graphEdgeFilter);
    const layout = buildGraphLayout(graph);
    const selected = state.selectedNodeId && nodeMap[state.selectedNodeId] ? nodeMap[state.selectedNodeId] : null;
    const connected = new Set();
    if (selected) {
      connected.add(selected.id);
      visibleEdges.forEach(e => {
        if (e.from === selected.id || e.to === selected.id) { connected.add(e.from); connected.add(e.to); }
      });
    }

    let svgHtml = '';
    if (!nodes.length) {
      svgHtml = '<div class="empty-state">No structured claims found for this debate.</div>';
    } else {
      const headers = layout.useCanonical ? `
        <text x="92" y="28" text-anchor="middle" font-size="10.5" font-weight="700" fill="#64748B" letter-spacing="0.8">CHALLENGER / DISSENT</text>
        <text x="365" y="28" text-anchor="middle" font-size="10.5" font-weight="700" fill="#64748B" letter-spacing="0.8">RISKS &amp; TRADE-OFFS</text>
        <text x="588" y="28" text-anchor="middle" font-size="10.5" font-weight="700" fill="#64748B" letter-spacing="0.8">PLATFORM &amp; EXIT CLAIMS</text>
        <text x="848" y="28" text-anchor="middle" font-size="10.5" font-weight="700" fill="#64748B" letter-spacing="0.8">SPECIALIST AGENTS</text>
      ` : '';

      const edgesSvg = visibleEdges.map((e, idx) => {
        const p1 = layout.pos[e.from];
        const p2 = layout.pos[e.to];
        if (!p1 || !p2) return '';
        const dir = p2[0] >= p1[0] ? 1 : -1;
        const sx = p1[0] + dir * 70;
        const ex = p2[0] - dir * 82;
        const mx = (sx + ex) / 2;
        let curve = 0;
        if (e.from === 'da' && (e.to === 'c_upfront' || e.to === 'c_ease' || e.to === 'c_patch')) curve = -42;
        else if (e.from === 'da' && e.to === 'c_flex') curve = 26;
        else if (e.kind === 'concedes') curve = 22;
        const cy = (p1[1] + p2[1]) / 2 + curve;
        const color = e.kind === 'attacks' ? '#BC522B' : (e.kind === 'concedes' ? '#142D4C' : '#1D6B5A');
        const dash = e.kind === 'attacks' ? '6 4' : (e.kind === 'concedes' ? '2.5 3.5' : 'none');
        const dim = selected && !(e.from === selected.id || e.to === selected.id) ? ' dimmed' : '';
        const sw = selected && !dim ? 2.6 : 1.75;
        return `<path class="graph-edge${dim}" data-idx="${idx}" d="M ${sx} ${p1[1]} Q ${mx} ${cy} ${ex} ${p2[1]}" fill="none" stroke="${color}" stroke-width="${sw}" stroke-dasharray="${dash}" marker-end="url(#arrow-${esc(e.kind)})" opacity="0.88" />`;
      }).join('');

      const abbr = { da: 'DA', ta: 'TA', fa: 'FA', ua: 'UA', se: 'SE', res: 'RES' };
      const nodesSvg = nodes.map(n => {
        const p = layout.pos[n.id];
        if (!p) return '';
        const dim = selected && !connected.has(n.id) ? ' dimmed' : '';
        const isSel = selected && selected.id === n.id;
        if (n.kind === 'agent') {
          const code = abbr[n.id] || n.label.split(/\s+/).slice(0, 2).map(w => w[0]).join('').toUpperCase();
          return `
            <g class="graph-node${dim}" data-nid="${esc(n.id)}" transform="translate(${p[0]},${p[1]})">
              <rect x="-70" y="-26" width="140" height="52" rx="11" fill="#142D4C" stroke="${isSel ? '#F59E0B' : '#0F233C'}" stroke-width="${isSel ? 3 : 1.2}"/>
              <text y="-4" text-anchor="middle" fill="#FFFFFF" font-size="11.5" font-weight="700">${esc(code)}</text>
              <text y="13" text-anchor="middle" fill="#DCE7F3" font-size="9.6">${esc(shortText(n.label, 21))}</text>
            </g>`;
        }
        const isAtk = n.group === 'attack';
        const isCus = n.group === 'custom';
        const stroke = isSel ? '#142D4C' : (isAtk ? '#BC522B' : (isCus ? '#B7791F' : '#1D6B5A'));
        const fill = isAtk ? '#FFF5F2' : (isCus ? '#FFFBEB' : '#F0FAF7');
        const words = shortText(n.label, 42).split(' ');
        const mid = Math.ceil(words.length / 2);
        const l1 = words.slice(0, mid).join(' ');
        const l2 = words.slice(mid).join(' ');
        return `
          <g class="graph-node${dim}" data-nid="${esc(n.id)}" transform="translate(${p[0]},${p[1]})">
            <rect x="-82" y="-27" width="164" height="54" rx="10" fill="${fill}" stroke="${stroke}" stroke-width="${isSel ? 2.8 : 1.6}"/>
            ${l2
              ? `<text y="-4" text-anchor="middle" fill="#0F172A" font-size="10.2" font-weight="600">${esc(l1)}</text>
                 <text y="11" text-anchor="middle" fill="#0F172A" font-size="10.2" font-weight="600">${esc(l2)}</text>`
              : `<text y="4" text-anchor="middle" fill="#0F172A" font-size="10.2" font-weight="600">${esc(l1)}</text>`}
          </g>`;
      }).join('');

      svgHtml = `
        <svg viewBox="0 0 ${layout.width} ${layout.height}" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <marker id="arrow-supports" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#1D6B5A"/></marker>
            <marker id="arrow-attacks" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#BC522B"/></marker>
            <marker id="arrow-concedes" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#142D4C"/></marker>
          </defs>
          ${headers}
          <g>${edgesSvg}</g>
          <g>${nodesSvg}</g>
        </svg>`;
    }

    let inspectorHtml = '';
    if (selected) {
      const rel = visibleEdges.filter(e => e.from === selected.id || e.to === selected.id);
      const relItems = rel.map(e => {
        const other = e.from === selected.id ? nodeMap[e.to] : nodeMap[e.from];
        const arrow = e.from === selected.id ? `→ ${e.kind}` : `← ${e.kind} by`;
        return `<li><span class="stance-tag stance-${e.kind === 'attacks' ? 'attacks' : 'supports'}">${esc(arrow)}</span> ${esc(other ? other.label : '')}</li>`;
      }).join('');
      inspectorHtml = `
        <div class="eyebrow">${esc(selected.kind === 'agent' ? 'Council Agent' : 'Claim Node')}</div>
        <h3 style="margin-bottom:8px">${esc(selected.label)}</h3>
        ${selected.evidence ? `<span class="ev-tag ev-${esc(selected.evidence)}">${esc(selected.evidence)}</span>` : ''}
        ${selected.topic ? `<span class="badge badge-soft">${esc(selected.topic)}</span>` : ''}
        <h4>Connections (${rel.length})</h4>
        <ul class="clean-list" style="font-size:12.8px">${relItems || '<li>No visible connections under this filter.</li>'}</ul>
        <button class="btn btn-sm" id="btn-clear-node" style="margin-top:8px">Clear selection</button>
      `;
    } else {
      inspectorHtml = `
        <div class="eyebrow">Node Inspector</div>
        <h3 style="margin-bottom:6px">Click any node</h3>
        <p class="muted" style="margin:0">Select an agent or claim card in the graph to highlight its neighborhood and inspect supporting, attacking, and conceding links.</p>
        <h4>Graph Totals</h4>
        <ul class="clean-list" style="font-size:13px">
          <li><b>${nodes.filter(n => n.kind === 'agent').length}</b> agent nodes</li>
          <li><b>${nodes.filter(n => n.kind !== 'agent').length}</b> claim nodes</li>
          <li><b>${edges.filter(e => e.kind === 'supports').length}</b> support edges</li>
          <li><b>${edges.filter(e => e.kind === 'attacks').length}</b> attack edges</li>
          <li><b>${edges.filter(e => e.kind === 'concedes').length}</b> concession edges</li>
        </ul>
      `;
    }

    document.getElementById('graph-content').innerHTML = `
      <div class="toolbar">
        <div class="pill-group">${filterBtns}</div>
      </div>
      <div class="graph-shell">
        <div class="graph-canvas">
          ${svgHtml}
          <div class="legend-row">
            <span class="legend-item"><i class="legend-line"></i> supports</span>
            <span class="legend-item"><i class="legend-line attacks"></i> attacks</span>
            <span class="legend-item"><i class="legend-line concedes"></i> concedes / adopts</span>
          </div>
        </div>
        <aside class="inspector">${inspectorHtml}</aside>
      </div>
    `;

    document.querySelectorAll('#graph-content [data-ef]').forEach(btn => {
      btn.addEventListener('click', () => { state.graphEdgeFilter = btn.dataset.ef; renderGraph(); });
    });
    document.querySelectorAll('#graph-content .graph-node').forEach(g => {
      g.addEventListener('click', () => {
        const id = g.dataset.nid;
        state.selectedNodeId = state.selectedNodeId === id ? null : id;
        renderGraph();
      });
    });
    const clr = document.getElementById('btn-clear-node');
    if (clr) clr.addEventListener('click', () => { state.selectedNodeId = null; renderGraph(); });
  }

  /* ---------- Interactive Opinion Evolution ---------- */
  function renderOpinion() {
    if (!state.currentDebate) {
      document.getElementById('opinion-content').innerHTML = '<div class="empty-state">Start a new debate to see how the AI team’s views change.</div>';
      return;
    }
    const op = computeOpinionSeries(state.currentDebate);
    const nR = op.roundLabels.length;
    const palette = {
      technology_architect: '#142D4C',
      financial_analyst: '#BC522B',
      security_expert: '#1D6B5A',
      user_advocate: '#6D4AFF',
      researcher: '#B7791F',
      devils_advocate: '#64748B',
    };

    // Line chart SVG
    const W = 620, H = 290, padL = 48, padR = 24, padT = 24, padB = 42;
    const iw = W - padL - padR, ih = H - padT - padB;
    const sx = (i) => padL + (nR <= 1 ? iw / 2 : (i / (nR - 1)) * iw);
    const sy = (v) => padT + (1 - Math.max(0, Math.min(1, v))) * ih;

    const gridY = [0, 0.25, 0.5, 0.75, 1].map(v => `
      <line x1="${padL}" y1="${sy(v)}" x2="${W - padR}" y2="${sy(v)}" stroke="${v === 0.5 ? '#334155' : '#E5E7EB'}" stroke-dasharray="${v === 0.5 ? '4 4' : 'none'}" stroke-width="${v === 0.5 ? 1.1 : 0.9}"/>
      <text x="${padL - 8}" y="${sy(v) + 4}" text-anchor="end" font-size="10.5" fill="#64748B">${v.toFixed(2)}</text>
    `).join('');

    const xTicks = op.roundLabels.map((lbl, i) => `
      <text x="${sx(i)}" y="${H - 16}" text-anchor="middle" font-size="11" fill="#475569" font-weight="600">${esc(lbl)}</text>
    `).join('');

    const linesSvg = op.agents.map(a => {
      const vals = op.series[a];
      const pts = vals.map((v, i) => v === null ? null : [sx(i), sy(v)]).filter(Boolean);
      const color = palette[a] || '#64748B';
      const sw = a === 'technology_architect' ? 3 : 1.9;
      const dPath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(' ');
      const dots = pts.map((p, idx) => `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${a === 'technology_architect' ? 4.8 : 3.8}" fill="${color}" stroke="#fff" stroke-width="1.2"><title>${esc(state.agentNames[a] || a)} · ${esc(op.roundLabels[idx] || '')}: ${fmtNum(vals[idx], 2)}</title></circle>`).join('');
      return `<path d="${dPath}" fill="none" stroke="${color}" stroke-width="${sw}" stroke-linecap="round"/>${dots}`;
    }).join('');

    const legend = op.agents.map(a => `
      <span class="legend-item"><i style="width:14px;height:3px;background:${palette[a] || '#64748B'};display:inline-block;border-radius:2px"></i>${esc(state.agentNames[a] || a)}</span>
    `).join('');

    // Stacked position bars SVG
    const BW = 360, BH = 290, bpL = 38, bpR = 16, bpT = 24, bpB = 42;
    const biw = BW - bpL - bpR, bih = BH - bpT - bpB;
    const maxA = Math.max(1, op.agents.length);
    const barW = Math.min(64, (biw / Math.max(1, nR)) * 0.56);
    const bars = op.support.map((s, i) => {
      const cx = bpL + ((i + 0.5) / Math.max(1, nR)) * biw;
      const hP = (s.p / maxA) * bih;
      const hA = (s.alt / maxA) * bih;
      const hU = (s.u / maxA) * bih;
      const yP = bpT + bih - hP;
      const yA = yP - hA;
      const yU = yA - hU;
      return `
        <rect x="${cx - barW / 2}" y="${yP}" width="${barW}" height="${hP}" fill="#1D6B5A"/>
        <rect x="${cx - barW / 2}" y="${yA}" width="${barW}" height="${hA}" fill="#BC522B"/>
        <rect x="${cx - barW / 2}" y="${yU}" width="${barW}" height="${hU}" fill="#CBD5E1"/>
        <text x="${cx}" y="${Math.max(14, yU - 6)}" text-anchor="middle" font-size="11" font-weight="700" fill="#0F172A">${s.p}/${s.alt}/${s.u}</text>
        <text x="${cx}" y="${BH - 16}" text-anchor="middle" font-size="11" font-weight="600" fill="#475569">${esc(op.roundLabels[i])}</text>
      `;
    }).join('');
    const bGrid = [0, 2, 4, 6].filter(v => v <= maxA).map(v => {
      const y = bpT + bih - (v / maxA) * bih;
      return `<line x1="${bpL}" y1="${y}" x2="${BW - bpR}" y2="${y}" stroke="#E5E7EB"/><text x="${bpL - 8}" y="${y + 4}" text-anchor="end" font-size="10.5" fill="#64748B">${v}</text>`;
    }).join('');

    // Delta table
    const deltaRows = op.agents.map(a => {
      const vals = op.series[a];
      const start = vals[0];
      const end = vals[vals.length - 1];
      const delta = (start !== null && end !== null) ? end - start : 0;
      const dCls = delta > 0.005 ? 'delta-pos' : (delta < -0.005 ? 'delta-neg' : '');
      const cells = vals.map(v => `<td>${v === null ? '—' : fmtNum(v, 2)}</td>`).join('');
      return `<tr><td><b>${esc(state.agentNames[a] || a)}</b></td>${cells}<td class="${dCls}">${delta >= 0 ? '+' : ''}${delta.toFixed(2)}</td></tr>`;
    }).join('');

    document.getElementById('opinion-content').innerHTML = `
      <div class="grid2" style="grid-template-columns: 1.5fr 1fr">
        <div class="card" style="margin-bottom:0">
          <h3>Confidence toward “${esc(shortText(op.primary, 36))}”</h3>
          <p class="muted" style="margin:3px 0 8px">Values above 0.50 favor the recommended option; below 0.50 favor the alternative.</p>
          <svg class="svg-chart" viewBox="0 0 ${W} ${H}">${gridY}${xTicks}${linesSvg}<text x="${W - padR}" y="${sy(0.5) - 6}" text-anchor="end" font-size="9.5" fill="#475569">indifferent</text></svg>
          <div class="legend-row">${legend}</div>
        </div>
        <div class="card" style="margin-bottom:0">
          <h3>Stated Positions by Round</h3>
          <p class="muted" style="margin:3px 0 8px">Primary / Alternative / Undecided agent counts.</p>
          <svg class="svg-chart" viewBox="0 0 ${BW} ${BH}">${bGrid}${bars}</svg>
          <div class="legend-row">
            <span class="legend-item"><i style="width:10px;height:10px;background:#1D6B5A;display:inline-block;border-radius:2px"></i>${esc(shortText(op.primary, 18))}</span>
            <span class="legend-item"><i style="width:10px;height:10px;background:#BC522B;display:inline-block;border-radius:2px"></i>${esc(shortText(op.secondary || 'Alternative', 18))}</span>
            <span class="legend-item"><i style="width:10px;height:10px;background:#CBD5E1;display:inline-block;border-radius:2px"></i>Undecided</span>
          </div>
        </div>
      </div>

      <div class="card" style="margin-top:16px">
        <h3>Round-over-Round Confidence Shift Table</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Agent</th>${op.roundLabels.map(l => `<th>${esc(l)}</th>`).join('')}<th>Net Δ</th></tr></thead>
            <tbody>${deltaRows}</tbody>
          </table>
        </div>
      </div>
    `;
  }

  /* ---------- Evaluation Lab ---------- */
  function renderLab() {
    const lab = state.lab;
    const meta = lab.meta;
    const summary = lab.summary;
    const names = Object.fromEntries(summary.map(s => [s.name, s.label]));
    const council = summary.find(s => s.name === 'council') || summary[0];
    const single = summary.find(s => s.name === 'single') || summary[0];

    // Chart A: Accuracy with Wilson CIs (SVG)
    const AW = 460, AH = 250, apL = 152, apR = 46, apT = 18, apB = 34;
    const aiw = AW - apL - apR, aih = AH - apT - apB;
    const barStep = aih / summary.length;
    const accBars = summary.map((s, i) => {
      const y = apT + i * barStep + barStep * 0.18;
      const bh = barStep * 0.62;
      const color = s.name === 'council' ? '#1D6B5A' : ((s.name === 'single' || s.name === 'panel') ? '#BC522B' : '#64748B');
      const w = (s.accuracy / 0.85) * aiw;
      const xLo = apL + (s.accuracy_lo / 0.85) * aiw;
      const xHi = apL + (Math.min(0.85, s.accuracy_hi) / 0.85) * aiw;
      const yc = y + bh / 2;
      return `
        <text x="${apL - 8}" y="${yc + 4}" text-anchor="end" font-size="10.2" fill="#0F172A" font-weight="${s.name === 'council' ? '700' : '400'}">${esc(shortText(s.label, 22))}</text>
        <rect x="${apL}" y="${y}" width="${Math.max(0, w)}" height="${bh}" rx="3" fill="${color}" opacity="0.93"/>
        <line x1="${xLo}" y1="${yc}" x2="${xHi}" y2="${yc}" stroke="#0F172A" stroke-width="1.3"/>
        <line x1="${xLo}" y1="${yc - 4}" x2="${xLo}" y2="${yc + 4}" stroke="#0F172A" stroke-width="1.3"/>
        <line x1="${xHi}" y1="${yc - 4}" x2="${xHi}" y2="${yc + 4}" stroke="#0F172A" stroke-width="1.3"/>
        <text x="${xHi + 6}" y="${yc + 4}" font-size="10" font-weight="700" fill="#0F172A">${fmtPct(s.accuracy)}</text>
      `;
    }).join('');
    const aGrid = [0, 0.2, 0.4, 0.6, 0.8].map(v => {
      const x = apL + (v / 0.85) * aiw;
      return `<line x1="${x}" y1="${apT}" x2="${x}" y2="${AH - apB}" stroke="#E5E7EB"/><text x="${x}" y="${AH - 14}" text-anchor="middle" font-size="9.5" fill="#64748B">${(v * 100).toFixed(0)}%</text>`;
    }).join('');

    // Chart B: Evidence vs Contradiction (SVG)
    const BW = 430, BH = 250, bpL = 36, bpR = 14, bpT = 18, bpB = 46;
    const biw = BW - bpL - bpR, bih = BH - bpT - bpB;
    const gStep = biw / summary.length;
    const bw = gStep * 0.34;
    const shortX = {
      single: 'Single', panel: 'Panel', council: 'Council',
      council_1round: '1 rnd', council_no_devil: 'No DA', council_no_evidence: 'No Evid.',
    };
    const evBars = summary.map((s, i) => {
      const cx = bpL + (i + 0.5) * gStep;
      const hE = s.evidence_q * bih;
      const hC = (Number.isFinite(s.contradiction_q) ? s.contradiction_q : 0) * bih;
      return `
        <rect x="${cx - bw - 1}" y="${bpT + bih - hE}" width="${bw}" height="${hE}" rx="2" fill="#142D4C"/>
        <rect x="${cx + 1}" y="${bpT + bih - hC}" width="${bw}" height="${hC}" rx="2" fill="#BC522B"/>
        <text x="${cx}" y="${BH - 24}" text-anchor="middle" font-size="9.5" fill="#475569">${esc(shortX[s.name] || s.name)}</text>
      `;
    }).join('');
    const bGrid = [0, 0.25, 0.5, 0.75, 1].map(v => {
      const y = bpT + bih - v * bih;
      return `<line x1="${bpL}" y1="${y}" x2="${BW - bpR}" y2="${y}" stroke="#E5E7EB"/><text x="${bpL - 6}" y="${y + 4}" text-anchor="end" font-size="9.5" fill="#64748B">${v.toFixed(2)}</text>`;
    }).join('');

    const metricRows = summary.map(s => `
      <tr class="${s.name === 'council' ? 'hl' : ''}">
        <td>${esc(s.label)}</td>
        <td><b>${fmtPct(s.accuracy)}</b> <span class="muted">[${fmtPct(s.accuracy_lo)}, ${fmtPct(s.accuracy_hi)}]</span></td>
        <td>${fmtNum(s.evidence_q)}</td>
        <td>${fmtNum(s.contradiction_q)}</td>
        <td>${fmtNum(s.coverage)}</td>
        <td>${fmtNum(s.reasoning_q)}</td>
        <td>${s.calls}</td>
        <td>${Math.round(s.tokens).toLocaleString()}</td>
        <td>${Math.round(s.seconds)} s</td>
      </tr>`).join('');

    const testRows = (lab.tests || []).map(t => {
      const sig = t.p_value < 0.05;
      return `
        <tr>
          <td>Council vs ${esc(names[t.vs] || t.vs)}</td>
          <td>${t.council_wins}</td>
          <td>${t.other_wins}</td>
          <td>${t.p_value < 0.001 ? '&lt; 0.001' : t.p_value.toFixed(3)}</td>
          <td><span class="${sig ? 'tag-sig' : 'tag-ns'}">${sig ? 'significant' : 'not significant'}</span></td>
        </tr>`;
    }).join('');

    document.getElementById('lab-content').innerHTML = `
      <div class="callout"><b>Synthetic simulation.</b> ${meta.n_items} items × ${meta.n_runs_per_item} paired runs = ${meta.n_runs_total_per_condition.toLocaleString()} runs per condition. No LLM is called. Adjust the seed or shared-bias rate (ρ) below to test how correlated errors affect single models vs the council.</div>

      <div class="card">
        <div class="lab-controls">
          <div class="field">
            <label for="lab-seed">Random Seed</label>
            <input type="number" id="lab-seed" value="${esc(meta.seed)}" min="0" max="2147483647" style="width:140px">
          </div>
          <div class="field">
            <label for="lab-rho">Shared-bias rate ρ: <span id="lab-rho-val">${fmtNum(meta.shared_bias_rho, 2)}</span></label>
            <input type="range" id="lab-rho" min="0" max="0.6" step="0.02" value="${esc(meta.shared_bias_rho)}">
          </div>
          <label style="display:flex;align-items:center;gap:6px;font-size:12.8px;color:var(--ink-soft);padding-bottom:7px;cursor:pointer">
            <input type="checkbox" id="lab-persist" ${state.apiConnected ? 'checked' : ''}> Save to SQLite <code>evaluations</code>
          </label>
          <button class="btn btn-primary" id="btn-run-lab" ${(!state.apiConnected || state.runningLab) ? 'disabled' : ''}>
            ${state.runningLab ? '<span class="spinner"></span> Running…' : 'Re-run Simulation'}
          </button>
          ${!state.apiConnected ? '<span class="muted" style="padding-bottom:6px">Start FastAPI server to re-run live.</span>' : ''}
        </div>
      </div>

      <div class="grid2">
        <div class="card" style="margin-bottom:0">
          <h3>A. Decision Accuracy (95% Wilson CI)</h3>
          <svg class="svg-chart" viewBox="0 0 ${AW} ${AH}" style="margin-top:8px">${aGrid}${accBars}</svg>
        </div>
        <div class="card" style="margin-bottom:0">
          <h3>B. Evidence &amp; Contradiction Checks</h3>
          <svg class="svg-chart" viewBox="0 0 ${BW} ${BH}" style="margin-top:8px">${bGrid}${evBars}</svg>
          <div class="legend-row" style="justify-content:center;margin-top:0">
            <span class="legend-item"><i style="width:10px;height:10px;background:#142D4C;display:inline-block;border-radius:2px"></i>Evidence quality</span>
            <span class="legend-item"><i style="width:10px;height:10px;background:#BC522B;display:inline-block;border-radius:2px"></i>Contradiction detection</span>
          </div>
        </div>
      </div>

      <div class="card" style="margin-top:16px">
        <h3>Metrics by Condition</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Condition</th><th>Accuracy [95% CI]</th><th>Evidence</th><th>Contradiction</th><th>Coverage</th><th>Reasoning</th><th>Calls</th><th>Tokens</th><th>Time</th></tr></thead>
            <tbody>${metricRows}</tbody>
          </table>
        </div>
      </div>

      <div class="grid2">
        <div class="card" style="margin-bottom:0">
          <h3>Paired Exact McNemar Tests</h3>
          <p class="muted" style="margin:4px 0 10px">Council-only correct vs comparison-only correct runs.</p>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Comparison</th><th>Council only</th><th>Other only</th><th>p-value</th><th>α = 0.05</th></tr></thead>
              <tbody>${testRows}</tbody>
            </table>
          </div>
        </div>
        <div class="card" style="margin-bottom:0">
          <h3>Reading the Ablations</h3>
          <ul class="clean-list" style="font-size:13.4px">
            <li><b>Evidence check drives accuracy:</b> removing claim verification drops the council back toward single-model performance.</li>
            <li><b>Devil's Advocate raises rigor:</b> accuracy is nearly unchanged, while contradiction detection jumps markedly.</li>
            <li><b>Cost trade-off:</b> full council uses roughly <b>${(council.tokens / single.tokens).toFixed(0)}×</b> the tokens and <b>${(council.seconds / single.seconds).toFixed(0)}×</b> the simulated latency of a single call.</li>
          </ul>
          <details style="margin-top:10px">
            <summary>View static 3-panel matplotlib export</summary>
            ${INIT.images.eval_lab ? `<figure style="margin-top:10px"><img alt="Eval lab chart" src="data:image/png;base64,${INIT.images.eval_lab}"></figure>` : ''}
          </details>
        </div>
      </div>
    `;

    const rhoInp = document.getElementById('lab-rho');
    const rhoVal = document.getElementById('lab-rho-val');
    rhoInp.addEventListener('input', () => { rhoVal.textContent = Number(rhoInp.value).toFixed(2); });

    const runBtn = document.getElementById('btn-run-lab');
    if (runBtn) {
      runBtn.addEventListener('click', async () => {
        const seed = parseInt(document.getElementById('lab-seed').value, 10) || 20261224;
        const shared_bias_rho = parseFloat(rhoInp.value);
        const persist = document.getElementById('lab-persist').checked;
        state.runningLab = true;
        renderLab();
        try {
          const data = await apiFetch('/api/lab/run', {
            method: 'POST',
            body: JSON.stringify({ seed, shared_bias_rho, persist }),
          });
          state.lab = data;
          toast(`Lab updated (seed ${seed}, ρ = ${shared_bias_rho.toFixed(2)})`);
          if (persist) await refreshDbSummary();
        } catch (err) {
          toast(`Lab failed: ${err.message}`, 'error');
        } finally {
          state.runningLab = false;
          renderLab();
          renderOverview();
        }
      });
    }
  }

  /* ---------- Database Explorer ---------- */
  function renderDatabase() {
    const counts = state.dbSummary.counts || INIT.counts;
    const debates = state.dbSummary.debates && state.dbSummary.debates.length
      ? state.dbSummary.debates
      : state.debates;
    const evals = state.dbSummary.evaluations_by_condition || [];

    const countCards = Object.entries(counts).map(([k, v]) => `
      <div class="kpi" style="padding:12px 14px">
        <div class="val" style="font-size:20px">${v}</div>
        <div class="lbl" style="font-family:ui-monospace,Consolas,monospace;text-transform:none;font-size:12px">${esc(k)}</div>
      </div>`).join('');

    const debateRows = debates.map(d => `
      <tr class="${String(d.id) === String(state.currentDebateId) ? 'hl' : ''}">
        <td>#${esc(d.id)}</td>
        <td><b>${esc(shortText(d.question, 62))}</b></td>
        <td><span class="badge ${d.simulated ? 'badge-sim' : 'badge-live'}">${d.simulated ? 'Sim' : 'Ollama'}</span></td>
        <td>${esc(shortText(d.recommendation || '—', 28))}</td>
        <td>${esc(d.rounds_count ?? '—')}</td>
        <td style="white-space:nowrap">
          <button class="btn btn-sm" data-open-debate="${esc(d.id)}">Open</button>
          ${state.apiConnected ? `<button class="btn btn-danger btn-sm" data-del-debate="${esc(d.id)}">Delete</button>` : ''}
        </td>
      </tr>`).join('');

    const evalRows = evals.map(e => `
      <tr>
        <td><code>${esc(e.condition)}</code></td>
        <td>${esc(e.items)}</td>
        <td>${fmtPct(e.accuracy)}</td>
        <td>${fmtNum(e.evidence_q)}</td>
        <td>${fmtNum(e.contradiction_q)}</td>
        <td>${fmtNum(e.coverage)}</td>
        <td>${fmtNum(e.reasoning_q)}</td>
        <td>${Math.round(e.tokens || 0).toLocaleString()}</td>
      </tr>`).join('');

    document.getElementById('db-content').innerHTML = `
      <div class="kpis" style="grid-template-columns:repeat(5,1fr)">${countCards}</div>

      <div class="card">
        <div class="section-head" style="margin-bottom:10px">
          <h3>Stored Debates</h3>
          <button class="btn btn-sm" id="btn-refresh-db" ${state.apiConnected ? '' : 'disabled'}>Refresh</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>ID</th><th>Question</th><th>Source</th><th>Recommendation</th><th>Rounds</th><th>Actions</th></tr></thead>
            <tbody>${debateRows || '<tr><td colspan="6" class="muted">No stored debates.</td></tr>'}</tbody>
          </table>
        </div>
      </div>

      ${evals.length ? `
        <div class="card">
          <h3>Persisted Evaluation Lab Summary (<code>evaluations</code> table)</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Condition</th><th>Items</th><th>Accuracy</th><th>Evidence</th><th>Contradiction</th><th>Coverage</th><th>Reasoning</th><th>Avg Tokens</th></tr></thead>
              <tbody>${evalRows}</tbody>
            </table>
          </div>
        </div>` : ''}

      <div class="card">
        <details>
          <summary>View 10-table SQLite schema excerpt</summary>
          <pre>CREATE TABLE debates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER REFERENCES users(id),
  question TEXT NOT NULL,
  context TEXT NOT NULL DEFAULT '',
  options_json TEXT,
  mode TEXT NOT NULL DEFAULT 'council',
  backend TEXT NOT NULL DEFAULT 'simulation',
  simulated INTEGER NOT NULL DEFAULT 1,
  model TEXT, status TEXT NOT NULL DEFAULT 'completed',
  graph_json TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
-- Plus: users, agents, debate_participants, debate_rounds,
-- messages, arguments, evidence, evaluations, final_reports.</pre>
        </details>
      </div>
    `;

    const refBtn = document.getElementById('btn-refresh-db');
    if (refBtn) refBtn.addEventListener('click', () => refreshDbSummary(true));
    document.querySelectorAll('[data-open-debate]').forEach(btn => {
      btn.addEventListener('click', async () => {
        await loadDebateById(btn.dataset.openDebate);
        switchTab('overview');
      });
    });
    document.querySelectorAll('[data-del-debate]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.dataset.delDebate;
        if (!confirm(`Delete debate #${id} from SQLite?`)) return;
        try {
          await apiFetch(`/api/debates/${id}`, { method: 'DELETE' });
          toast(`Deleted debate #${id}`);
          await refreshAll();
        } catch (err) {
          toast(`Delete failed: ${err.message}`, 'error');
        }
      });
    });
  }

  /* ---------- Actions & API ---------- */
  async function loadDebateById(id) {
    if (!state.apiConnected) return;
    try {
      const rec = await apiFetch(`/api/debates/${id}`);
      state.currentDebate = rec;
      state.currentDebateId = rec.id;
      state.selectedNodeId = null;
      state.filters = { round: 'all', agent: 'all', evidence: 'all', query: '' };
      renderAll();
    } catch (err) {
      toast(`Failed to load debate #${id}: ${err.message}`, 'error');
    }
  }

  async function refreshDbSummary(showToast = false) {
    if (!state.apiConnected) return;
    try {
      state.dbSummary = await apiFetch('/api/db/summary');
      state.debates = state.dbSummary.debates || [];
      renderHeader();
      renderDatabase();
      if (showToast) toast('Database refreshed');
    } catch (err) {
      toast(`DB refresh failed: ${err.message}`, 'error');
    }
  }

  async function refreshAll() {
    if (!IS_HTTP) { renderAll(); return; }
    try {
      const auth = await apiFetch('/api/auth/status');
      if (auth.required && !auth.authenticated) {
        state.health = await apiFetch('/api/health');
        state.apiConnected = true;
        setAuthGate(true);
        renderAll();
        return;
      }
      setAuthGate(false);
      const health = await apiFetch('/api/health');
      state.apiConnected = true;
      state.health = health;
      const [dbSum, lab, agentData, builderData] = await Promise.all([
        apiFetch('/api/db/summary'),
        apiFetch('/api/lab'),
        apiFetch('/api/agents'),
        apiFetch('/api/agent-sessions'),
      ]);
      state.dbSummary = dbSum;
      state.debates = dbSum.debates || [];
      state.lab = lab;
      state.agents = agentData.agents || state.agents;
      state.builderSessions = builderData.sessions || [];
      state.agentNames = Object.fromEntries(state.agents.map(a => [a.slug, a.name]));
      if (state.debates.length) {
        const match = state.debates.find(d => String(d.id) === String(state.currentDebateId)) || state.debates[0];
        state.currentDebateId = match.id;
        state.currentDebate = await apiFetch(`/api/debates/${match.id}`);
      } else {
        state.currentDebate = null;
        state.currentDebateId = null;
      }
    } catch (_) {
      state.apiConnected = false;
    }
    renderAll();
  }

  function buildMarkdownClient(d) {
    const j = d.jury || {};
    const lines = [
      `# AI Council Decision Report`, '',
      `**Question:** ${d.question}`,
      d.context ? `**Context:** ${d.context}` : '',
      `**Recommendation:** ${j.recommendation || 'Undecided'}`, '',
      j.headline || '', '',
      ...(j.reasoning || []).map((x, i) => `${i + 1}. ${x}`),
    ];
    return lines.filter(l => l !== undefined).join('\n');
  }

  async function exportDebate(fmt) {
    if (!state.currentDebate) {
      toast('Start a debate before exporting a report.', 'warn');
      return;
    }
    const id = state.currentDebateId;
    if (state.apiConnected && id) {
      window.location.href = `/api/debates/${id}/export?format=${fmt}`;
      toast(`Exporting ${fmt.toUpperCase()} report…`);
      return;
    }
    const content = fmt === 'json'
      ? JSON.stringify(state.currentDebate, null, 2)
      : buildMarkdownClient(state.currentDebate);
    const blob = new Blob([content], { type: fmt === 'json' ? 'application/json' : 'text/markdown' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `ai-council-debate-${id || 'new'}.${fmt === 'json' ? 'json' : 'md'}`;
    a.click();
    toast(`Downloaded ${fmt.toUpperCase()} snapshot`);
  }

  async function copyExecutiveSummary() {
    const d = state.currentDebate;
    const j = d.jury || {};
    const text = [
      `AI Council Recommendation: ${j.recommendation || 'Undecided'}`,
      `Question: ${d.question}`,
      j.headline ? `Summary: ${j.headline}` : '',
      j.dissent ? `Caveat: ${j.dissent}` : '',
    ].filter(Boolean).join('\n');
    try {
      await navigator.clipboard.writeText(text);
      toast('Verdict summary copied to clipboard');
    } catch (_) {
      toast('Clipboard unavailable in this browser context', 'warn');
    }
  }

  /* ---------- New Debate Modal ---------- */
  function openModal() {
    document.getElementById('modal-backdrop').classList.add('open');
    state.modalProvider = 'auto';
    renderModal();
  }
  function closeModal() {
    document.getElementById('modal-backdrop').classList.remove('open');
  }
  function renderModal() {
    const connectedProviders = providerChoices();
    const providersReady = connectedProviders.length > 0;
    const models = (state.health && state.health.ollama_models) || [];
    const defaultModel = models[0] || (state.health && state.health.ollama_default_model) || 'llama3.2:3b';

    const body = document.getElementById('modal-fields');
    const submitBtn = document.getElementById('modal-submit');
    body.innerHTML = `
        ${providersReady
          ? `<div class="callout info" style="margin:0">Auto uses every connected provider across the selected agents. Your API keys stay on this computer.</div>`
          : `<div class="callout" style="margin:0">No AI provider is connected. Add provider keys to the local <code>.env</code> file or start Ollama, restart the server, then reload.</div>`}
        <div class="field">
          <label for="nd-question">What decision do you need help with?</label>
          <input type="text" id="nd-question" placeholder="Example: Should our team use a hosted platform or build our own?">
        </div>
        <div class="grid2">
          <div class="field">
            <label for="nd-opt-a">Option A</label>
            <input type="text" id="nd-opt-a" value="Option A">
          </div>
          <div class="field">
            <label for="nd-opt-b">Option B</label>
            <input type="text" id="nd-opt-b" value="Option B">
          </div>
        </div>
        <div class="field">
          <label for="nd-context">Useful background <span class="muted">(optional)</span></label>
          <textarea id="nd-context" placeholder="Budget, timeline, people involved, or important limits…"></textarea>
        </div>
        <div class="field">
          <label>AI teammates</label>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
            <span class="muted" id="selected-agent-count">6 of 6 agents selected</span>
            <button type="button" class="btn btn-sm" id="select-all-agents">Select all</button>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:10px">
            ${(state.agents || []).filter(a => a.slug !== 'jury').map(a => `
              <label style="display:flex;align-items:center;gap:6px">
                <input type="checkbox" class="nd-agent" value="${esc(a.slug)}" ${a.active !== false ? 'checked' : ''}>
                ${esc(a.name)}
              </label>`).join('')}
          </div>
        </div>
        <div class="grid2">
          <div class="field">
            <label for="nd-provider">AI providers</label>
            <select id="nd-provider">
              <option value="auto" ${state.modalProvider === 'auto' ? 'selected' : ''}>Auto — use all connected AIs</option>
              ${connectedProviders.map(provider => `<option value="${provider}" ${state.modalProvider === provider ? 'selected' : ''}>${providerLabels[provider] || provider}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label for="nd-rounds">Debate depth</label>
            <select id="nd-rounds">
              <option value="1">Quick · 1 round</option>
              <option value="2" selected>Balanced · 2 rounds</option>
              <option value="3">Deep · 3 rounds</option>
            </select>
          </div>
        </div>
        <div class="field" id="nd-ollama-model-field" style="display:${state.modalProvider === 'ollama' ? 'flex' : 'none'}">
          <label for="nd-model">Local Ollama model</label>
          ${models.length
            ? `<select id="nd-model">${models.map(m => `<option value="${esc(m)}">${esc(m)}</option>`).join('')}</select>`
            : `<input type="text" id="nd-model" value="${esc(defaultModel)}">`}
        </div>
        <div id="live-debate-panel" class="card" style="margin:0;display:${state.runningDebate ? 'block' : 'none'}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px">
            <strong>Live Council Activity</strong>
            <span class="badge badge-teal" id="live-debate-progress-label">${state.liveStatus?.progress || 0}%</span>
          </div>
          <div style="height:7px;border-radius:999px;background:var(--slate-bg);overflow:hidden;margin:10px 0">
            <div id="live-debate-progress-bar" style="height:100%;width:${state.liveStatus?.progress || 0}%;background:var(--teal);transition:width .25s"></div>
          </div>
          <div id="live-debate-participants" style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0">
            ${(state.liveParticipants || []).map(name => `<span class="badge badge-soft">${esc(name)}</span>`).join('')}
          </div>
          <div id="live-debate-log" style="max-height:180px;overflow:auto;font-size:12.5px;line-height:1.45">
            ${(state.liveLog || []).map(line => `<div style="padding:5px 0;border-bottom:1px solid var(--line)">${esc(line)}</div>`).join('')}
          </div>
        </div>`;
      submitBtn.textContent = state.runningDebate ? 'Running council…' : 'Start Live Debate';
      submitBtn.disabled = !state.apiConnected || state.runningDebate || !providersReady;
      const providerSelect = document.getElementById('nd-provider');
      providerSelect.addEventListener('change', () => {
        state.modalProvider = providerSelect.value;
        const ollamaField = document.getElementById('nd-ollama-model-field');
        if (ollamaField) ollamaField.style.display = state.modalProvider === 'ollama' ? 'flex' : 'none';
      });
      const updateSelectedAgentCount = () => {
        const selected = document.querySelectorAll('.nd-agent:checked').length;
        const count = document.getElementById('selected-agent-count');
        if (count) count.textContent = `${selected} of ${(state.agents || []).filter(a => a.slug !== 'jury').length} agents selected`;
      };
      document.querySelectorAll('.nd-agent').forEach(box => box.addEventListener('change', updateSelectedAgentCount));
      const selectAll = document.getElementById('select-all-agents');
      if (selectAll) selectAll.addEventListener('click', () => {
        document.querySelectorAll('.nd-agent').forEach(box => { box.checked = true; });
        updateSelectedAgentCount();
      });
    updateSelectedAgentCount();
  }

  async function submitModal() {
    if (!state.apiConnected || state.runningDebate) return;
    const payload = {
      question: (document.getElementById('nd-question')?.value || '').trim(),
      options: [
        (document.getElementById('nd-opt-a')?.value || '').trim(),
        (document.getElementById('nd-opt-b')?.value || '').trim(),
      ].filter(Boolean),
      context: (document.getElementById('nd-context')?.value || '').trim(),
      rounds: parseInt(document.getElementById('nd-rounds')?.value || '2', 10),
      backend: 'auto',
      provider: document.getElementById('nd-provider')?.value || 'auto',
      agents: Array.from(document.querySelectorAll('.nd-agent:checked')).map(el => el.value),
      model: (document.getElementById('nd-model')?.value || 'llama3.2:3b').trim(),
      ollama_url: (state.health && state.health.ollama_url) || 'http://localhost:11434',
    };

    if (payload.question.length < 5) {
      toast('Enter a decision question (at least 5 characters).', 'warn');
      return;
    }
    if (!payload.agents.length) {
      toast('Select at least one council agent.', 'warn');
      return;
    }

    state.runningDebate = true;
    if (payload.agents) {
      state.liveParticipants = (state.agents || [])
        .filter(a => payload.agents.includes(a.slug))
        .map(a => a.name);
    }
    renderModal();
    let statusTimer = null;
    const runId = payload.run_id || (payload.backend === 'auto'
      ? crypto.randomUUID?.() || `${Date.now()}-${Math.random()}`
      : null);
    if (runId) {
      payload.run_id = runId;
      state.liveStatus = { progress: 0, message: 'Starting independent analysis' };
      state.liveLog = ['Starting independent analysis'];
      statusTimer = window.setInterval(async () => {
        try {
          const status = await apiFetch(`/api/debates/status/${runId}`);
          state.liveStatus = status;
          state.liveLog = status.log || state.liveLog;
          const submitBtn = document.getElementById('modal-submit');
          if (submitBtn) submitBtn.textContent = `${status.message} (${status.progress}%)`;
          const panel = document.getElementById('live-debate-panel');
          if (panel) panel.style.display = 'block';
          const label = document.getElementById('live-debate-progress-label');
          if (label) label.textContent = `${status.progress}%`;
          const bar = document.getElementById('live-debate-progress-bar');
          if (bar) bar.style.width = `${status.progress}%`;
          const log = document.getElementById('live-debate-log');
          if (log) {
            log.innerHTML = (status.log || []).map(line =>
              `<div style="padding:5px 0;border-bottom:1px solid var(--line)">${esc(line)}</div>`
            ).join('');
            log.scrollTop = log.scrollHeight;
          }
          const participantEl = document.getElementById('live-debate-participants');
          if (participantEl && Array.isArray(status.participants)) {
            state.liveParticipants = status.participants;
            participantEl.innerHTML = status.participants
              .map(name => `<span class="badge badge-soft">${esc(name)}</span>`)
              .join('');
          }
        } catch (_) {}
      }, 1000);
    }
    try {
      const res = await apiFetch('/api/debates', { method: 'POST', body: JSON.stringify(payload) });
      state.currentDebate = res.record;
      state.currentDebateId = res.debate_id;
      await refreshDbSummary();
      renderAll();
      closeModal();
      switchTab('debate');
      toast(`Live debate #${res.debate_id} completed!`);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      if (statusTimer) window.clearInterval(statusTimer);
      state.runningDebate = false;
      renderModal();
    }
  }

  /* ---------- Navigation ---------- */
  function switchTab(name) {
    state.currentTab = name;
    if (state.currentMode !== 'council') switchMode('council', false);
    document.querySelectorAll('nav.tabs button').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
    document.querySelectorAll('section.tab').forEach(s => s.classList.toggle('active', s.id === name));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function switchMode(mode, scroll = true) {
    state.currentMode = mode;
    document.querySelectorAll('.mode-switch button').forEach(button => {
      const active = button.dataset.mode === mode;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
    });
    document.getElementById('council-tabs').hidden = mode !== 'council';
    document.querySelectorAll('section.tab').forEach(section => {
      section.classList.toggle('active', mode === 'builder'
        ? section.id === 'builder'
        : section.id === state.currentTab);
    });
    document.querySelectorAll('[data-council-action]').forEach(button => {
      button.hidden = mode !== 'council';
    });
    try {
      localStorage.setItem('ai-council-mode', mode);
    } catch (_) {
      // Private browsing can disable local storage.
    }
    if (scroll) window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function renderAgents() {
    const el = document.getElementById('agents-content');
    if (!el) return;
    const cards = (state.agents || []).map(a => `
      <div class="card" style="margin:0">
        <div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start">
          <div>
            <h3 style="margin:0">${esc(a.name)}</h3>
            <p class="muted" style="margin:4px 0">${esc(a.slug)} · ${esc(a.provider)}${a.model ? ' · ' + esc(a.model) : ''}</p>
          </div>
          <span class="badge ${a.active ? 'badge-teal' : 'badge-soft'}">${a.active ? 'Active' : 'Inactive'}</span>
        </div>
        <p style="min-height:48px">${esc(a.role_prompt || a.prompt || '')}</p>
        <div style="display:flex;gap:8px">
          <button class="btn btn-sm" type="button" data-edit-agent="${a.id}">Edit</button>
          <button class="btn btn-sm" type="button" data-toggle-agent="${a.id}" data-active="${a.active ? '0' : '1'}">${a.active ? 'Deactivate' : 'Activate'}</button>
        </div>
      </div>`).join('');
    el.innerHTML = `
      <div class="section-head">
        <div><h2>Agent Management</h2><p class="muted" style="margin:3px 0 0">Configure specialized council participants and model settings.</p></div>
        <button class="btn btn-primary" type="button" id="btn-add-agent">+ Add Agent</button>
      </div>
      <div class="grid3" style="margin-bottom:16px">${cards}</div>`;
    document.querySelectorAll('[data-toggle-agent]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = Number(btn.dataset.toggleAgent);
        const existing = (state.agents || []).find(a => a.id === id);
        if (!existing) return;
        try {
          const updated = await apiFetch(`/api/agents/${id}`, {
            method: 'PUT',
            body: JSON.stringify({
              slug: existing.slug,
              name: existing.name,
              role_prompt: existing.role_prompt || existing.prompt,
              provider: existing.provider || 'ollama',
              model: existing.model || null,
              active: btn.dataset.active === '1',
            }),
          });
          state.agents = (state.agents || []).map(a => a.id === id ? updated : a);
          renderAgents();
          toast(`${updated.name} ${updated.active ? 'activated' : 'deactivated'}`);
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });
    document.querySelectorAll('[data-edit-agent]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = Number(btn.dataset.editAgent);
        const existing = (state.agents || []).find(a => a.id === id);
        if (!existing) return;
        const name = window.prompt('Agent name', existing.name);
        if (name === null) return;
        const rolePrompt = window.prompt('Role instructions', existing.role_prompt || existing.prompt || '');
        if (rolePrompt === null) return;
        const provider = window.prompt(
          'Provider (ollama, openai, gemini, anthropic, xai)',
          existing.provider || 'ollama'
        );
        if (provider === null) return;
        const model = window.prompt(
          'Model name',
          existing.model || ({
            ollama: 'llama3.2:3b',
            openai: 'gpt-4o-mini',
            gemini: 'gemini-2.0-flash',
            anthropic: 'claude-3-5-sonnet-latest',
            xai: 'grok-3-mini',
          }[provider.trim().toLowerCase()] || '')
        );
        if (model === null) return;
        try {
          const updated = await apiFetch(`/api/agents/${id}`, {
            method: 'PUT',
            body: JSON.stringify({
              slug: existing.slug,
              name: name.trim(),
              role_prompt: rolePrompt.trim(),
              provider: provider.trim().toLowerCase(),
              model: model.trim() || null,
              active: existing.active,
            }),
          });
          state.agents = (state.agents || []).map(a => a.id === id ? updated : a);
          renderAgents();
          toast(`${updated.name} updated`);
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });
    const addBtn = document.getElementById('btn-add-agent');
    if (addBtn) addBtn.addEventListener('click', async () => {
      const name = window.prompt('New agent name');
      if (!name) return;
      const slug = name.toLowerCase().trim().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');
      const rolePrompt = window.prompt('Role instructions');
      if (!rolePrompt) return;
      const provider = window.prompt(
        'Provider (ollama, openai, gemini, anthropic, xai)',
        'ollama'
      );
      if (!provider) return;
      const model = window.prompt('Model name', provider.toLowerCase() === 'ollama' ? 'llama3.2:3b' : '');
      try {
        const created = await apiFetch('/api/agents', {
          method: 'POST',
          body: JSON.stringify({
            slug,
            name: name.trim(),
            role_prompt: rolePrompt.trim(),
            provider: provider.trim().toLowerCase(),
            model: model?.trim() || null,
            active: true,
          }),
        });
        state.agents = [...(state.agents || []), created];
        renderAgents();
        toast(`${created.name} added`);
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  function renderBuilder() {
    const el = document.getElementById('builder-content');
    if (!el) return;
    const result = state.builderResult;
    const files = result?.files || {};
    const selectedAgents = new Set(state.builderAgents);
    const contributions = Object.entries(result?.contributions || {});
    const connectedProviders = providerChoices();
    const hasProviders = connectedProviders.length > 0;
    const listItems = (items) => (Array.isArray(items) ? items : items ? [items] : [])
      .map(item => `<li>${esc(item)}</li>`).join('');
    const conversation = (result?.messages || []).map(message => `
      <div class="chat-message ${message.role === 'user' ? 'user' : 'assistant'}">
        <b>${message.role === 'user' ? 'You' : 'AI Council'}</b>
        <p>${esc(message.text)}</p>
      </div>`).join('');
    el.innerHTML = `
      <div class="section-head">
        <div>
          <h2>Build with your AI team</h2>
          <p class="muted" style="margin:3px 0 0">Start with a request, then keep chatting to refine the files and plan.</p>
        </div>
      </div>
      ${state.apiConnected ? '' : '<div class="callout info">The App Builder needs the running app server to call your AI providers. Start the server, then reload this page to build an app.</div>'}
      ${state.apiConnected && !hasProviders ? '<div class="callout">Connect an AI provider by adding a new key to <code>.env</code> or starting Ollama. Restart the server, then reload this page. Keys are read locally and are never shown in the UI.</div>' : ''}
      ${state.builderSessions.length ? `
        <div class="field" style="max-width:520px;margin-bottom:14px">
          <label for="builder-session-picker">Recent builds</label>
          <select id="builder-session-picker">
            <option value="">Start a new build</option>
            ${state.builderSessions.map(session => `<option value="${session.id}" ${String(session.id) === String(state.builderSessionId) ? 'selected' : ''}>${esc(shortText(session.task, 72))}</option>`).join('')}
          </select>
        </div>` : ''}
      <div class="grid2">
        <div class="card" style="margin:0">
          <div class="field">
            <label for="build-task">What should your app do?</label>
            <textarea id="build-task" style="min-height:120px" placeholder="Example: A simple budget tracker where I can add expenses and see monthly totals...">${esc(state.builderTask)}</textarea>
          </div>
          <div class="field">
            <label for="build-brief">Extra details <span class="muted">(optional)</span></label>
            <textarea id="build-brief" style="min-height:82px" placeholder="Who will use it? Any design preferences or features to avoid?">${esc(state.builderBrief)}</textarea>
          </div>
          <div class="grid2">
            <div class="field">
              <label for="build-stack">Technology</label>
              <select id="build-stack">
                <option value="html_css_javascript" ${state.builderStack === 'html_css_javascript' ? 'selected' : ''}>HTML, CSS and JavaScript</option>
                <option value="python_fastapi" ${state.builderStack === 'python_fastapi' ? 'selected' : ''}>Python and FastAPI</option>
                <option value="react_fastapi" ${state.builderStack === 'react_fastapi' ? 'selected' : ''}>React and FastAPI</option>
                <option value="node_express" ${state.builderStack === 'node_express' ? 'selected' : ''}>Node.js and Express</option>
              </select>
            </div>
            <div class="field">
              <label for="build-provider">AI providers</label>
              <select id="build-provider">
                <option value="auto" ${state.builderProvider === 'auto' ? 'selected' : ''}>Auto — use all connected AIs</option>
                ${connectedProviders.map(provider => `<option value="${provider}" ${state.builderProvider === provider ? 'selected' : ''}>${providerLabels[provider] || provider}</option>`).join('')}
              </select>
            </div>
          </div>
          <p class="muted" style="margin:0 0 14px">Auto shares work across every configured API and local model. ${connectedProviders.map(p => providerLabels[p]).join(' · ') || 'No providers connected yet.'}</p>
          <div class="field">
            <label>AI teammates <span class="muted">(${selectedAgents.size} selected)</span></label>
            <div style="display:grid;gap:8px">
              ${(state.agents || []).filter(a => a.slug !== 'jury').map(a => `
                <label style="display:flex;align-items:flex-start;gap:9px;padding:9px 10px;border:1px solid var(--line);border-radius:8px;cursor:pointer">
                  <input type="checkbox" class="build-agent" value="${esc(a.slug)}" ${a.active !== false && selectedAgents.has(a.slug) ? 'checked' : ''} ${a.active === false ? 'disabled' : ''}>
                  <span><b>${esc(a.name)}</b><br><span class="muted">${a.active === false ? 'Inactive — enable under Manage AI team' : `${providerLabels[a.provider] || a.provider || 'Ollama'}${a.model ? ` · ${esc(a.model)}` : ''}`}</span></span>
                </label>`).join('')}
            </div>
          </div>
          <button class="btn btn-primary btn-wide" type="button" id="btn-run-builder" ${state.builderRunning || !state.apiConnected || !hasProviders ? 'disabled' : ''}>
            ${state.builderRunning ? 'Your AI team is working…' : 'Create app draft'}
          </button>
          <p class="muted" style="margin:8px 0 0">Each AI shares advice. The Jury combines it into files you can review and download.</p>
        </div>
        <div class="card" style="margin:0">
          <h3>${result ? 'Your coding chat' : 'Your app draft'}</h3>
          ${result ? `
            <p>${esc(result.summary || 'Your AI team finished its proposals.')}</p>
            ${result.providers_used?.length ? `<p class="muted">Models used: ${result.providers_used.map(p => esc(providerLabels[p] || p)).join(' · ')}</p>` : ''}
            <div class="chat-thread">${conversation}</div>
            <div class="field" style="margin-top:14px">
              <label for="builder-followup">Ask for a change or ask a question</label>
              <textarea id="builder-followup" style="min-height:84px" placeholder="For example: Add a dark mode and make the buttons easier to tap on a phone...">${esc(state.builderFollowup)}</textarea>
              <button class="btn btn-primary" type="button" id="btn-send-builder-message" ${state.builderRunning ? 'disabled' : ''}>${state.builderRunning ? 'Working…' : 'Send message'}</button>
            </div>
            ${result.plan?.length ? `<h4>Suggested plan</h4><ol>${listItems(result.plan)}</ol>` : ''}
            ${result.next_steps?.length ? `<h4>Next steps</h4><ul>${listItems(result.next_steps)}</ul>` : ''}
            ${result.assumptions?.length ? `<h4>Assumptions</h4><ul>${listItems(result.assumptions)}</ul>` : ''}
            ${result.tests?.length ? `<h4>Checks to run</h4><ul>${listItems(result.tests)}</ul>` : ''}
            ${result.risks?.length ? `<h4>Things to review</h4><ul>${listItems(result.risks)}</ul>` : ''}
            ${Object.keys(files).length ? `<h4>Generated files</h4>
              ${Object.entries(files).map(([path, content]) => `
                <details style="margin:8px 0;border:1px solid var(--line);border-radius:8px;padding:10px">
                  <summary><code>${esc(path)}</code></summary>
                  <div style="display:flex;gap:8px;margin:10px 0">
                    <button type="button" class="btn btn-sm" data-copy-build-file="${esc(path)}">Copy code</button>
                    <button type="button" class="btn btn-sm" data-download-build-file="${esc(path)}">Download file</button>
                  </div>
                  <pre>${esc(content)}</pre>
                </details>`).join('')}
              <button type="button" class="btn btn-primary" id="btn-save-build-files" ${state.builderRunning ? 'disabled' : ''}>Save a project copy to this computer</button>
              <p class="muted">Saves into a new versioned folder under <code>generated_apps</code>; it won't overwrite your existing app files.</p>
              ${(result.saved_copies || []).length ? `<h4>Saved copies</h4><ul>${result.saved_copies.map(copy => `<li><code>${esc(copy.path)}</code> · ${esc(copy.file_count)} files</li>`).join('')}</ul>` : ''}
            ` : '<p class="muted">No files were generated. Review agent advice below or try describing the requested files more specifically.</p>'}
            ${contributions.length ? `<h4>Advice from each agent</h4>
              ${contributions.map(([slug, advice]) => {
                const agent = (state.agents || []).find(a => a.slug === slug);
                const assigned = result.provider_assignments?.[slug] || {};
                return `<details style="margin:8px 0;border:1px solid var(--line);border-radius:8px;padding:10px">
                  <summary><b>${esc(agent?.name || slug)}</b> · ${esc(providerLabels[assigned.provider] || assigned.provider || 'AI agent')}${assigned.model ? ` / ${esc(assigned.model)}` : ''}${advice.error ? ' · Could not respond' : ''}</summary>
                  ${advice.error ? `<p class="callout" style="margin:10px 0 0">${esc(advice.error)}</p>` : `
                    ${advice.plan?.length ? `<h4>Advice and plan</h4><ul>${listItems(advice.plan)}</ul>` : ''}
                    ${advice.risks?.length ? `<h4>Risks</h4><ul>${listItems(advice.risks)}</ul>` : ''}
                    ${advice.assumptions?.length ? `<h4>Assumptions</h4><ul>${listItems(advice.assumptions)}</ul>` : ''}
                    ${advice.tests?.length ? `<h4>Suggested checks</h4><ul>${listItems(advice.tests)}</ul>` : ''}
                  `}
                </details>`;
              }).join('')}` : ''}
          ` : `<p class="muted">Describe your app and select Create app draft to start a coding chat with your AI team.</p>`}
        </div>
      </div>`;
    document.querySelectorAll('.build-agent').forEach(box => box.addEventListener('change', () => {
      state.builderAgents = Array.from(document.querySelectorAll('.build-agent:checked')).map(item => item.value);
      renderBuilder();
    }));
    const taskInput = document.getElementById('build-task');
    const briefInput = document.getElementById('build-brief');
    const stackInput = document.getElementById('build-stack');
    const providerInput = document.getElementById('build-provider');
    taskInput.addEventListener('input', () => { state.builderTask = taskInput.value; });
    briefInput.addEventListener('input', () => { state.builderBrief = briefInput.value; });
    stackInput.addEventListener('change', () => { state.builderStack = stackInput.value; });
    providerInput.addEventListener('change', () => { state.builderProvider = providerInput.value; });
    document.querySelectorAll('[data-copy-build-file]').forEach(button => button.addEventListener('click', async () => {
      const content = files[button.dataset.copyBuildFile];
      try {
        await navigator.clipboard.writeText(content);
        toast(`Copied ${button.dataset.copyBuildFile}`);
      } catch (err) {
        toast(`Could not copy code: ${err.message}`, 'error');
      }
    }));
    document.querySelectorAll('[data-download-build-file]').forEach(button => button.addEventListener('click', () => {
      const path = button.dataset.downloadBuildFile;
      const blob = new Blob([files[path]], { type: 'text/plain' });
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = path.split('/').pop() || 'generated-file.txt';
      link.click();
      URL.revokeObjectURL(link.href);
    }));
    const saveFiles = document.getElementById('btn-save-build-files');
    if (saveFiles) saveFiles.addEventListener('click', async () => {
      if (!state.builderSessionId) return;
      state.builderRunning = true;
      renderBuilder();
      try {
        const response = await apiFetch(`/api/agent-sessions/${state.builderSessionId}/save`, { method: 'POST' });
        state.builderResult.saved_copies = [
          ...(state.builderResult.saved_copies || []),
          { path: response.path, file_count: response.file_count },
        ];
        toast(`Project saved to ${response.path}`);
      } catch (err) {
        toast(`Could not save the project: ${err.message}`, 'error');
      } finally {
        state.builderRunning = false;
        renderBuilder();
      }
    });
    const run = document.getElementById('btn-run-builder');
    if (run) run.addEventListener('click', async () => {
      const task = state.builderTask.trim();
      if (!task) {
        toast('Describe what should be built.', 'warn');
        return;
      }
      if (!state.builderAgents.length) {
        toast('Select at least one active AI teammate.', 'warn');
        return;
      }
      state.builderRunning = true;
      renderBuilder();
      try {
        const response = await apiFetch('/api/agent-sessions', {
          method: 'POST',
          body: JSON.stringify({
            task,
            brief: state.builderBrief.trim(),
            stack: state.builderStack,
            agents: state.builderAgents,
            provider: state.builderProvider,
          }),
        });
        state.builderSessionId = response.session_id;
        state.builderResult = response.result;
        state.builderFollowup = '';
        state.builderSessions = (await apiFetch('/api/agent-sessions')).sessions || state.builderSessions;
        const failedAgents = Object.values(response.result.contributions || {}).filter(item => item.error).length;
        toast(failedAgents ? `Build finished with ${failedAgents} agent${failedAgents === 1 ? '' : 's'} unavailable. Review the advice.` : 'Your AI team finished the build proposal.');
      } catch (err) {
        toast(err.message, 'error');
      } finally {
        state.builderRunning = false;
        renderBuilder();
      }
    });
    const send = document.getElementById('btn-send-builder-message');
    if (send) send.addEventListener('click', async () => {
      const message = state.builderFollowup.trim();
      if (!message) {
        toast('Write a change or question first.', 'warn');
        return;
      }
      if (!state.builderSessionId) {
        toast('Start a build before sending follow-up messages.', 'warn');
        return;
      }
      state.builderRunning = true;
      renderBuilder();
      try {
        const response = await apiFetch(`/api/agent-sessions/${state.builderSessionId}/messages`, {
          method: 'POST',
          body: JSON.stringify({ message }),
        });
        state.builderResult = response.result;
        state.builderFollowup = '';
        const failedAgents = Object.values(response.result.contributions || {}).filter(item => item.error).length;
        toast(failedAgents ? `${failedAgents} AI teammate${failedAgents === 1 ? '' : 's'} could not reply. See the error below.` : 'Your AI team updated the app draft.');
        state.builderSessions = (await apiFetch('/api/agent-sessions')).sessions || state.builderSessions;
      } catch (err) {
        toast(err.message, 'error');
      } finally {
        state.builderRunning = false;
        renderBuilder();
      }
    });
    const sessionPicker = document.getElementById('builder-session-picker');
    if (sessionPicker) sessionPicker.addEventListener('change', () => {
      if (sessionPicker.value) loadBuilderSession(sessionPicker.value);
    });
  }

  async function loadBuilderSession(id) {
    try {
      const session = await apiFetch(`/api/agent-sessions/${id}`);
      state.builderSessionId = session.id;
      state.builderTask = session.task || '';
      state.builderBrief = session.brief?.brief || '';
      state.builderStack = session.brief?.stack || 'html_css_javascript';
      state.builderProvider = session.brief?.provider || 'auto';
      state.builderAgents = session.brief?.agents || Object.keys(session.result?.contributions || {});
      state.builderResult = session.result || null;
      state.builderFollowup = '';
      switchMode('builder');
      renderBuilder();
    } catch (err) {
      toast(`Could not open this build: ${err.message}`, 'error');
    }
  }

  function renderAll() {
    renderHeader();
    renderOverview();
    renderDebate();
    renderGraph();
    renderOpinion();
    renderLab();
    renderAgents();
    renderBuilder();
    renderDatabase();
  }

  // Event wiring
  document.querySelectorAll('nav.tabs button').forEach(btn => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });
  document.querySelectorAll('.mode-switch button').forEach(button => {
    button.addEventListener('click', () => switchMode(button.dataset.mode));
  });
  document.getElementById('debate-picker').addEventListener('change', (e) => loadDebateById(e.target.value));
  document.getElementById('btn-new-debate').addEventListener('click', openModal);
  document.getElementById('btn-export-top').addEventListener('click', () => exportDebate('markdown'));
  document.getElementById('modal-close').addEventListener('click', closeModal);
  document.getElementById('modal-cancel').addEventListener('click', closeModal);
  document.getElementById('modal-backdrop').addEventListener('click', (e) => { if (e.target.id === 'modal-backdrop') closeModal(); });
  document.getElementById('modal-submit').addEventListener('click', submitModal);
  document.getElementById('auth-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const password = document.getElementById('auth-password');
    const submit = document.getElementById('auth-submit');
    submit.disabled = true;
    try {
      await apiFetch('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ password: password.value }),
      });
      password.value = '';
      setAuthGate(false);
      await refreshAll();
    } catch (err) {
      setAuthGate(true, err.message);
      password.select();
    } finally {
      submit.disabled = false;
    }
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });
  document.getElementById('footer-ts').textContent = 'Snapshot ' + new Date().toISOString().slice(0, 16).replace('T', ' ') + ' UTC';

  renderAll();
  try {
    const savedMode = localStorage.getItem('ai-council-mode');
    if (savedMode === 'builder') switchMode('builder', false);
  } catch (_) {
    // Private browsing can disable local storage.
  }
  refreshAll();
})();
"""


def build_dashboard(lab: dict, counts: dict, image_paths: dict, out_path: str | Path) -> None:
    from .demo import AGENTS

    imgs = {k: _b64(v) for k, v in image_paths.items() if Path(v).exists()}
    # Omit bulky per-item array from embedded HTML payload (already persisted in SQLite).
    lab_slim = {k: v for k, v in lab.items() if k != "item_summary"}
    initial_data = {
        "lab": lab_slim,
        "counts": counts,
        "agents": [{"slug": s, "name": n, "prompt": p} for s, n, p in AGENTS],
        "images": imgs,
    }

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Council — Decision Intelligence Platform</title>
<style>{CSS}</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <div class="brand-row">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="5" r="2.2"/><circle cx="5" cy="17" r="2.2"/><circle cx="19" cy="17" r="2.2"/>
            <path d="M12 7.2V12m0 0-5.2 3.3M12 12l5.2 3.3"/>
          </svg>
        </div>
        <div>
          <h1>AI Council</h1>
          <p class="brand-sub">Debate ideas. Build apps together.</p>
        </div>
      </div>
      <div class="status-actions">
        <span class="status-pill offline" id="status-pill"><i class="status-dot"></i><span id="status-text">Initializing…</span></span>
        <button class="btn btn-hero-ghost btn-sm" id="btn-export-top" data-council-action>Export Report</button>
        <button class="btn btn-hero btn-sm" id="btn-new-debate" data-council-action>+ New Debate</button>
      </div>
    </div>
    <div class="context-bar" data-council-action>
      <div class="debate-picker-wrap">
        <label for="debate-picker">Debate</label>
        <select id="debate-picker" class="debate-picker"></select>
      </div>
    </div>
  </div>
</header>

<nav class="mode-switch" aria-label="Main modes">
  <div class="inner">
    <button class="active" type="button" data-mode="council" aria-pressed="true">Debates &amp; Council</button>
    <button type="button" data-mode="builder" aria-pressed="false">App Builder</button>
  </div>
</nav>

<nav class="tabs" id="council-tabs" aria-label="Debates and council pages">
  <div class="inner">
    <button class="active" data-tab="overview">Decision summary</button>
    <button data-tab="debate">What each AI said</button>
    <button data-tab="graph">How ideas connect</button>
    <button data-tab="opinion">How views changed</button>
    <button data-tab="lab">Compare AI methods</button>
    <button data-tab="agents">Manage AI team</button>
    <button data-tab="db">Debate history</button>
    <button data-tab="method">About &amp; setup</button>
  </div>
</nav>

<main>
  <section class="tab active" id="overview"><div id="overview-content"></div></section>
  <section class="tab" id="debate"><div id="debate-content"></div></section>
  <section class="tab" id="graph"><div id="graph-content"></div></section>
  <section class="tab" id="opinion"><div id="opinion-content"></div></section>
  <section class="tab" id="lab"><div id="lab-content"></div></section>
  <section class="tab" id="agents"><div id="agents-content"></div></section>
  <section class="tab" id="builder"><div id="builder-content"></div></section>
  <section class="tab" id="db"><div id="db-content"></div></section>

  <section class="tab" id="method">
    <div class="section-head">
      <div>
        <h2>About and setup</h2>
        <p class="muted" style="margin:3px 0 0">Transparent separation of real platform code vs simulated prototype data.</p>
      </div>
    </div>
    <div class="grid2">
      <div class="card" style="margin-bottom:0">
        <h3>What is Real Code</h3>
        <ul class="clean-list">
          <li><b>10-table SQLite database</b> with additive migrations, cascading deletes, and full debate round-tripping (<code>council/schema.sql</code>, <code>council/db.py</code>).</li>
          <li><b>FastAPI backend</b> with local and hosted AI providers, debate history, app-building chat, and report exports (<code>app.py</code>).</li>
          <li><b>Live orchestrator</b> with response validation, retry loops, and graph construction (<code>council/orchestrator.py</code>, <code>council/llm.py</code>).</li>
          <li><b>Evaluation statistics</b>: exact Wilson CIs and paired exact McNemar tests (<code>council/eval_lab.py</code>).</li>
          <li><b>Interactive dashboard</b> with dynamic SVG argument graphs, opinion charts, and live filtering.</li>
        </ul>
      </div>
      <div class="card" style="margin-bottom:0">
        <h3>What is Simulated</h3>
        <ul class="clean-list">
          <li><b>Evaluation Lab metrics</b>: generated from a probabilistic simulator with correlated wrong priors (ρ = 0.22 default), claim verification probabilities, and simulated token/latency costs.</li>
          <li>Do not cite simulated Lab figures as empirical evidence about real LLMs.</li>
        </ul>
      </div>
    </div>
    <div class="card" style="margin-top:16px">
      <h3>Use hosted AI providers</h3>
      <p>For a public Render app, add each provider key under your Render service's Environment settings. Never put real keys in GitHub, this page, or a browser. Create keys in the official provider consoles:</p>
      <ul class="clean-list">
        <li><a href="https://platform.openai.com/api-keys" target="_blank" rel="noopener noreferrer">OpenAI API keys</a></li>
        <li><a href="https://aistudio.google.com/app/apikey" target="_blank" rel="noopener noreferrer">Google AI Studio API keys</a></li>
        <li><a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener noreferrer">Anthropic API keys</a></li>
        <li><a href="https://console.x.ai/" target="_blank" rel="noopener noreferrer">xAI API keys</a></li>
      </ul>
      <p>In Render, add the keys you created as <code>OPENAI_API_KEY</code>, <code>GOOGLE_API_KEY</code>, <code>ANTHROPIC_API_KEY</code>, and <code>XAI_API_KEY</code>. Then use <b>Auto — use all connected AIs</b>: the selected agents share work across the configured providers and the Jury combines their advice into the final result. Each provider bills its own account.</p>
      <p><a href="https://dashboard.render.com/" target="_blank" rel="noopener noreferrer">Open Render Dashboard</a> · <a href="https://render.com/docs/free" target="_blank" rel="noopener noreferrer">Render free-tier limits</a></p>
      <p class="muted" style="margin:8px 0 0">Ollama with <code>http://localhost:11434</code> is only for local development; a public server cannot reach Ollama on your computer. Set provider spending limits too. Interactive API docs are available at <a href="/docs" target="_blank" rel="noopener"><code>/docs</code></a>.</p>
    </div>
  </section>
</main>

<div class="modal-backdrop" id="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="modal-title">
  <div class="modal">
    <div class="modal-head">
      <h3 id="modal-title">Start a New Council Debate</h3>
      <button class="modal-close" id="modal-close" aria-label="Close">&times;</button>
    </div>
    <div class="modal-body">
      <div id="modal-fields" style="display:grid;gap:12px"></div>
    </div>
    <div class="modal-foot">
      <button class="btn" id="modal-cancel">Cancel</button>
      <button class="btn btn-primary" id="modal-submit">Start Debate</button>
    </div>
  </div>
</div>

<div class="toast-stack" id="toast-stack"></div>

<div class="auth-gate" id="auth-gate" hidden>
  <form class="auth-card" id="auth-form">
    <h2>Sign in to AI Council</h2>
    <p>Enter the shared access password to use the AI team.</p>
    <label for="auth-password">Access password</label>
    <input id="auth-password" type="password" autocomplete="current-password" required>
    <div class="auth-error" id="auth-error" role="alert"></div>
    <button class="btn btn-primary btn-wide" id="auth-submit" type="submit">Sign in</button>
  </form>
</div>

<footer>
  <span>AI Council · Explainable Multi-Agent Decision Intelligence Platform</span>
  <span id="footer-ts"></span>
</footer>

<script>window.__INITIAL_DATA__ = {_safe_json_for_script(initial_data)};</script>
<script>{JS}</script>
</body>
</html>
"""
    Path(out_path).write_text(html_doc, encoding="utf-8")
