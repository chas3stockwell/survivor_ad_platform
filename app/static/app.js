const PHASE_COLORS = {
  cold_open: "#3d5a80",
  camp_life: "#2a9d8f",
  reward_challenge: "#e9c46a",
  idol_hunt: "#9b5de5",
  immunity_challenge: "#f4a261",
  pre_tribal: "#e76f51",
  tribal_council: "#bc4749",
  vote_reveal: "#6d597a",
};

const PHASE_LABELS = {
  cold_open: "Cold Open",
  camp_life: "Camp Life",
  reward_challenge: "Reward",
  idol_hunt: "Idol Hunt",
  immunity_challenge: "Immunity",
  pre_tribal: "Pre-Tribal",
  tribal_council: "Tribal",
  vote_reveal: "Vote Reveal",
};

const CAT_COLORS = {
  outdoor: "#7dcea0",
  snacks: "#f7dc6f",
  auto: "#85c1e9",
  travel: "#76d7c4",
  streaming: "#c39bd3",
  insurance: "#f0b27a",
  sportsbook: "#f1948a",
  beverage: "#d7bde2",
  apparel: "#aed6f1",
  telecom: "#a3e4d7",
};

const state = {
  episodes: [],
  episode: null,
  sim: null,
  compare: null,
  bidders: [],
  t: 0,
  playing: false,
  lastTick: 0,
  selectedBreakId: null,
  timelineBuilt: false,
};

const $ = (id) => document.getElementById(id);

function fmtTime(sec) {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
}

