// Zygos prototype frontend: selection, scoring, results. Plain JS, no build step.
"use strict";

const KINDS = ["sperm", "oocyte"];
const MAX_PER_KIND = 8;
const MAX_BYTES = 5 * 1024 * 1024;
const SAMPLES_PER_LABEL = 2;  // "Use sample images": 2 good-labelled + 2 not-good-labelled per kind
const KIND_LABEL = { sperm: "sperm", oocyte: "oocyte-side" };

const $ = (sel, root = document) => root.querySelector(sel);
const state = { sperm: [], oocyte: [], meta: null, samples: null, busy: false };
let nextKey = 1;
let samplesPromise = null;
let metaPromise = null;

// Build DOM nodes without innerHTML so file names can never inject markup.
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) el.append(c);
  return el;
}

// Values below 0.01 keep 3 significant figures so a formula never contradicts its own result
// (√(0.00 × 0.86) = 0.01); below 0.001 they read "<0.001".
const fmt = q => q >= 0.01 ? q.toFixed(2) : q === 0 ? "0" : q < 0.001 ? "<0.001" : q.toPrecision(3);
const pct = q => q > 0 && q < 0.001 ? "<0.1%" : (q * 100).toFixed(q >= 0.995 ? 0 : 1) + "%";
const FLAT_NOTE = "no single patch changes this score";

function setMsg(text, isError = false) {
  const m = $("#form-msg");
  m.textContent = text;
  m.classList.toggle("err", isError);
  m.setAttribute("role", isError ? "alert" : "status");
}

async function getJSON(url, opts) {
  let r;
  try { r = await fetch(url, opts); }
  catch (_) { throw new Error("Could not reach the server, or a selected file could no longer be read. Check your connection, re-add the files and try again."); }
  let body = null;
  try { body = await r.json(); } catch (_) { /* non-JSON error page */ }
  if (!r.ok) throw new Error((body && (body.error || body.detail)) || `The server answered ${r.status}.`);
  return body;
}

// ---------- selection ----------
function renderSelection() {
  for (const kind of KINDS) {
    const list = $(`[data-thumbs="${kind}"]`);
    list.replaceChildren(...state[kind].map(item => h("li", { class: "thumb" },
      h("img", { src: item.url, alt: `${KIND_LABEL[kind]} image ${item.name}` }),
      h("span", { class: "src", text: item.source === "sample" ? item.name : "upload" }),
      h("button", { type: "button", "aria-label": `Remove ${item.name}`, text: "×",
        onclick: () => removeItem(kind, item.key) }))));
    $(`[data-count="${kind}"]`).textContent = state[kind].length;
    $(`[data-empty="${kind}"]`).hidden = state[kind].length > 0;
  }
}

function removeItem(kind, key) {
  const i = state[kind].findIndex(x => x.key === key);
  if (i < 0) return;
  const [item] = state[kind].splice(i, 1);
  if (item.source === "file") URL.revokeObjectURL(item.url);
  renderSelection();
  setMsg(`Removed ${item.name}.`);
}

function addFiles(kind, files) {
  const errors = [];
  let added = 0;
  for (const f of files) {
    if (state[kind].length >= MAX_PER_KIND) { errors.push(`Only ${MAX_PER_KIND} ${KIND_LABEL[kind]} images fit; the rest were skipped.`); break; }
    if (f.size > MAX_BYTES) { errors.push(`“${f.name}” is larger than 5 MB.`); continue; }
    if (f.type && !f.type.startsWith("image/")) { errors.push(`“${f.name}” is not an image.`); continue; }
    state[kind].push({ key: nextKey++, source: "file", file: f, name: f.name, url: URL.createObjectURL(f) });
    added++;
  }
  renderSelection();
  if (errors.length) setMsg(errors.join(" "), true);
  else setMsg(`Added ${added} ${KIND_LABEL[kind]} image${added === 1 ? "" : "s"}.`);
}

function loadSamples() {
  samplesPromise = samplesPromise || getJSON("/api/samples").then(s => (state.samples = s));
  return samplesPromise;
}

