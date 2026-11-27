(() => {
  "use strict";
  const summary = JSON.parse(
    document.getElementById("study-summary").textContent,
  );
  const state = {
    pattern: "recurring",
    cohort: 1,
    policy: "point",
    scale: 1,
    inspected: null,
    manual: false,
    repeat: 0,
    request: 0,
  };
  const labels = {
    streaming: "Streaming",
    recurring: "Recurring",
    rotating: "Rotating hot set",
    "long-tail": "Long tail",
  };
  const traceCache = new Map();
  let data,
    listeners,
    trace,
    frame,
    playing = false,
    traceGeneration = 0;
  let motion = !matchMedia("(prefers-reduced-motion: reduce)").matches;
  try {
    if (localStorage.getItem("retrieval-motion") === "off") motion = false;
  } catch {
    /* The preference can remain session-only. */
  }
  document.documentElement.dataset.motion = motion ? "on" : "off";
  const $ = (id) => document.getElementById(id);
  const ns = (value) =>
    value < 1e6
      ? `${(value / 1000).toFixed(2)} µs`
      : `${(value / 1e6).toFixed(2)} ms`;
  const spokenTime = (value) =>
    value < 1e6
      ? `${(value / 1000).toFixed(2)} microseconds`
      : `${(value / 1e6).toFixed(2)} milliseconds`;
  const percent = (value) => `${(100 * value).toFixed(1)}%`;
  const designName = (id) => {
    const d = data.designs.find((row) => row.id === id);
    return `${d.ranker === "bm25" ? "BM25" : "TF-IDF"} · ${d.chunk ? `${d.chunk}-token units` : "whole document"} · top ${d.depth} · ${d.cache ? "LRU" : "no cache"}`;
  };
  const windowId = () =>
    `test-${String(state.cohort).padStart(2, "0")}-${state.pattern}`;
  const points = () =>
    data.points.filter((row) => row.window_id === windowId());
  const budget = () => summary.reference_budget_ns * state.scale;

  function select(rows, factor) {
    return rows
      .filter((row) => row.predicted_p95_ns * factor <= budget())
      .sort(
        (a, b) =>
          b.predicted_recall - a.predicted_recall ||
          a.predicted_p95_ns - b.predicted_p95_ns ||
          a.design_id.localeCompare(b.design_id),
      )[0];
  }

  function selected() {
    return select(
      points(),
      state.policy === "conservative" ? summary.upper_factor : 1,
    );
  }

  function toast(message) {
    $("notice").textContent = message;
    $("notice").hidden = false;
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => {
      $("notice").hidden = true;
    }, 2400);
  }

  function stopTrace() {
    cancelAnimationFrame(frame);
    playing = false;
    const button = $("trace-play");
    if (button) {
      button.setAttribute("aria-pressed", "false");
      button.querySelector("span").textContent = "Play trace";
    }
  }

  function reflectControls() {
    for (const [name, value] of Object.entries({
      pattern: state.pattern,
      cohort: state.cohort,
      policy: state.policy,
      repeat: state.repeat,
    })) {
      document.querySelectorAll(`input[name="${name}"]`).forEach((input) => {
        input.checked = input.value === String(value);
      });
    }
    $("budget").value = (100 * Math.log(state.scale / 0.01)) / Math.log(400);
    $("budget-value").textContent = ns(budget());
    $("budget").setAttribute(
      "aria-valuetext",
      `${spokenTime(budget())}, ${state.scale.toFixed(2)} times the reference budget`,
    );
    document
      .querySelectorAll("[data-budget]")
      .forEach((button) =>
        button.setAttribute(
          "aria-pressed",
          String(Math.abs(Number(button.dataset.budget) - state.scale) < 0.001),
        ),
      );
    const design = data.designs.find((row) => row.id === state.inspected);
    for (const name of ["ranker", "chunk", "depth", "cache"]) {
      document.querySelectorAll(`input[name="${name}"]`).forEach((input) => {
        input.checked = input.value === String(design[name]);
      });
    }
  }

  function renderSelection(choice, alternative) {
    const row = choice || alternative;
    const d = data.designs.find((design) => design.id === row.design_id);
    document.querySelector(".selection-panel").dataset.designId = row.design_id;
    document.querySelector(".selection-panel").dataset.accepted = String(
      Boolean(choice),
    );
    $("selection-status").textContent = choice
      ? "Accepted by this selection rule"
      : "No forecast-feasible design";
    $("selection-title").textContent =
      `${d.ranker === "bm25" ? "BM25" : "TF-IDF"} / ${d.chunk ? `${d.chunk}-token units` : "whole document"}`;
    $("selection-explainer").textContent = choice
      ? `Chosen for estimated recall within the ${ns(budget())} constraint.`
      : "The fastest forecast alternative is shown for inspection. It was declined at this budget.";
    $("selection-stack").innerHTML =
      `<div class="selected-layer"><span>Retrieval depth</span><strong>Top ${d.depth} documents</strong></div><div class="selected-layer"><span>Reuse policy</span><strong>${d.cache ? "128-entry LRU" : "Cache off"}</strong></div>`;
    const factor = state.policy === "conservative" ? summary.upper_factor : 1;
    $("forecast-number").textContent = ns(row.predicted_p95_ns * factor);
    $("forecast-label").textContent =
      state.policy === "conservative"
        ? "Upper forecast p95"
        : "Point forecast p95";
    $("measured-number").textContent = ns(row.actual_p95_ns);
    $("recall-number").textContent = percent(row.actual_recall);
    $("bound-number").textContent = `${summary.upper_factor.toFixed(2)}×`;
    $("selection-verdict").textContent = !choice
      ? "Declined. The upper estimate is an empirical guard, not a guarantee."
      : row.actual_p95_ns > budget()
        ? `The forecast accepted it, but measured p95 exceeded the budget by ${ns(row.actual_p95_ns - budget())}.`
        : `Measured p95 stayed within this window’s budget. The three repeats ranged from ${ns(row.p95_min_ns)} to ${ns(row.p95_max_ns)}.`;
  }

  function renderFrontier(rows) {
    const low = Math.min(...rows.map((r) => r.actual_p95_ns)) / 1.6;
    const high = Math.max(...rows.map((r) => r.actual_p95_ns)) * 1.6;
    const logLow = Math.log(low),
      span = Math.log(high) - logLow;
    const x = (value) =>
      ((Math.log(Math.max(value, low)) - logLow) / span) * 1000;
    const y = (value) => 1000 - 1000 * value;
    const frontier = data.frontiers[windowId()];
    const line = rows
      .filter((r) => frontier.includes(r.design_id))
      .sort((a, b) => a.actual_p95_ns - b.actual_p95_ns);
    const highlighted = rows.find((r) => r.design_id === state.inspected);
    let svg = [250, 500, 750]
      .map(
        (value) =>
          `<line x1="0" x2="1000" y1="${value}" y2="${value}" stroke="#d6cbd0" stroke-width="1" vector-effect="non-scaling-stroke"/>`,
      )
      .join("");
    svg += `<path d="${line.map((r, i) => `${i ? "L" : "M"}${x(r.actual_p95_ns)},${y(r.actual_recall)}`).join(" ")}" stroke="#93818a" fill="none" stroke-width="1.5" vector-effect="non-scaling-stroke"/>`;
    svg += `<line x1="${x(highlighted.p95_min_ns)}" x2="${x(highlighted.p95_max_ns)}" y1="${y(highlighted.actual_recall)}" y2="${y(highlighted.actual_recall)}" stroke="#84243d" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
    const ordered = [...rows].sort(
      (a, b) =>
        Number(a.design_id === state.inspected) -
        Number(b.design_id === state.inspected),
    );
    svg += ordered
      .map((r) => {
        const d = data.designs.find((design) => design.id === r.design_id),
          active = r.design_id === state.inspected;
        const color = active ? "#84243d" : "#706269";
        return `<g data-design="${r.design_id}"><circle cx="${x(r.actual_p95_ns)}" cy="${y(r.actual_recall)}" r="24" fill="transparent"/><circle cx="${x(r.actual_p95_ns)}" cy="${y(r.actual_recall)}" r="${active ? 15 : 10}" stroke="${color}" fill="${d.cache ? "#f2ecef" : color}" stroke-width="${active ? 3 : 1.5}" vector-effect="non-scaling-stroke"/></g>`;
      })
      .join("");
    $("frontier-svg").innerHTML = svg;
    $("x-low").textContent = ns(low);
    $("x-mid").textContent = ns(Math.sqrt(low * high));
    $("x-high").textContent = ns(high);
    const fraction = Math.max(
      0,
      Math.min(1, (Math.log(budget()) - logLow) / span),
    );
    $("budget-marker").style.left = `${100 * fraction}%`;
    $("budget-marker").querySelector("span").textContent =
      budget() < low ? "Budget ←" : budget() > high ? "Budget →" : "Budget";
    $("budget-marker").querySelector("span").style.transform =
      fraction > 0.85
        ? "translate(-100%, -100%)"
        : fraction < 0.15
          ? "translate(0, -100%)"
          : "translate(-50%, -100%)";
    $("frontier-description").textContent =
      `${rows.length} measured designs; ${frontier.length} nondominated designs in this window, including ties. The highlighted design’s line spans all three measured p95 values. Inspect designs with the composition controls or data table.`;
    $("design-table-caption").textContent =
      `${labels[state.pattern]}, cohort ${state.cohort}. Actual p95 is the median of three repeats; forecast is the unmultiplied point estimate.`;
    $("design-table-body").innerHTML = rows
      .map(
        (r) =>
          `<tr aria-current="${r.design_id === state.inspected}"><td>${designName(r.design_id)}</td><td>${ns(r.predicted_p95_ns)}</td><td>${ns(r.actual_p95_ns)}</td><td>${percent(r.actual_recall)}</td><td>${frontier.includes(r.design_id) ? "Yes" : "No"}</td><td><button data-inspect="${r.design_id}" aria-label="Inspect ${designName(r.design_id)}">Inspect</button></td></tr>`,
      )
      .join("");
  }

  async function renderTrace() {
    const generation = ++traceGeneration;
    stopTrace();
    const id = windowId();
    trace = null;
    $("trace-play").disabled = true;
    $("request-index").disabled = true;
    $("trace-description").textContent =
      "Loading this window’s recorded timings…";
    try {
      if (!traceCache.has(id)) {
        const response = await fetch(
          `traces/${id}.json?v=${summary.data_version}`,
        );
        if (!response.ok)
          throw new Error(`Result file returned ${response.status}`);
        traceCache.set(id, await response.json());
      }
      if (generation !== traceGeneration) return;
      trace = traceCache
        .get(id)
        .find(
          (row) =>
            row.design_id === state.inspected && row.repeat === state.repeat,
        );
      $("trace-play").disabled = false;
      $("request-index").disabled = false;
      const maximum = Math.max(...trace.nanoseconds);
      $("request-svg").innerHTML = trace.nanoseconds
        .map((value, i) => {
          const height = Math.max(
            3,
            (144 * Math.log1p(value)) / Math.log1p(maximum),
          );
          return `<rect x="${(i * 1000) / 128}" y="${150 - height}" width="${1000 / 128 - 2}" height="${height}" fill="${trace.hits[i] ? "#93818a" : "#84243d"}"/>`;
        })
        .join("");
      $("trace-description").textContent =
        `${trace.hits.filter(Boolean).length} cached requests, ${128 - trace.hits.filter(Boolean).length} fresh searches. Bar height uses a logarithmic time scale; burgundy marks a fresh search. ${designName(state.inspected)}. Repeat ${state.repeat + 1}.`;
      updateRequest();
    } catch (error) {
      if (generation !== traceGeneration) return;
      trace = null;
      $("request-svg").innerHTML = "";
      $("trace-description").textContent =
        "This timing file could not load. Use the retry button to fetch it again.";
      const retry = document.createElement("button");
      retry.textContent = "Retry timing file";
      retry.addEventListener("click", renderTrace, { once: true });
      $("trace-description").append(" ", retry);
    }
  }

  function updateRequest() {
    if (!trace) return;
    const window = data.windows.find((row) => row.window_id === windowId());
    const queryId = window.query_ids[state.request];
    const meta = data.query_features[queryId];
    $("request-index").value = state.request;
    $("request-index").setAttribute(
      "aria-valuetext",
      `Request ${state.request + 1}, query ${queryId}, ${trace.hits[state.request] ? "cache hit" : "fresh search"}, ${spokenTime(trace.nanoseconds[state.request])}`,
    );
    $("playhead").style.setProperty(
      "--playhead",
      `${(state.request / 127) * Math.max(0, $("request-plot").clientWidth - 2)}px`,
    );
    $("request-readout").innerHTML =
      `<span>Request <strong>${state.request + 1} / 128</strong></span><span>SciFact query <strong>${queryId}</strong> · ${meta.tokens} tokens</span><span><strong>${trace.hits[state.request] ? "Cache hit" : "Fresh search"}</strong> · ${ns(trace.nanoseconds[state.request])}</span>`;
  }

  function render() {
    if (!data) return;
    stopTrace();
    const rows = points(),
      choice = selected();
    const alternative = [...rows].sort(
      (a, b) =>
        a.predicted_p95_ns - b.predicted_p95_ns ||
        a.design_id.localeCompare(b.design_id),
    )[0];
    if (!state.manual || !state.inspected)
      state.inspected = (choice || alternative).design_id;
    reflectControls();
    renderSelection(choice, alternative);
    renderFrontier(rows);
    const inspected = rows.find((row) => row.design_id === state.inspected);
    $("inspected-note").textContent =
      `Inspecting ${designName(state.inspected)}. Measured ${ns(inspected.actual_p95_ns)} p95, ${percent(inspected.actual_recall)} recall. ${choice?.design_id === state.inspected ? "This is the selector’s accepted design." : "This inspection does not change the selector’s decision."}`;
    renderTrace();
  }

  function inspect(id, keepTableFocus = false) {
    state.inspected = id;
    state.manual = true;
    render();
    if (keepTableFocus) $("design-table-body").querySelector(`[data-inspect="${id}"]`)?.focus({ preventScroll: true });
  }

  function exportPayload() {
    const choice = selected();
    const alternative = [...points()].sort(
      (a, b) =>
        a.predicted_p95_ns - b.predicted_p95_ns ||
        a.design_id.localeCompare(b.design_id),
    )[0];
    const row = choice || alternative;
    return {
      application: "Retrieval Design Studio",
      source: summary.repo,
      scope: "saved local SciFact retrieval measurements",
      window_id: windowId(),
      policy: state.policy,
      budget_ns: budget(),
      accepted: Boolean(choice),
      role: choice ? "selected" : "declined_fastest_alternative",
      design: data.designs.find((d) => d.id === row.design_id),
      measurement: row,
      calibration_multiplier: summary.upper_factor,
      warning: "Empirical replay, not a latency guarantee or new benchmark.",
    };
  }

  function bind() {
    listeners?.abort();
    listeners = new AbortController();
    const on = (element, event, handler) =>
      element.addEventListener(
        event,
        (event) => {
          if (!$("ui-content").isContentEditable) handler(event);
        },
        { signal: listeners.signal },
      );
    $("motion-toggle").textContent = `Motion: ${motion ? "on" : "off"}`;
    $("motion-toggle").setAttribute("aria-pressed", String(motion));
    on($("motion-toggle"), "click", () => {
      motion = !motion;
      document.documentElement.dataset.motion = motion ? "on" : "off";
      $("motion-toggle").textContent = `Motion: ${motion ? "on" : "off"}`;
      $("motion-toggle").setAttribute("aria-pressed", String(motion));
      try {
        localStorage.setItem("retrieval-motion", motion ? "on" : "off");
      } catch {
        /* Session-only preference. */
      }
      if (!motion) {
        stopTrace();
        $("rack-stage").classList.remove("playing");
      }
    });
    on($("studio-app"), "change", (event) => {
      const input = event.target;
      if (["pattern", "cohort", "policy"].includes(input.name)) {
        state[input.name] =
          input.name === "cohort" ? Number(input.value) : input.value;
        state.manual = false;
      } else if (input.name === "repeat") state.repeat = Number(input.value);
      else if (["ranker", "chunk", "depth", "cache"].includes(input.name)) {
        const current = {
          ...data.designs.find((d) => d.id === state.inspected),
        };
        current[input.name] =
          input.name === "ranker" ? input.value : Number(input.value);
        state.inspected = data.designs.find((d) =>
          ["ranker", "chunk", "depth", "cache"].every(
            (key) => d[key] === current[key],
          ),
        ).id;
        state.manual = true;
      } else return;
      render();
    });
    on($("budget"), "input", (event) => {
      state.scale = 0.01 * 400 ** (Number(event.target.value) / 100);
      state.manual = false;
      render();
    });
    document.querySelectorAll("[data-budget]").forEach((button) =>
      on(button, "click", () => {
        state.scale = Number(button.dataset.budget);
        state.manual = false;
        render();
      }),
    );
    on($("frontier-svg"), "click", (event) => {
      const target = event.target.closest("[data-design]");
      if (target) inspect(target.dataset.design);
    });
    on($("design-table-body"), "click", (event) => {
      const target = event.target.closest("[data-inspect]");
      if (target) inspect(target.dataset.inspect, true);
    });
    on($("table-toggle"), "click", () => {
      const open = $("design-table-wrap").hidden;
      $("design-table-wrap").hidden = !open;
      $("table-toggle").setAttribute("aria-expanded", String(open));
      $("table-toggle").textContent = open
        ? "Hide data table"
        : "Show data table";
    });
    on($("inspect-selected"), "click", () => {
      state.manual = false;
      render();
    });
    on($("request-index"), "input", (event) => {
      stopTrace();
      state.request = Number(event.target.value);
      updateRequest();
    });
    on(window, "resize", updateRequest);
    on($("trace-play"), "click", () => {
      if (playing) {
        stopTrace();
        return;
      }
      if (!trace) return;
      if (
        matchMedia("(prefers-reduced-motion: reduce)").matches ||
        document.documentElement.dataset.motion === "off"
      ) {
        state.request =
          state.request === 127 ? 0 : Math.min(127, state.request + 1);
        updateRequest();
        toast("Motion is off. The request control remains available.");
        return;
      }
      playing = true;
      $("trace-play").setAttribute("aria-pressed", "true");
      $("trace-play").querySelector("span").textContent = "Pause trace";
      const start = performance.now();
      function step(now) {
        state.request = Math.min(127, Math.floor(((now - start) / 6000) * 128));
        updateRequest();
        if (state.request === 127) stopTrace();
        else frame = requestAnimationFrame(step);
      }
      frame = requestAnimationFrame(step);
    });
    on($("rack-replay"), "click", () => {
      if (
        matchMedia("(prefers-reduced-motion: reduce)").matches ||
        document.documentElement.dataset.motion === "off"
      ) {
        toast("Motion is off. All four layers are shown.");
        return;
      }
      $("rack-stage").classList.remove("playing");
      requestAnimationFrame(() =>
        requestAnimationFrame(() => {
          $("rack-stage").classList.add("playing");
        }),
      );
      setTimeout(() => $("rack-stage")?.classList.remove("playing"), 3200);
    });
    on($("copy-design"), "click", async () => {
      try {
        await navigator.clipboard.writeText(
          JSON.stringify(exportPayload(), null, 2),
        );
        toast("Design and evidence copied.");
      } catch {
        toast("Clipboard access was blocked. Save JSON instead.");
      }
    });
    on($("export-design"), "click", () => {
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(exportPayload(), null, 2)], {
          type: "application/json",
        }),
      );
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `retrieval-design-${windowId()}.json`;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast("Decision JSON download started.");
    });
  }

  async function load() {
    try {
      const response = await fetch(`data.json?v=${summary.data_version}`);
      if (!response.ok)
        throw new Error(`Result file returned ${response.status}`);
      data = await response.json();
      if (
        data.designs.length !== 24 ||
        data.windows.length !== 24 ||
        data.points.length !== 576
      )
        throw new Error("Incomplete result data");
      $("load-state").hidden = true;
      $("studio-app").hidden = false;
      bind();
      render();
      if (motion && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        $("rack-stage").classList.add("playing");
        setTimeout(() => $("rack-stage")?.classList.remove("playing"), 3200);
      }
    } catch (error) {
      $("load-state").innerHTML =
        "<strong>The measured results could not load.</strong><p>Check your connection, then retry the local result files.</p><button type='button'>Retry results</button>";
      $("load-state")
        .querySelector("button")
        .addEventListener("click", load, { once: true });
    }
  }
  document.addEventListener("ui-content-restored", () => {
    if (data) {
      bind();
      render();
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stopTrace();
  });
  document.addEventListener("click", () => {
    if (document.documentElement.dataset.motion === "off") stopTrace();
  });
  load();
})();
