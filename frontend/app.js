(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";

  let state = null;
  let ws = null;
  let leftTab = "demand";
  let rightTab = "orders";
  let activeTool = "inspect";
  let selectedOrderId = null;
  let agentFilter = "ALL";

  const el = (id) => document.getElementById(id);

  function svgEl(tag, attrs = {}) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, String(v));
    }
    return node;
  }

  async function apiPost(path, body = {}) {
    const resp = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return resp.json();
  }

  function connectWebSocket() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${proto}//${location.host}/ws`);
    ws.onopen = () => {
      el("ws-dot").classList.remove("offline");
    };
    ws.onmessage = (evt) => {
      state = JSON.parse(evt.data);
      render();
    };
    ws.onclose = () => {
      el("ws-dot").classList.add("offline");
      setTimeout(connectWebSocket, 1500);
    };
  }

  async function fetchInitialState() {
    const resp = await fetch("/api/state");
    state = await resp.json();
    render();
  }

  function render() {
    if (!state) return;
    renderHeader();
    renderKPIs();
    renderMap();
    renderLeftPanel();
    renderRightPanel();
    renderAgentStrip();
  }

  function renderHeader() {
    el("sim-time").textContent = state.sim_time_str;
    el("sim-tick").textContent = `T+${state.tick}`;
    el("scenario-select").value = state.scenario_id;

    const pauseBtn = el("btn-play-pause");
    pauseBtn.textContent = state.paused ? "Resume" : "Pause";

    document.querySelectorAll(".speed-btn").forEach((b) => {
      b.classList.toggle("active", Number(b.dataset.speed) === state.speed);
    });

    const modeBtn = el("btn-mode");
    const modeLbl = el("mode-label");
    if (state.autonomous_mode) {
      modeBtn.classList.add("autonomous");
      modeBtn.classList.remove("manual");
      modeLbl.textContent = "Autonomous AI";
    } else {
      modeBtn.classList.remove("autonomous");
      modeBtn.classList.add("manual");
      modeLbl.textContent = "HITL Approval";
    }
  }

  function renderKPIs() {
    const m = state.metrics;
    el("kpi-active").textContent = m.active_orders;
    el("kpi-pending").textContent = `${m.pending_approval_orders} awaiting approval`;
    el("kpi-delivered").textContent = m.delivered_orders;
    el("kpi-served").textContent = `${m.people_served.toLocaleString()} people assisted`;
    el("kpi-compliance").textContent = `${m.safe_route_compliance_pct}%`;
    el("kpi-avg-eta").textContent = `Avg ETA: ${m.avg_eta_minutes}m`;
    el("kpi-needs").textContent = `${m.critical_needs_met_pct}%`;
    el("kpi-fleet").textContent = `Fleet Util: ${m.fleet_utilization_pct}%`;
    el("kpi-blocked").textContent = m.blocked_corridors;
    el("kpi-hazards").textContent = `${m.active_hazards} active hazards`;
    el("kpi-reroutes").textContent = m.total_reroutes;
  }

  function renderAgentStrip() {
    const recentSenders = new Set(state.agent_messages.slice(0, 6).map((m) => m.sender));
    document.querySelectorAll(".agent-node").forEach((node) => {
      node.classList.toggle("active-pulse", recentSenders.has(node.dataset.agent));
    });
  }

  function renderMap() {
    const nodesById = Object.fromEntries(state.nodes.map((n) => [n.id, n]));
    const weatherLayer = el("layer-weather");
    const edgesLayer = el("layer-edges");
    const routesLayer = el("layer-routes");
    const nodesLayer = el("layer-nodes");
    const vehiclesLayer = el("layer-vehicles");

    weatherLayer.innerHTML = "";
    edgesLayer.innerHTML = "";
    routesLayer.innerHTML = "";
    nodesLayer.innerHTML = "";
    vehiclesLayer.innerHTML = "";

    // 1. Weather / Hazard Cells
    for (const w of state.weather_cells) {
      let gradId = "grad-flood";
      let ringColor = "#38bdf8";
      if (w.hazard_type === "CYCLONE_WIND") {
        gradId = "grad-cyclone";
        ringColor = "#a855f7";
      } else if (w.hazard_type === "LANDSLIDE" || w.hazard_type === "BRIDGE_WASHOUT") {
        gradId = "grad-landslide";
        ringColor = "#fb923c";
      } else if (w.hazard_type === "GRID_OUTAGE") {
        gradId = "grad-outage";
        ringColor = "#f43f5e";
      }

      const g = svgEl("g");
      g.appendChild(svgEl("circle", { cx: w.x, cy: w.y, r: w.radius, fill: `url(#${gradId})` }));
      g.appendChild(
        svgEl("circle", {
          cx: w.x,
          cy: w.y,
          r: w.radius,
          fill: "none",
          stroke: ringColor,
          "stroke-width": 1.2,
          "stroke-dasharray": "5 5",
          opacity: 0.7,
        })
      );
      const lbl = svgEl("text", {
        x: w.x,
        y: w.y - w.radius + 14,
        "text-anchor": "middle",
        fill: ringColor,
        "font-size": 10,
        "font-weight": 700,
      });
      lbl.textContent = `${w.name} (${Math.round(w.severity * 100)}%)`;
      g.appendChild(lbl);
      weatherLayer.appendChild(g);
    }

    // 2. Road Edges
    for (const edge of state.edges) {
      const n1 = nodesById[edge.source];
      const n2 = nodesById[edge.target];
      if (!n1 || !n2) continue;

      let stroke = "#334d70";
      let width = edge.road_type === "HIGHWAY" ? 3.8 : 2.5;
      let dash = "";

      if (edge.is_closed) {
        stroke = "#f43f5e";
        dash = "7 5";
      } else if (edge.hazard_level >= 0.45) {
        stroke = "#f97316";
      } else if (edge.hazard_level >= 0.2) {
        stroke = "#f59e0b";
      }

      const hitLine = svgEl("line", {
        x1: n1.x,
        y1: n1.y,
        x2: n2.x,
        y2: n2.y,
        stroke: "transparent",
        "stroke-width": 14,
        style: "cursor:pointer",
      });

      const visLine = svgEl("line", {
        x1: n1.x,
        y1: n1.y,
        x2: n2.x,
        y2: n2.y,
        stroke,
        "stroke-width": width,
        "stroke-linecap": "round",
        ...(dash ? { "stroke-dasharray": dash } : {}),
        opacity: edge.is_closed ? 0.9 : 0.85,
      });

      const showTip = (ev) => {
        const tip = el("map-tooltip");
        tip.innerHTML = `
          <strong>${edge.name}</strong> (${edge.road_type})<br/>
          Distance: ${edge.distance_km} km | Hazard: ${Math.round(edge.hazard_level * 100)}%<br/>
          Status: <span style="color:${edge.is_closed ? "#f43f5e" : "#10b981"}">${edge.is_closed ? "CLOSED" : "OPEN"}</span>
          ${edge.hazard_reason ? `<br/>Reason: ${edge.hazard_reason}` : ""}
          <br/><em>Click road to ${edge.manual_closed ? "reopen" : "close"}</em>
        `;
        tip.classList.remove("hidden");
        positionTooltip(ev);
      };
      const hideTip = () => el("map-tooltip").classList.add("hidden");

      hitLine.addEventListener("mouseenter", showTip);
      hitLine.addEventListener("mousemove", positionTooltip);
      hitLine.addEventListener("mouseleave", hideTip);
      hitLine.addEventListener("click", (ev) => {
        if (activeTool !== "inspect") return;
        ev.stopPropagation();
        apiPost(`/api/edge/${edge.id}/toggle`);
      });

      edgesLayer.appendChild(visLine);
      edgesLayer.appendChild(hitLine);

      if (edge.is_closed) {
        const mx = (n1.x + n2.x) / 2;
        const my = (n1.y + n2.y) / 2;
        const badge = svgEl("circle", { cx: mx, cy: my, r: 7, fill: "#1f0910", stroke: "#f43f5e", "stroke-width": 1.5 });
        const xTxt = svgEl("text", { x: mx, y: my + 3.5, "text-anchor": "middle", fill: "#f43f5e", "font-size": 10, "font-weight": 800 });
        xTxt.textContent = "×";
        edgesLayer.appendChild(badge);
        edgesLayer.appendChild(xTxt);
      }
    }

    // 3. Active & Selected Routes
    const visibleOrders = state.orders.filter(
      (o) => o.route_plan && (o.status === "IN_TRANSIT" || o.status === "PENDING_APPROVAL" || o.id === selectedOrderId)
    );
    for (const order of visibleOrders) {
      const rp = order.route_plan;
      if (!rp || rp.node_path.length < 2) continue;
      const pts = rp.node_path
        .map((nid) => nodesById[nid])
        .filter(Boolean)
        .map((n) => `${n.x},${n.y}`)
        .join(" ");
      const isSelected = order.id === selectedOrderId;
      const color = rp.uses_air_corridor ? "#a78bfa" : isSelected ? "#facc15" : "#38bdf8";

      routesLayer.appendChild(
        svgEl("polyline", {
          points: pts,
          fill: "none",
          stroke: color,
          "stroke-width": isSelected ? 4.2 : 2.8,
          "stroke-dasharray": "9 5",
          class: "route-flow",
          opacity: isSelected ? 1 : 0.78,
        })
      );
    }

    // 4. Nodes (Suppliers, Demand Zones, Hubs, Junctions)
    const dzByNode = Object.fromEntries(state.demand_zones.map((z) => [z.node_id, z]));
    const supByNode = Object.fromEntries(state.suppliers.map((s) => [s.node_id, s]));

    for (const n of state.nodes) {
      const g = svgEl("g", { style: "cursor:pointer" });
      const dz = dzByNode[n.id];
      const sup = supByNode[n.id];

      let fill = "#1e293b";
      let stroke = "#64748b";
      let r = 6;

      if (sup) {
        fill = sup.status === "ISOLATED" ? "#450a0a" : "#064e3b";
        stroke = sup.status === "ISOLATED" ? "#f43f5e" : "#10b981";
        r = 9;
        g.appendChild(svgEl("rect", { x: n.x - 9, y: n.y - 9, width: 18, height: 18, rx: 4, fill, stroke, "stroke-width": 2 }));
      } else if (dz) {
        const urgColor =
          dz.urgency === "CRITICAL" ? "#f43f5e" : dz.urgency === "HIGH" ? "#f59e0b" : dz.urgency === "MODERATE" ? "#38bdf8" : "#10b981";
        if (dz.urgency === "CRITICAL") {
          g.appendChild(svgEl("circle", { cx: n.x, cy: n.y, r: 17, fill: "none", stroke: "#f43f5e", "stroke-width": 1.6, opacity: 0.6 }));
        }
        g.appendChild(svgEl("circle", { cx: n.x, cy: n.y, r: 10, fill: "#0f172a", stroke: urgColor, "stroke-width": 2.4 }));
        const icon = svgEl("text", { x: n.x, y: n.y + 3.5, "text-anchor": "middle", fill: urgColor, "font-size": 11, "font-weight": 800 });
        icon.textContent = dz.facility_type === "HOSPITAL" ? "+" : "S";
        g.appendChild(icon);
      } else if (n.kind === "HUB") {
        g.appendChild(svgEl("polygon", { points: `${n.x},${n.y - 11} ${n.x + 11},${n.y} ${n.x},${n.y + 11} ${n.x - 11},${n.y}`, fill: "#0c2d48", stroke: "#38bdf8", "stroke-width": 2 }));
      } else {
        g.appendChild(svgEl("circle", { cx: n.x, cy: n.y, r, fill, stroke, "stroke-width": 1.6 }));
      }

      const label = svgEl("text", {
        x: n.x,
        y: n.y + 22,
        "text-anchor": "middle",
        fill: "#cbd5e1",
        "font-size": 10,
        "font-weight": dz || sup ? 700 : 500,
      });
      label.textContent = n.name;
      g.appendChild(label);

      g.addEventListener("mouseenter", (ev) => {
        const tip = el("map-tooltip");
        let html = `<strong>${n.name}</strong> (${n.kind})`;
        if (dz) html += `<br/>Urgency: <strong>${dz.urgency}</strong> | Pop: ${dz.population}`;
        if (sup) html += `<br/>Supplier: <strong>${sup.status}</strong>`;
        tip.innerHTML = html;
        tip.classList.remove("hidden");
        positionTooltip(ev);
      });
      g.addEventListener("mouseleave", () => el("map-tooltip").classList.add("hidden"));
      nodesLayer.appendChild(g);
    }

    // 5. Live Fleet Vehicles
    for (const v of state.vehicles) {
      const g = svgEl("g");
      const vColor =
        v.status === "IDLE"
          ? "#94a3b8"
          : v.status === "HOLD"
          ? "#f43f5e"
          : v.airborne
          ? "#a78bfa"
          : v.amphibious
          ? "#10b981"
          : "#38bdf8";

      g.appendChild(svgEl("circle", { cx: v.x, cy: v.y, r: 9, fill: "#070b12", stroke: vColor, "stroke-width": 2.2 }));
      const tag = svgEl("text", { x: v.x, y: v.y + 3.5, "text-anchor": "middle", fill: vColor, "font-size": 9, "font-weight": 800 });
      tag.textContent = v.airborne ? "U" : v.amphibious ? "A" : v.cold_chain ? "M" : "T";
      g.appendChild(tag);

      const cs = svgEl("text", { x: v.x, y: v.y - 12, "text-anchor": "middle", fill: "#f8fafc", "font-size": 9.5, "font-weight": 700 });
      cs.textContent = v.callsign;
      g.appendChild(cs);

      g.addEventListener("mouseenter", (ev) => {
        const tip = el("map-tooltip");
        tip.innerHTML = `<strong>${v.callsign}</strong> (${v.vehicle_type})<br/>Status: ${v.status}<br/>Fuel: ${v.fuel_pct}% | Cap: ${v.capacity_units}u`;
        tip.classList.remove("hidden");
        positionTooltip(ev);
      });
      g.addEventListener("mouseleave", () => el("map-tooltip").classList.add("hidden"));
      vehiclesLayer.appendChild(g);
    }
  }

  function positionTooltip(ev) {
    const container = el("map-container").getBoundingClientRect();
    const tip = el("map-tooltip");
    tip.style.left = `${Math.min(container.width - 190, ev.clientX - container.left + 12)}px`;
    tip.style.top = `${Math.min(container.height - 80, ev.clientY - container.top + 12)}px`;
  }

  function renderLeftPanel() {
    const container = el("left-panel-content");
    container.innerHTML = "";

    if (leftTab === "demand") {
      for (const z of state.demand_zones) {
        const card = document.createElement("div");
        card.className = "info-card";
        const rows = Object.entries(z.stock)
          .map(([stype, val]) => {
            const tgt = z.target_stock[stype] || 100;
            const pct = Math.min(100, Math.round((val / tgt) * 100));
            const color = pct < 30 ? "#f43f5e" : pct < 55 ? "#f59e0b" : "#10b981";
            return `
              <div class="stock-row">
                <span>${stype.replace("_", " ")}</span>
                <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:${color}"></div></div>
                <span>${val}/${tgt}</span>
              </div>`;
          })
          .join("");

        card.innerHTML = `
          <div class="card-head">
            <div>
              <div class="card-title">${z.name}</div>
              <div class="card-meta">${z.facility_type} • Pop ${z.population.toLocaleString()}</div>
            </div>
            <span class="badge badge-${z.urgency}">${z.urgency}</span>
          </div>
          <div class="stock-grid">${rows}</div>
          <div class="card-actions">
            <button class="mini-btn" data-spike="${z.id}" data-stype="WATER">Surge Water</button>
            <button class="mini-btn" data-spike="${z.id}" data-stype="MEDICAL">Surge Medical</button>
            <button class="mini-btn" data-spike="${z.id}" data-stype="POWER_FUEL">Surge Fuel</button>
          </div>`;
        container.appendChild(card);
      }

      container.querySelectorAll("[data-spike]").forEach((btn) => {
        btn.addEventListener("click", () => {
          apiPost("/api/demand/spike", {
            demand_zone_id: btn.dataset.spike,
            supply_type: btn.dataset.stype,
          });
        });
      });
    } else if (leftTab === "suppliers") {
      for (const s of state.suppliers) {
        const card = document.createElement("div");
        card.className = "info-card";
        const rows = Object.entries(s.inventory)
          .map(([stype, total]) => {
            const res = s.reserved[stype] || 0;
            const avail = Math.max(0, total - res);
            const pct = Math.min(100, Math.round((avail / 500) * 100));
            return `
              <div class="stock-row">
                <span>${stype.replace("_", " ")}</span>
                <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:#38bdf8"></div></div>
                <span>${avail}u</span>
              </div>`;
          })
          .join("");
        card.innerHTML = `
          <div class="card-head">
            <div>
              <div class="card-title">${s.name}</div>
              <div class="card-meta">${s.cold_chain_ready ? "Cold-Chain Equipped" : "Dry Bulk Depot"}</div>
            </div>
            <span class="badge badge-${s.status}">${s.status}</span>
          </div>
          <div class="stock-grid">${rows}</div>`;
        container.appendChild(card);
      }
    } else {
      for (const v of state.vehicles) {
        const card = document.createElement("div");
        card.className = "info-card";
        const cargoTxt = Object.entries(v.cargo)
          .map(([k, qty]) => `${qty}u ${k}`)
          .join(", ") || "Empty";
        card.innerHTML = `
          <div class="card-head">
            <div>
              <div class="card-title">${v.callsign}</div>
              <div class="card-meta">${v.vehicle_type} • Cap ${v.capacity_units}u • Fuel ${v.fuel_pct}%</div>
            </div>
            <span class="badge badge-${v.status === "HOLD" ? "BLOCKED" : v.status === "IDLE" ? "OPERATIONAL" : "IN_TRANSIT"}">${v.status}</span>
          </div>
          <div class="card-meta">Cargo: ${cargoTxt} • Reroutes: ${v.reroutes_count}</div>`;
        container.appendChild(card);
      }
    }
  }

  function renderRightPanel() {
    const container = el("right-panel-content");
    container.innerHTML = "";

    if (rightTab === "orders") {
      if (state.orders.length === 0) {
        container.innerHTML = `<div class="card-meta">No relief orders generated yet.</div>`;
        return;
      }

      for (const o of state.orders) {
        const card = document.createElement("div");
        card.className = `info-card ${o.id === selectedOrderId ? "selected" : ""}`;
        const rp = o.route_plan;
        const traceHtml =
          o.id === selectedOrderId
            ? `<div class="trace-list">${o.decision_trace.map((t) => `<div>• ${t}</div>`).join("")}</div>`
            : "";

        const hitlHtml =
          o.status === "PENDING_APPROVAL"
            ? `<div class="card-actions">
                <button class="mini-btn approve" data-approve="${o.id}">Approve Launch</button>
                <button class="mini-btn reject" data-reject="${o.id}">Hold</button>
              </div>`
            : "";

        card.innerHTML = `
          <div class="card-head">
            <div>
              <div class="card-title">${o.id}: ${o.quantity}u ${o.supply_type}</div>
              <div class="card-meta">${o.supplier_name || "Sourcing..."} → ${o.demand_zone_name}</div>
            </div>
            <span class="badge badge-${o.status}">${o.status.replace("_", " ")}</span>
          </div>
          <div class="card-meta">
            Unit: <strong>${o.vehicle_callsign || "Unassigned"}</strong>
            ${rp ? `• ${rp.total_km}km • ETA ${o.eta_minutes}m • Risk ${Math.round(rp.risk_score * 100)}%` : ""}
          </div>
          ${rp && rp.detour_avoided.length ? `<div class="card-meta cyan">Detour avoided: ${rp.detour_avoided.join(", ")}</div>` : ""}
          ${hitlHtml}
          ${traceHtml}`;

        card.addEventListener("click", (ev) => {
          if (ev.target.closest("button")) return;
          selectedOrderId = selectedOrderId === o.id ? null : o.id;
          render();
        });
        container.appendChild(card);
      }

      container.querySelectorAll("[data-approve]").forEach((b) =>
        b.addEventListener("click", () => apiPost(`/api/orders/${b.dataset.approve}/approve`))
      );
      container.querySelectorAll("[data-reject]").forEach((b) =>
        b.addEventListener("click", () => apiPost(`/api/orders/${b.dataset.reject}/reject`))
      );
    } else {
      const filterBar = document.createElement("div");
      filterBar.className = "filter-bar";
      ["ALL", "SENTINEL", "SCOUT", "PATHFINDER", "DISPATCHER", "COORDINATOR"].forEach((role) => {
        const b = document.createElement("button");
        b.className = `chip-btn ${agentFilter === role ? "active" : ""}`;
        if (agentFilter === role) b.style.borderColor = "#38bdf8";
        b.textContent = role;
        b.addEventListener("click", () => {
          agentFilter = role;
          renderRightPanel();
        });
        filterBar.appendChild(b);
      });
      container.appendChild(filterBar);

      const msgs = state.agent_messages.filter(
        (m) => agentFilter === "ALL" || m.sender === agentFilter || m.recipient === agentFilter
      );
      for (const m of msgs) {
        const card = document.createElement("div");
        card.className = `comms-card sev-${m.severity}`;
        card.innerHTML = `
          <div class="comms-head">
            <span class="comms-route">${m.sender} → ${m.recipient}</span>
            <span>${m.timestamp} (T+${m.tick})</span>
          </div>
          <div class="comms-msg">${m.summary}</div>`;
        container.appendChild(card);
      }
    }
  }

  // Event Wiring
  function setupEvents() {
    document.querySelectorAll("[data-left-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        leftTab = btn.dataset.leftTab;
        document.querySelectorAll("[data-left-tab]").forEach((b) => b.classList.toggle("active", b === btn));
        renderLeftPanel();
      });
    });

    document.querySelectorAll("[data-right-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        rightTab = btn.dataset.rightTab;
        document.querySelectorAll("[data-right-tab]").forEach((b) => b.classList.toggle("active", b === btn));
        renderRightPanel();
      });
    });

    document.querySelectorAll("[data-tool]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeTool = btn.dataset.tool;
        document.querySelectorAll("[data-tool]").forEach((b) => b.classList.toggle("active", b === btn));
      });
    });

    el("tactical-map").addEventListener("click", (ev) => {
      if (activeTool === "inspect") return;
      const svg = el("tactical-map");
      const pt = svg.createSVGPoint();
      pt.x = ev.clientX;
      pt.y = ev.clientY;
      const ctm = svg.getScreenCTM();
      if (!ctm) return;
      const mapped = pt.matrixTransform(ctm.inverse());
      apiPost("/api/hazard", {
        x: Math.round(mapped.x),
        y: Math.round(mapped.y),
        hazard_type: activeTool,
        radius: 95,
        severity: 0.86,
      });
    });

    el("scenario-select").addEventListener("change", (ev) => {
      selectedOrderId = null;
      apiPost("/api/scenario", { scenario_id: ev.target.value });
    });

    el("btn-play-pause").addEventListener("click", () => {
      if (!state) return;
      apiPost("/api/pause", { paused: !state.paused });
    });

    el("btn-step").addEventListener("click", () => apiPost("/api/step"));

    document.querySelectorAll(".speed-btn").forEach((b) => {
      b.addEventListener("click", () => apiPost("/api/speed", { speed: Number(b.dataset.speed) }));
    });

    el("btn-mode").addEventListener("click", () => {
      if (!state) return;
      apiPost("/api/mode", { autonomous_mode: !state.autonomous_mode });
    });

    el("command-form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const input = el("command-input");
      const cmd = input.value.trim();
      if (!cmd) return;
      const res = await apiPost("/api/command", { command: cmd });
      el("cmd-reply").textContent = res.reply;
      input.value = "";
    });

    document.querySelectorAll("[data-cmd]").forEach((chip) => {
      chip.addEventListener("click", async () => {
        const res = await apiPost("/api/command", { command: chip.dataset.cmd });
        el("cmd-reply").textContent = res.reply;
      });
    });

    async function loadSitrep() {
      el("sitrep-output").textContent = "Synthesizing multi-agent situation report...";
      const key = el("gemini-key-input").value.trim() || null;
      const res = await apiPost("/api/sitrep", { api_key: key });
      el("sitrep-source").textContent = `Source: ${res.source}`;
      el("sitrep-output").textContent = res.sitrep;
    }

    el("btn-sitrep").addEventListener("click", () => {
      el("sitrep-modal").classList.remove("hidden");
      loadSitrep();
    });
    el("refresh-sitrep").addEventListener("click", loadSitrep);
    el("close-sitrep").addEventListener("click", () => el("sitrep-modal").classList.add("hidden"));
  }

  setupEvents();
  fetchInitialState();
  connectWebSocket();
})();
