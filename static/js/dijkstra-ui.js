/**
 * SISTec GN NavSphere — Dijkstra Shortest Distance Finder UI.
 */

window.DijkstraUI = (function () {
  let lastRoute = null;
  let apiFn = null;
  let toastFn = null;
  let onNavigateMapFn = null;
  let onRouteSavedFn = null;

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function init(deps) {
    apiFn = deps.api;
    toastFn = deps.toast;
    onNavigateMapFn = deps.onNavigateMap;
    onRouteSavedFn = deps.onRouteSaved;

    const form = document.getElementById("dijkstra-form");
    const swapBtn = document.getElementById("dj-swap-btn");
    const saveBtn = document.getElementById("dj-save-route-btn");
    const showMapBtn = document.getElementById("dj-show-on-map-btn");

    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const fromVal = document.getElementById("dj-from").value;
        const toVal = document.getElementById("dj-to").value;
        const avoidStairs = document.getElementById("dj-avoid-stairs").checked;
        computeRoute(fromVal, toVal, avoidStairs);
      });
    }

    if (swapBtn) {
      swapBtn.addEventListener("click", () => {
        const fromSel = document.getElementById("dj-from");
        const toSel = document.getElementById("dj-to");
        const tmp = fromSel.value;
        fromSel.value = toSel.value;
        toSel.value = tmp;
      });
    }

    if (saveBtn) {
      saveBtn.addEventListener("click", saveCurrentRoute);
    }

    if (showMapBtn) {
      showMapBtn.addEventListener("click", () => {
        if (!lastRoute) return;
        window.CampusMap.setActiveRoute(lastRoute);
        if (onNavigateMapFn) onNavigateMapFn();
      });
    }

    document.querySelectorAll("[data-preset-from]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const f = btn.getAttribute("data-preset-from");
        const t = btn.getAttribute("data-preset-to");
        document.getElementById("dj-from").value = f;
        document.getElementById("dj-to").value = t;
        const avoidStairs = document.getElementById("dj-avoid-stairs").checked;
        computeRoute(f, t, avoidStairs);
      });
    });

    // Initial blank campus preview
    const previewSvg = document.getElementById("dj-preview-svg");
    if (previewSvg && window.CampusMap) {
      window.CampusMap.renderRoutePreview(previewSvg, null);
    }
  }

  function populateEndpoints(data) {
    const fromSel = document.getElementById("dj-from");
    const toSel = document.getElementById("dj-to");
    if (!fromSel || !toSel) return;

    const groups = new Map();
    (data.locations || []).forEach((loc) => {
      const key = loc.category + " — " + loc.building;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push({
        value: loc.id,
        label: `${loc.code}: ${loc.name} (${loc.floor})`,
      });
    });

    const boys = [];
    const girls = [];
    (data.hostel_rooms || []).forEach((r) => {
      const opt = {
        value: `ROOM:${r.room_number}`,
        label: `${r.room_number} — ${r.floor} (${r.status})`,
      };
      if (r.hostel_type === "Boys") boys.push(opt);
      else girls.push(opt);
    });
    if (boys.length) groups.set(`Boys Hostel Rooms (${boys.length} rooms)`, boys);
    if (girls.length) groups.set(`Girls Hostel Rooms (${girls.length} rooms)`, girls);

    [fromSel, toSel].forEach((sel, idx) => {
      sel.innerHTML = "";
      groups.forEach((opts, label) => {
        const og = document.createElement("optgroup");
        og.label = label;
        opts.forEach((o) => {
          const el = document.createElement("option");
          el.value = o.value;
          el.textContent = o.label;
          og.appendChild(el);
        });
        sel.appendChild(og);
      });
      if (idx === 0) sel.value = "LOC_GATE";
      if (idx === 1) sel.value = "LOC_FC101";
    });
  }

  async function computeRoute(fromId, toId, avoidStairs) {
    if (!fromId || !toId) {
      if (toastFn) toastFn("Select both starting point and destination.", "error");
      return;
    }

    const summaryCard = document.getElementById("dj-summary-card");
    if (summaryCard) {
      summaryCard.innerHTML = `<p class="muted">Running Dijkstra&apos;s shortest-path algorithm...</p>`;
    }

    try {
      const res = await apiFn("/api/route", {
        method: "POST",
        body: JSON.stringify({
          from: fromId,
          to: toId,
          avoid_stairs: Boolean(avoidStairs),
        }),
      });
      lastRoute = res.route;
      renderResult(lastRoute);
    } catch (err) {
      if (summaryCard) {
        summaryCard.innerHTML = `<div class="form-alert">${esc(err.message)}</div>`;
      }
      if (toastFn) toastFn(err.message, "error");
    }
  }

  function renderResult(route) {
    const summaryCard = document.getElementById("dj-summary-card");
    const saveBtn = document.getElementById("dj-save-route-btn");
    const showMapBtn = document.getElementById("dj-show-on-map-btn");
    const previewSvg = document.getElementById("dj-preview-svg");
    const previewTag = document.getElementById("dj-preview-tag");
    const traceBody = document.getElementById("dj-trace-body");
    const traceCount = document.getElementById("dj-trace-count");

    if (saveBtn) saveBtn.classList.remove("hidden");
    if (showMapBtn) showMapBtn.classList.remove("hidden");
    if (previewTag) previewTag.textContent = `${route.total_distance_m} m • ${route.walk_time_display}`;

    const stepsHtml = (route.steps || [])
      .map(
        (s) => `
        <li class="step-row step-${esc(s.kind)}">
          <div class="step-left">
            <span class="step-num">${s.step_number}</span>
            <div>
              <strong>${esc(s.instruction)}</strong>
              <div class="muted">Floor: ${esc(s.floor)} &bull; Cumulative: ${s.cumulative_m} m</div>
            </div>
          </div>
          <span class="step-dist">${s.distance_m > 0 ? `+${s.distance_m} m` : "Done"}</span>
        </li>
      `
      )
      .join("");

    const accessNoteHtml = route.accessibility_note
      ? `<div class="form-alert" style="background:#fffbeb;border-color:#fde68a;color:#92400e;">${esc(route.accessibility_note)}</div>`
      : "";

    if (summaryCard) {
      summaryCard.innerHTML = `
        <div class="card-head">
          <h3>Shortest Path Found</h3>
          <span class="pill pill-green">Dijkstra Optimal</span>
        </div>
        <p style="margin:0 0 10px;">
          <strong>From:</strong> ${esc(route.from.label)}<br/>
          <strong>To:</strong> ${esc(route.to.label)}
        </p>
        ${accessNoteHtml}
        <div class="dj-metrics">
          <div class="dj-metric"><small>Total Distance</small><strong>${route.total_distance_m} m</strong></div>
          <div class="dj-metric"><small>Walking Time</small><strong>${esc(route.walk_time_display)}</strong></div>
          <div class="dj-metric"><small>Nodes Traversed</small><strong>${route.node_count}</strong></div>
          <div class="dj-metric"><small>Floor Changes</small><strong>${route.stairs_count} stairs${route.elevator_used ? " + Lift" : ""}</strong></div>
        </div>
        <h4 style="margin:0 0 10px;color:var(--navy);">Turn-by-Turn Walking Directions</h4>
        <ol class="steps-timeline">${stepsHtml}</ol>
      `;
    }

    if (previewSvg && window.CampusMap) {
      window.CampusMap.renderRoutePreview(previewSvg, route);
    }

    const traceRows = (route.algorithm_trace || [])
      .map(
        (t) => `
        <tr>
          <td>#${t.step}</td>
          <td><strong>${esc(t.settled_name)}</strong> <small class="muted">(${esc(t.settled_node)})</small></td>
          <td><strong>${t.distance_m} m</strong></td>
          <td>${t.relaxed && t.relaxed.length ? esc(t.relaxed.join(" | ")) : "<span class='muted'>None</span>"}</td>
        </tr>
      `
      )
      .join("");

    if (traceCount) traceCount.textContent = `${(route.algorithm_trace || []).length} settled nodes`;
    if (traceBody) {
      traceBody.innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>Step</th>
              <th>Settled Graph Node</th>
              <th>Min Dist (m)</th>
              <th>Relaxed Neighbors</th>
            </tr>
          </thead>
          <tbody>${traceRows}</tbody>
        </table>
      `;
    }
  }

  async function saveCurrentRoute() {
    if (!lastRoute) return;
    try {
      await apiFn("/api/saved-routes", {
        method: "POST",
        body: JSON.stringify({
          from_id: lastRoute.from.ref_id,
          from_label: lastRoute.from.label,
          to_id: lastRoute.to.ref_id,
          to_label: lastRoute.to.label,
          distance_m: lastRoute.total_distance_m,
          walk_minutes: lastRoute.walk_time_minutes,
          avoid_stairs: lastRoute.avoid_stairs,
        }),
      });
      if (toastFn) toastFn("Shortest route saved to your SQLite account!", "success");
      if (onRouteSavedFn) onRouteSavedFn();
    } catch (err) {
      if (toastFn) toastFn(err.message, "error");
    }
  }

  function routeTo(fromId, toId) {
    const fromSel = document.getElementById("dj-from");
    const toSel = document.getElementById("dj-to");
    if (fromSel && fromId) fromSel.value = fromId;
    if (toSel && toId) toSel.value = toId;
    const avoidStairs = document.getElementById("dj-avoid-stairs")?.checked || false;
    computeRoute(fromSel ? fromSel.value : fromId, toSel ? toSel.value : toId, avoidStairs);
  }

  return {
    init,
    populateEndpoints,
    computeRoute,
    routeTo,
  };
})();