async function useSamples() {
  try {
    const [s, m] = await Promise.all([loadSamples(), loadMeta()]);
    if (!m) throw new Error("model details are unavailable");
    for (const kind of KINDS) {
      state[kind] = state[kind].filter(x => x.source !== "sample");
      // Balanced by dataset label: first 2 good-labelled and first 2 not-good-labelled held-out images.
      const good = new Set(m.models[kind].good_classes);
      const pick = [...s[kind].filter(x => good.has(x.label)).slice(0, SAMPLES_PER_LABEL),
                    ...s[kind].filter(x => !good.has(x.label)).slice(0, SAMPLES_PER_LABEL)];
      const room = Math.max(0, MAX_PER_KIND - state[kind].length);
      for (const smp of pick.slice(0, room)) {
        state[kind].push({ key: nextKey++, source: "sample", id: smp.id, name: smp.id, label: smp.label, url: smp.url });
      }
    }
    renderSelection();
    setMsg(`Loaded ${state.sperm.filter(x => x.source === "sample").length} sperm and ${state.oocyte.filter(x => x.source === "sample").length} oocyte-side held-out test images. Press “Score every pair”.`);
  } catch (e) {
    samplesPromise = null;
    setMsg(`Could not load the sample images: ${e.message}`, true);
  }
}

function clearAll() {
  for (const kind of KINDS) {
    state[kind].forEach(x => x.source === "file" && URL.revokeObjectURL(x.url));
    state[kind] = [];
  }
  renderSelection();
  showEmpty();
  setMsg("Selection cleared.");
}

// ---------- results states ----------
const body = () => $("#results-body");

function showEmpty() {
  $("#gametes").hidden = true;
  body().replaceChildren(h("div", { class: "state state-empty card" },
    h("p", { class: "state-title", text: "No pairs yet." }),
    h("p", { text: "Choose sample images or upload your own above, then press “Score every pair”. Each row will show the formula, both qualities, which side limits the pair, and where each model looked." })));
}

function showLoading(n) {
  $("#results").setAttribute("aria-busy", "true");
  body().replaceChildren(
    h("p", { class: "state", role: "status", text: `Running both models and occlusion maps on ${n} images…` }),
    ...Array.from({ length: 3 }, () => h("div", { class: "skeleton", "aria-hidden": "true" })));
}

function showError(message) {
  $("#gametes").hidden = true;
  body().replaceChildren(h("div", { class: "state state-error card", role: "alert" },
    h("p", { class: "state-title", text: "Those images could not be scored." }),
    h("p", { text: message }),
    h("p", { text: "Remove the file named above, or use the bundled samples, and score again." })));
}

// ---------- results ----------
function limitSentence(e) {
  if (e.limiting_side === "neither") return "Both gametes have the same quality, so neither side limits this pair.";
  const [weak, strong] = e.limiting_side === "sperm" ? ["sperm", "oocyte side"] : ["oocyte side", "sperm"];
  const [qw, qs] = e.limiting_side === "sperm" ? [e.sperm_quality, e.oocyte_quality] : [e.oocyte_quality, e.sperm_quality];
  return `The ${weak} limits this pair: its P(good) is ${fmt(qw)} against ${fmt(qs)} for the ${strong}, and the geometric mean is pulled toward the weaker gamete.`;
}