function money(n) {
  return `$${Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`${path} failed: ${res.status} ${detail}`);
  }
  return res.json();
}

function overridesFromSliders() {
  return {
    yield_weight: Number($("ovYield").value),
    churn_penalty: Number($("ovChurn").value),
    max_pod_duration: Number($("ovPod").value),
    min_spacing_sec: Number($("ovSpace").value),
    lockout_strictness: Number($("ovLock").value),
  };
}

function syncSliderLabels() {
  $("ovYieldVal").textContent = Number($("ovYield").value).toFixed(2);
  $("ovChurnVal").textContent = Number($("ovChurn").value).toFixed(2);
  $("ovPodVal").textContent = `${$("ovPod").value}s`;
  $("ovSpaceVal").textContent = `${$("ovSpace").value}s`;
  $("ovLockVal").textContent = Number($("ovLock").value).toFixed(2);
  $("pgTensionVal").textContent = Number($("pgTension").value).toFixed(2);
  $("pgChurnVal").textContent = Number($("pgChurn").value).toFixed(2);
  $("pgAttentionVal").textContent = Number($("pgAttention").value).toFixed(2);
  $("pgFatigueVal").textContent = Number($("pgFatigue").value).toFixed(2);
}

async function loadEpisodes() {
  const data = await api("/api/v1/episodes");
  state.episodes = data.episodes;
  $("episodeSelect").innerHTML = state.episodes
    .map(
      (ep) =>
        `<option value="${escapeHtml(ep.episode_id)}">${escapeHtml(ep.season_episode)} — ${escapeHtml(ep.title)}</option>`
    )
    .join("");
}

async function loadBidders() {
  const data = await api("/api/v1/bidders");
  state.bidders = data.bidders;
  const rows = state.bidders
    .map((b) => {
      const durs = b.creatives.map((c) => `${c.duration_sec}s`).join(", ");
      const excluded = b.excluded_phases.length ? b.excluded_phases.join(", ") : "—";
      return `<tr>
        <td>${escapeHtml(b.name)}</td>
        <td>${escapeHtml(b.dsp)}</td>
        <td>${escapeHtml(b.category)}</td>
        <td>${escapeHtml(durs)}</td>
        <td>${b.freq_cap_per_episode}/ep</td>
        <td>${escapeHtml(b.pacing_curve)}</td>
        <td>${escapeHtml(excluded)}</td>
        <td>$${b.base_cpm.toFixed(1)}</td>
      </tr>`;
    })
    .join("");
  $("bidderTable").innerHTML = `<table>
    <thead><tr><th>Advertiser</th><th>DSP</th><th>Category</th><th>Creatives</th><th>Freq cap</th><th>Pacing</th><th>Exclusions</th><th>Base CPM</th></tr></thead>
    <tbody>${rows}</tbody>
  </table>`;
}

async function runSimulation() {
  const episodeId = $("episodeSelect").value;
  const policy = $("policySelect").value;
  const body = { episode_id: episodeId, policy };
  if (policy === "custom") body.overrides = overridesFromSliders();
  const sim = await api("/api/v1/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const episode = {
    episode_id: sim.episode_id,
    title: sim.episode_title,
    season_episode: state.episodes.find((ep) => ep.episode_id === sim.episode_id)?.season_episode || "",
    duration_sec: sim.duration_sec,
    logline: state.episodes.find((ep) => ep.episode_id === sim.episode_id)?.logline || "",
    beats: sim.beats,
  };
  state.episode = episode;
  state.sim = sim;
  state.t = 0;
  state.selectedBreakId = sim.breaks[0]?.break_id || null;
  state.timelineBuilt = false;
  $("episodeLogline").textContent = `${episode.season_episode} · ${episode.title} — ${episode.logline}`;
  $("scrubber").max = String(episode.duration_sec);
  $("scrubber").value = "0";
  renderAll();
}

async function runCompare() {
  const episodeId = $("episodeSelect").value;
  const data = await api("/api/v1/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      episode_id: episodeId,
      overrides: $("applyOverrides").checked ? overridesFromSliders() : null,
    }),
  });
  state.compare = data;
  renderCompare();
}

function renderAll() {
  renderLegend();
  renderTimeline();
  renderNowBeat();
  renderCharts();
  renderKpis(state.sim.kpis);
  renderBreakList();
  renderSkipped();
  renderInspector();
  updateClock();
}

function renderLegend() {
  $("phaseLegend").innerHTML = Object.entries(PHASE_LABELS)
    .map(
      ([key, label]) =>
        `<span><i class="swatch" style="background:${PHASE_COLORS[key]}"></i>${label}</span>`
    )
    .join("") + `<span><i class="swatch" style="background:#d4534a"></i>Protected lockout</span>`;
}

function renderTimeline() {
  const ep = state.episode;
  const sim = state.sim;
  if (!ep || !sim) return;
  const dur = ep.duration_sec;
  if (!state.timelineBuilt) {
    const bands = ep.beats
      .map((b) => {
        const left = (b.start_sec / dur) * 100;
        const width = ((b.end_sec - b.start_sec) / dur) * 100;
        return `<div class="band" title="${escapeHtml(b.phase_label)}" style="left:${left}%;width:${width}%;background:${PHASE_COLORS[b.phase]}"></div>`;
      })
      .join("");
    const locks = ep.beats
      .filter((b) => b.protected_moment)
      .map((b) => {
        const left = (b.start_sec / dur) * 100;
        const width = ((b.end_sec - b.start_sec) / dur) * 100;
        return `<div class="lockout" title="${escapeHtml(b.lockout_reason || b.title)}" style="left:${left}%;width:${width}%"></div>`;
      })
      .join("");
    const pins = sim.breaks
      .map((br) => {
        const left = Math.min(97.2, Math.max(2.8, (br.timestamp_sec / dur) * 100));
        return `<button class="pin" data-break="${escapeHtml(br.break_id)}" style="left:${left}%">${br.pod_duration_sec}s</button>`;
      })
      .join("");
    $("timeline").innerHTML = `${bands}${locks}${pins}<div class="playhead" id="playhead"></div>`;
    $("timeline").querySelectorAll(".pin").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        state.selectedBreakId = btn.dataset.break;
        const br = sim.breaks.find((x) => x.break_id === state.selectedBreakId);
        if (br) seek(br.timestamp_sec);
        renderBreakList();
        renderInspector();
      });
    });
    state.timelineBuilt = true;
  }
  const head = $("playhead");
  if (head) head.style.left = `${(state.t / dur) * 100}%`;
}

function currentBeat() {
  if (!state.episode) return null;
  return (
    state.episode.beats.find((b) => state.t >= b.start_sec && state.t < b.end_sec) ||
    state.episode.beats[state.episode.beats.length - 1]
  );
}

function renderNowBeat() {
  const beat = currentBeat();
  if (!beat) return;
  const lock = beat.protected_moment ? ` · LOCKOUT: ${beat.lockout_reason}` : "";
  $("nowBeat").textContent =
    `${fmtTime(state.t)} · ${beat.phase_label} · ${beat.title} · tension ${beat.narrative_tension.toFixed(2)} · churn ${beat.viewer_churn_risk.toFixed(2)} · attention ${beat.attention_index.toFixed(2)}${lock}`;
}

function seriesFromTimeline(key) {
  return (state.sim?.timeline || []).map((p) => ({ t: p.t, v: p[key] }));
}

function sizeCanvas(canvas) {
  const dpr = Math.max(1, window.devicePixelRatio || 1);
  const cssW = canvas.clientWidth || 640;
  const cssH = canvas.clientHeight || 180;
  const w = Math.round(cssW * dpr);
  const h = Math.round(cssH * dpr);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w: cssW, h: cssH };
}

function drawChart(canvasId, series, color, yMax, markers) {
  const canvas = $(canvasId);
  const { ctx, w, h } = sizeCanvas(canvas);
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#0e1217";
  ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = "#2a3340";
  ctx.beginPath();
  ctx.moveTo(36, 10);
  ctx.lineTo(36, h - 22);
  ctx.lineTo(w - 8, h - 22);
  ctx.stroke();
  if (!series.length || !state.episode) return;
  const dur = state.episode.duration_sec;
  const xOf = (t) => 36 + (t / dur) * (w - 48);
  const yOf = (v) => h - 22 - (Math.max(0, v) / yMax) * (h - 36);
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  series.forEach((p, i) => {
    const x = xOf(p.t);
    const y = yOf(p.v);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.fillStyle = "#93a0ae";
  ctx.font = "11px sans-serif";
  ctx.fillText(String(yMax), 4, 16);
  ctx.fillText("0", 16, h - 22);
  if (markers) {
    markers.forEach((m) => {
      ctx.fillStyle = "#f2d16b";
      ctx.beginPath();
      ctx.arc(xOf(m.t), yOf(m.v), 3.5, 0, Math.PI * 2);
      ctx.fill();
    });
  }
  const playX = xOf(state.t);
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(playX, 8);
  ctx.lineTo(playX, h - 22);
  ctx.stroke();
}

function renderCharts() {
  if (!state.sim) return;
  drawChart("chartTension", seriesFromTimeline("narrative_tension"), "#e07a2f", 1);
  drawChart("chartChurn", seriesFromTimeline("viewer_churn_risk"), "#d4534a", 1);
  drawChart("chartFatigue", seriesFromTimeline("break_fatigue"), "#3cb8a9", 1);
  const ecpmSeries = state.sim.breaks.map((br) => ({ t: br.timestamp_sec, v: br.auction.clearing_ecpm }));
  const maxEcpm = Math.max(20, ...ecpmSeries.map((p) => p.v), 1);
  drawChart("chartEcpm", ecpmSeries, "#f2d16b", maxEcpm, ecpmSeries);
}

function renderKpis(kpis) {
  const cards = [
    ["Episode revenue", money(kpis.total_revenue_usd)],
    ["Avg eCPM", `$${kpis.avg_ecpm.toFixed(2)}`],
    ["Ad seconds", `${kpis.total_ad_seconds}s`],
    ["Breaks", String(kpis.break_count)],
    ["Predicted retention", `${kpis.predicted_retention_pct.toFixed(1)}%`],
    ["Pod fill rate", `${(kpis.pod_fill_rate * 100).toFixed(1)}%`],
    ["p95 auction latency", `${kpis.p95_auction_latency_ms.toFixed(1)} ms`],
    ["Avg pod duration", `${kpis.avg_pod_duration_sec.toFixed(0)}s`],
  ];
  $("kpiRow").innerHTML = cards
    .map(([label, value]) => `<div class="kpi"><div class="label">${label}</div><div class="value">${value}</div></div>`)
    .join("");
}

function renderCompare() {
  if (!state.compare) return;
  const names = [
    ["max_yield", "Max Yield"],
    ["balanced", "Balanced"],
    ["viewer_first", "Viewer-First"],
  ];
  $("compareGrid").innerHTML = names
    .map(([key, label]) => {
      const k = state.compare.policies[key].kpis;
      return `<article class="policy-card">
        <h3>${label}</h3>
        <div class="metric"><span>Revenue</span><strong>${money(k.total_revenue_usd)}</strong></div>
        <div class="metric"><span>Avg eCPM</span><strong>$${k.avg_ecpm.toFixed(2)}</strong></div>
        <div class="metric"><span>Ad seconds</span><strong>${k.total_ad_seconds}s</strong></div>
        <div class="metric"><span>Breaks</span><strong>${k.break_count}</strong></div>
        <div class="metric"><span>Retention</span><strong>${k.predicted_retention_pct.toFixed(1)}%</strong></div>
        <div class="metric"><span>Fill rate</span><strong>${(k.pod_fill_rate * 100).toFixed(1)}%</strong></div>
        <div class="metric"><span>p95 latency</span><strong>${k.p95_auction_latency_ms.toFixed(1)} ms</strong></div>
      </article>`;
    })
    .join("");
}

function renderBreakList() {
  const sim = state.sim;
  if (!sim) return;
  $("breakList").innerHTML = sim.breaks
    .map((br) => {
      const active = br.break_id === state.selectedBreakId ? "active" : "";
      return `<div class="break-row ${active}" data-break="${escapeHtml(br.break_id)}">
        <span>${fmtTime(br.timestamp_sec)}</span>
        <span>${br.pod_duration_sec}s</span>
        <span>${escapeHtml(br.phase_label)} · ${escapeHtml(br.title)}</span>
      </div>`;
    })
    .join("");
  $("breakList").querySelectorAll(".break-row").forEach((row) => {
    row.addEventListener("click", () => {
      state.selectedBreakId = row.dataset.break;
      const br = sim.breaks.find((x) => x.break_id === state.selectedBreakId);
      if (br) seek(br.timestamp_sec);
      renderBreakList();
      renderInspector();
    });
  });
}

function renderSkipped() {
  const rows = (state.sim?.skipped_cues || [])
    .map(
      (s) => `<div class="skip-row"><span>${fmtTime(s.timestamp_sec)}</span><span>${escapeHtml(s.title)} — ${escapeHtml(s.reason)}</span></div>`
    )
    .join("");
  $("skippedList").innerHTML = rows || `<div class="skip-row"><span></span><span>No skipped cues.</span></div>`;
}

function packedBar(pod) {
  if (!pod.length) return `<p>No fill.</p>`;
  const total = pod.reduce((s, ad) => s + ad.duration_sec, 0) || 1;
  return `<div class="pod-bar">${pod
    .map((ad) => {
      const w = (ad.duration_sec / total) * 100;
      const color = CAT_COLORS[ad.category] || "#ccc";
      return `<div class="pod-seg" style="width:${w}%;background:${color}">${ad.duration_sec}s ${escapeHtml(ad.brand)}</div>`;
    })
    .join("")}</div>`;
}

function bidTable(bids) {
  const rows = bids
    .map(
      (b) => `<tr>
        <td>${escapeHtml(b.brand)}</td>
        <td>${escapeHtml(b.category)}</td>
        <td>${b.duration_sec ? `${b.duration_sec}s` : "—"}</td>
        <td>${b.raw_bid_cpm != null ? b.raw_bid_cpm.toFixed(2) : "—"}</td>
        <td>${b.adjusted_bid_cpm != null ? b.adjusted_bid_cpm.toFixed(2) : "—"}</td>
        <td>${b.attention_boost != null ? b.attention_boost.toFixed(2) : "—"}</td>
        <td>${b.pacing_multiplier != null ? b.pacing_multiplier.toFixed(2) : "—"}</td>
        <td>${escapeHtml(b.freq_cap_status)}</td>
        <td class="status-${escapeHtml(b.status)}">${escapeHtml(b.status)}</td>
        <td>${escapeHtml(b.reason)}</td>
      </tr>`
    )
    .join("");
  return `<div class="table-wrap"><table>
    <thead><tr><th>Brand</th><th>Category</th><th>Dur</th><th>Raw</th><th>Adj</th><th>Attn</th><th>Pace</th><th>Freq</th><th>Status</th><th>Reason</th></tr></thead>
    <tbody>${rows}</tbody>
  </table></div>`;
}

function latencyHtml(lat) {
  return `<div class="latency">
    <div>retrieval<br><strong>${lat.retrieval_ms.toFixed(2)} ms</strong></div>
    <div>scoring<br><strong>${lat.scoring_ms.toFixed(2)} ms</strong></div>
    <div>auction<br><strong>${lat.auction_ms.toFixed(2)} ms</strong></div>
    <div>pod packing<br><strong>${lat.pod_packing_ms.toFixed(2)} ms</strong></div>
    <div>total<br><strong>${lat.total_ms.toFixed(2)} ms</strong></div>
  </div>`;
}

function auctionInspector(auction, extra) {
  const sep = auction.competitive_separation
    ? `<span class="sep-ok">Competitive separation held — no rival brands share this pod.</span>`
    : `<span class="sep-bad">Competitive separation failed.</span>`;
  const json = JSON.stringify(auction.bid_request, null, 2);
  return `${extra || ""}
    <p>${sep} Fill ${(auction.fill_rate * 100).toFixed(0)}% · clearing eCPM $${auction.clearing_ecpm.toFixed(2)} · revenue ${money(auction.revenue_usd)}</p>
    ${packedBar(auction.packed_pod)}
    <h3>DSP bid waterfall</h3>
    ${bidTable(auction.bids)}
    <div class="copy-row"><h3>OpenRTB-style bid request</h3><button type="button" class="copy-json">Copy JSON</button></div>
    <pre class="bid-json">${escapeHtml(json)}</pre>
    <h3>Sub-100ms latency waterfall</h3>
    ${latencyHtml(auction.latency)}`;
}

function bindInspectorChrome(root) {
  const btn = root.querySelector(".copy-json");
  const pre = root.querySelector(".bid-json");
  if (btn && pre) {
    btn.addEventListener("click", async () => {
      await navigator.clipboard.writeText(pre.textContent || "");
      btn.textContent = "Copied";
      setTimeout(() => {
        btn.textContent = "Copy JSON";
      }, 1200);
    });
  }
}

function renderInspector() {
  const br = state.sim?.breaks.find((x) => x.break_id === state.selectedBreakId);
  const root = $("inspector");
  if (!br) {
    root.className = "inspector empty";
    root.textContent = "Select a triggered break to inspect the packed pod, DSP waterfall, OpenRTB request, and latency.";
    return;
  }
  root.className = "inspector";
  const extra = `<h3>${escapeHtml(br.break_id)} · ${fmtTime(br.timestamp_sec)} · ${br.pod_duration_sec}s pod</h3>
    <p>${escapeHtml(br.rationale)}</p>
    <p>${escapeHtml(br.duration_rationale)}</p>`;
  root.innerHTML = auctionInspector(br.auction, extra);
  bindInspectorChrome(root);
}

function seek(t) {
  const dur = state.episode?.duration_sec || 0;
  state.t = Math.max(0, Math.min(dur, t));
  $("scrubber").value = String(Math.floor(state.t));
  updateClock();
  renderTimeline();
  renderNowBeat();
  renderCharts();
}

function renderModelMetrics(metrics) {
  const cards = [
    ["Holdout Brier", metrics.completion_brier.toFixed(4)],
    ["Legacy Brier", metrics.completion_legacy_brier.toFixed(4)],
    ["Holdout ECE", metrics.completion_ece.toFixed(4)],
    ["Legacy ECE", metrics.completion_legacy_ece.toFixed(4)],
    ["Completion MAE", metrics.completion_mae.toFixed(4)],
    ["Churn MAE", metrics.churn_mae.toFixed(4)],
    ["Train rows", String(metrics.train_rows)],
    ["Holdout rows", String(metrics.holdout_rows)],
  ];
  $("modelMetrics").innerHTML = cards
    .map(([label, value]) => `<div class="kpi"><div class="label">${label}</div><div class="value">${value}</div></div>`)
    .join("");
}

function updateClock() {
  const dur = state.episode?.duration_sec || 0;
  $("clockLabel").textContent = `${fmtTime(state.t)} / ${fmtTime(dur)}`;
}

function tick(now) {
  if (state.playing && state.episode) {
    const dt = (now - state.lastTick) / 1000;
    const speed = Number($("speedSelect").value);
    seek(state.t + dt * speed);
    if (state.t >= state.episode.duration_sec) {
      state.playing = false;
      $("playBtn").textContent = "Play";
    }
  }
  state.lastTick = now;
  requestAnimationFrame(tick);
}

async function runPlayground(ev) {
  ev.preventDefault();
  const body = {
    episode_id: $("episodeSelect").value || "ep1-marooning",
    episode_phase: $("pgPhase").value,
    tension_score: Number($("pgTension").value),
    viewer_churn_risk: Number($("pgChurn").value),
    attention_index: Number($("pgAttention").value),
    break_fatigue: Number($("pgFatigue").value),
    pod_duration: Number($("pgPod").value),
    cliffhanger_type: "alliance_fracture",
    scene_context_tags: ["strategy", "alliance", "whisper"],
  };
  const auction = await api("/api/v1/auction/bid", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const root = $("playgroundResult");
  root.className = "inspector";
  root.innerHTML = auctionInspector(auction, `<h3>Live auction · ${escapeHtml(body.episode_phase)} · ${body.pod_duration}s pod</h3>`);
  bindInspectorChrome(root);
}

function bindUi() {
  $("runSimBtn").addEventListener("click", () => runSimulation().catch(showError));
  $("compareBtn").addEventListener("click", () => runCompare().catch(showError));
  $("episodeSelect").addEventListener("change", () => {
    runSimulation().then(runCompare).catch(showError);
  });
  $("policySelect").addEventListener("change", () => runSimulation().catch(showError));
  $("playBtn").addEventListener("click", () => {
    state.playing = !state.playing;
    $("playBtn").textContent = state.playing ? "Pause" : "Play";
  });
  $("scrubber").addEventListener("input", () => seek(Number($("scrubber").value)));
  $("playgroundForm").addEventListener("submit", (ev) => runPlayground(ev).catch(showError));
  ["ovYield", "ovChurn", "ovPod", "ovSpace", "ovLock", "pgTension", "pgChurn", "pgAttention", "pgFatigue"].forEach((id) => {
    $(id).addEventListener("input", syncSliderLabels);
  });
}

function showError(err) {
  console.error(err);
  $("episodeLogline").textContent = String(err);
}

async function boot() {
  bindUi();
  syncSliderLabels();
  await loadEpisodes();
  await Promise.all([
    loadBidders(),
    api("/api/v1/model").then(renderModelMetrics),
    runSimulation(),
  ]);
  await runCompare();
  requestAnimationFrame(tick);
}

boot().catch(showError);