function pairRow(p, gm) {
  const s = gm[p.sperm_id], o = gm[p.oocyte_id];
  const e = p.explanation;
  const fig = (g, label) => h("figure", { class: g.saliency_flat ? "flat" : null },
    h("img", { src: g.saliency_png, "data-testid": "saliency", width: "76", height: "76",
      alt: g.saliency_flat ? `Flat occlusion map over ${label} ${g.name}: ${FLAT_NOTE}`
        : `Occlusion saliency map over ${label} ${g.name}; brighter patches lower P(good) most when covered` }),
    h("figcaption", { text: g.saliency_flat ? `${g.name} · flat` : g.name }));
  const flat = [s, o].filter(g => g.saliency_flat).map(g => g.name);
  return h("li", { class: `pair card${p.rank <= 3 ? " top" : ""}`, "data-testid": "pair-row" },
    h("div", { class: "rank" }, `${p.rank}`, h("small", { text: "rank" })),
    h("div", { class: "pair-thumbs" }, fig(s, "sperm"), h("span", { class: "x", "aria-hidden": "true", text: "×" }), fig(o, "oocyte-side image")),
    h("div", { class: "pair-expl", "data-testid": "pair-explanation" },
      h("p", { class: "eq", text: `√(q_sperm × q_oocyte) = √(${fmt(e.sperm_quality)} × ${fmt(e.oocyte_quality)}) = ${fmt(p.score)}` }),
      h("p", { text: limitSentence(e) }),
      flat.length ? h("p", { class: "flat-note", text: `Flat map for ${flat.join(" and ")}: ${FLAT_NOTE}.` }) : null,
      h("div", { class: "chips" },
        h("span", { class: `chip${e.limiting_side === "sperm" ? " limit" : ""}`, text: `sperm ${s.name} · ${pct(e.sperm_quality)}${e.limiting_side === "sperm" ? " · limits" : ""}` }),
        h("span", { class: `chip${e.limiting_side === "oocyte" ? " limit" : ""}`, text: `oocyte ${o.name} · ${pct(e.oocyte_quality)}${e.limiting_side === "oocyte" ? " · limits" : ""}` }))),
    h("div", { class: "score" },
      h("span", { text: "pair score" }),
      h("b", { text: fmt(p.score) }),
      h("div", { class: "track", "aria-hidden": "true" }, h("div", { class: "fill", style: `width:${(p.score * 100).toFixed(1)}%` }))));
}

function gameteCard(g) {
  const model = state.meta && state.meta.models[g.kind];
  const good = new Set(model ? model.good_classes : []);
  const kindLabel = g.kind === "sperm" ? "sperm" : "oocyte-side image";
  const feats = Object.entries(g.features).filter(([k]) => k !== "segmented");
  return h("article", { class: `card gamete${g.saliency_flat ? " flat" : ""}`, "aria-label": `${kindLabel} ${g.name}` },
    h("figure", { class: "g-map" },
      h("img", { src: g.saliency_png, "data-testid": "saliency", loading: "lazy",
        alt: g.saliency_flat ? `Flat occlusion map over ${kindLabel} ${g.name}: ${FLAT_NOTE}`
          : `Occlusion saliency over ${kindLabel} ${g.name}: brighter areas are where covering the image lowers P(good) most` }),
      g.saliency_flat ? h("figcaption", { text: FLAT_NOTE }) : null),
    h("div", { class: "g-head" },
      h("div", {}, h("p", { class: "k", text: g.kind === "sperm" ? "Sperm" : "Oocyte side" }), h("h3", { text: g.name })),
      h("p", { class: `g-q${fmt(g.quality).length > 4 ? " long" : ""}` }, fmt(g.quality), h("small", { text: "P(good)" }))),
    h("p", { class: "g-sub", text: `Predicted ${g.predicted_class}` + (g.true_label ? ` · dataset label ${g.true_label}` : "") +
      (g.saliency_flat ? ` · no patch lowers P(good) by 0.02 or more` : ` · covering one patch lowers P(good) by up to ${fmt(g.saliency_max_drop)}`) }),
    h("dl", { class: "probs" }, Object.entries(g.class_probs).map(([c, p]) =>
      h("div", { class: `prob${good.has(c) ? " good" : ""}` },
        h("dt", { text: c + (good.has(c) ? " ✓" : "") }),
        h("div", { class: "track", "aria-hidden": "true" }, h("div", { class: "fill", style: `width:${(p * 100).toFixed(1)}%` })),
        h("dd", { text: pct(p) })))),
    h("dl", { class: "feats" },
      h("div", { class: "k", text: "Descriptive features · not used by the score" }),
      feats.length ? feats.map(([, f]) => h("div", { class: "feat", title: f.note },
        h("dt", { text: f.label }), h("dd", { text: `${f.value}${f.unit ? " " + f.unit : ""}` })))
        : h("p", { class: "g-sub", text: "The cell could not be segmented from the background, so no shape features." })));
}

function showResults(r) {
  $("#results").setAttribute("aria-busy", "false");
  const gm = Object.fromEntries(r.gametes.map(g => [g.id, g]));
  const ns = r.gametes.filter(g => g.kind === "sperm").length, no = r.gametes.length - ns;
  body().replaceChildren(
    h("p", { class: "sec-lede", text: `${r.pairs.length} pair${r.pairs.length === 1 ? "" : "s"} from ${ns} sperm × ${no} oocyte-side image${no === 1 ? "" : "s"}, best first. Model version ${r.model_version}.` }),
    h("ol", { class: "pairs", "aria-label": "Ranked pairs" }, r.pairs.map(p => pairRow(p, gm))));
  $("#gamete-grid").replaceChildren(...r.gametes.map(gameteCard));
  $("#gametes").hidden = false;
  $("#results-title").focus({ preventScroll: true });
  $("#results").scrollIntoView({ behavior: "smooth", block: "start" });
}

async function score() {
  if (state.busy) return;
  if (!state.sperm.length && !state.oocyte.length && samplesPromise) await samplesPromise.catch(() => null);
  const missing = KINDS.filter(k => !state[k].length);
  if (missing.length) {
    setMsg(`Add at least one ${missing.map(k => KIND_LABEL[k]).join(" and ")} image, or press “Use sample images”.`, true);
    return;
  }
  const fd = new FormData();
  const ids = [];
  for (const kind of KINDS) for (const it of state[kind]) {
    if (it.source === "sample") ids.push(it.id);
    else fd.append(kind, it.file, it.name);
  }
  if (ids.length) fd.append("sample_ids", JSON.stringify(ids));
  const btn = $("#score");
  const label = btn.innerHTML;
  state.busy = true;
  btn.disabled = true;
  btn.replaceChildren(h("span", { class: "spinner", "aria-hidden": "true" }), "Scoring…");
  setMsg("Scoring…");
  showLoading(state.sperm.length + state.oocyte.length);
  try {
    const r = await getJSON("/api/score", { method: "POST", body: fd });
    showResults(r);
    setMsg(`Scored ${r.pairs.length} pairs.`);
  } catch (e) {
    $("#results").setAttribute("aria-busy", "false");
    showError(e.message);
    setMsg(e.message, true);
  } finally {
    state.busy = false;
    btn.disabled = false;
    btn.innerHTML = label;
  }
}

// ---------- meta ----------
function loadMeta() {
  metaPromise = metaPromise || fetchMeta();
  return metaPromise;
}

async function fetchMeta() {
  try {
    const m = await getJSON("/api/meta");
    state.meta = m;
    $("#model-version").textContent = `models ${m.version}`;
    $("#formula").textContent = m.pair_score.formula;
    for (const kind of KINDS) $(`[data-model-name="${kind}"]`).textContent = m.models[kind].display_name;
    $("#models-dl").replaceChildren(...KINDS.flatMap(kind => {
      const md = m.models[kind], mt = md.metrics || {};
      const metrics = mt.n_test ? `held-out accuracy ${fmt(mt.accuracy)}, macro-F1 ${fmt(mt.macro_f1)}, AUC ${fmt(mt.auc)} (n = ${mt.n_test})`
        : "held-out metrics not available in this bundle";
      return [h("dt", { text: md.display_name }),
        h("dd", {}, `Dataset `, h("code", { text: md.dataset }), ` · classes ${md.classes.join(", ")} · “good” = ${md.good_classes.join(", ")} · ${metrics}.`)];
    }));
    return m;
  } catch (e) {
    metaPromise = null;
    setMsg(`Could not load model details: ${e.message}`, true);
    return null;
  }
}

// ---------- wire up ----------
for (const input of document.querySelectorAll(".file-input")) {
  input.addEventListener("change", () => { addFiles(input.dataset.kind, [...input.files]); input.value = ""; });
}
$("#use-samples").addEventListener("click", useSamples);
$("#score").addEventListener("click", score);
$("#clear").addEventListener("click", clearAll);
renderSelection();
loadMeta();
loadSamples().catch(() => { samplesPromise = null; });
