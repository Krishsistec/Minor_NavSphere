/**
 * SISTec GN NavSphere — Main Frontend Controller.
 * Connects Authentication, Dashboard, Search, Hostels (110 rooms),
 * Faculty Cabins, Mess, Members, Bookmarks & Dijkstra Routing to Python/SQLite backend.
 */

(function () {
  const EYE_OPEN_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>`;
  const EYE_CLOSED_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>`;

  const state = {
    token: localStorage.getItem("navsphere_token") || "",
    user: null,
    locations: [],
    locationsById: {},
    graphNodes: [],
    faculty: [],
    bookmarks: new Set(),
    hostelWing: "Boys",
    hostelRoomsCache: [],
    searchCategory: "All",
    activePage: "dashboard",
  };

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(message, type) {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const div = document.createElement("div");
    div.className = `toast ${type ? "toast-" + type : ""}`;
    div.textContent = message;
    container.appendChild(div);
    setTimeout(() => {
      div.remove();
    }, 3600);
  }

  async function api(url, options) {
    const opts = Object.assign({ headers: {} }, options || {});
    opts.headers = Object.assign({ "Content-Type": "application/json" }, opts.headers);
    if (state.token) {
      opts.headers["Authorization"] = `Bearer ${state.token}`;
    }
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 401 && state.user) {
        handleSessionExpired();
      }
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  function handleSessionExpired() {
    state.user = null;
    state.token = "";
    localStorage.removeItem("navsphere_token");
    document.getElementById("app-view").classList.add("hidden");
    document.getElementById("auth-view").classList.remove("hidden");
  }

  // ==================== PASSWORD SHOW / HIDE ====================
  function initPasswordToggles() {
    document.querySelectorAll("[data-toggle-pw]").forEach((btn) => {
      const iconSpan = btn.querySelector(".eye-icon");
      if (iconSpan) iconSpan.innerHTML = EYE_OPEN_SVG;

      btn.addEventListener("click", () => {
        const inputId = btn.getAttribute("data-toggle-pw");
        const input = document.getElementById(inputId);
        if (!input) return;
        const isHidden = input.type === "password";
        input.type = isHidden ? "text" : "password";
        const label = btn.querySelector(".pw-toggle-label");
        if (label) label.textContent = isHidden ? "Hide" : "Show";
        if (iconSpan) iconSpan.innerHTML = isHidden ? EYE_CLOSED_SVG : EYE_OPEN_SVG;
        btn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
      });
    });
  }

  // ==================== STRICT CLIENT-SIDE VALIDATION ====================
  function setFieldError(inputId, errId, msg) {
    const inp = document.getElementById(inputId);
    const err = document.getElementById(errId);
    if (inp) inp.classList.toggle("input-error", Boolean(msg));
    if (err) err.textContent = msg || "";
  }

  function validateMemberPayload(ids) {
    let valid = true;
    const fullName = (document.getElementById(ids.name).value || "").trim();
    const collegeId = (document.getElementById(ids.collegeId).value || "").trim();
    const email = (document.getElementById(ids.email).value || "").trim();
    const phoneRaw = (document.getElementById(ids.phone).value || "").replace(/[\s\-()]/g, "");
    const role = (document.getElementById(ids.role).value || "").trim();
    const dept = (document.getElementById(ids.dept).value || "").trim();
    const password = document.getElementById(ids.password).value || "";
    const confirm = document.getElementById(ids.confirm).value || "";

    if (!fullName || fullName.length < 2 || !/[A-Za-z]/.test(fullName)) {
      setFieldError(ids.name, ids.errPrefix + "name", "Enter full name (min 2 letters).");
      valid = false;
    } else {
      setFieldError(ids.name, ids.errPrefix + "name", "");
    }

    if (!/^[A-Za-z0-9_-]{3,24}$/.test(collegeId)) {
      setFieldError(ids.collegeId, ids.errPrefix + "college-id", "Valid ID (3-24 letters/digits/-/_).");
      valid = false;
    } else {
      setFieldError(ids.collegeId, ids.errPrefix + "college-id", "");
    }

    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
      setFieldError(ids.email, ids.errPrefix + "email", "Enter a valid email address.");
      valid = false;
    } else {
      setFieldError(ids.email, ids.errPrefix + "email", "");
    }

    if (!/^[0-9]{10}$/.test(phoneRaw)) {
      setFieldError(ids.phone, ids.errPrefix + "phone", "Enter a 10-digit mobile number.");
      valid = false;
    } else {
      setFieldError(ids.phone, ids.errPrefix + "phone", "");
    }

    if (!role) {
      setFieldError(ids.role, ids.errPrefix + "role", "Select a campus role.");
      valid = false;
    } else {
      setFieldError(ids.role, ids.errPrefix + "role", "");
    }

    if (!dept) {
      setFieldError(ids.dept, ids.errPrefix + "dept", "Select a department.");
      valid = false;
    } else {
      setFieldError(ids.dept, ids.errPrefix + "dept", "");
    }

    if (!password.trim() || password.length < 6) {
      setFieldError(ids.password, ids.errPrefix + "password", "Min 6 non-space characters required.");
      valid = false;
    } else {
      setFieldError(ids.password, ids.errPrefix + "password", "");
    }

    if (!confirm || password !== confirm) {
      setFieldError(ids.confirm, ids.errPrefix + "confirm", "Passwords must match.");
      valid = false;
    } else {
      setFieldError(ids.confirm, ids.errPrefix + "confirm", "");
    }

    return {
      valid,
      payload: {
        full_name: fullName,
        college_id: collegeId,
        email,
        phone: phoneRaw,
        role,
        department: dept,
        password,
        confirm_password: confirm,
      },
    };
  }

  // ==================== AUTH PORTAL ====================
  function switchAuthTab(tabName) {
    document.querySelectorAll(".auth-tab").forEach((b) => {
      const active = b.getAttribute("data-auth-tab") === tabName;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.getElementById("login-form").classList.toggle("hidden", tabName !== "login");
    document.getElementById("register-form").classList.toggle("hidden", tabName !== "register");
  }

  function initAuthPortal() {
    document.querySelectorAll(".auth-tab").forEach((b) => {
      b.addEventListener("click", () => switchAuthTab(b.getAttribute("data-auth-tab")));
    });
    document.querySelectorAll("[data-switch-auth]").forEach((b) => {
      b.addEventListener("click", () => switchAuthTab(b.getAttribute("data-switch-auth")));
    });

    // Demo credential buttons
    document.querySelectorAll(".demo-fill-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchAuthTab("login");
        document.getElementById("login-identifier").value = btn.getAttribute("data-id");
        document.getElementById("login-password").value = btn.getAttribute("data-pw");
        setFieldError("login-identifier", "err-login-identifier", "");
        setFieldError("login-password", "err-login-password", "");
        showToast("Demo credentials filled. Click Sign In!", "success");
      });
    });

    // Password strength indicator
    const regPw = document.getElementById("reg-password");
    const strengthEl = document.getElementById("reg-pw-strength");
    if (regPw && strengthEl) {
      regPw.addEventListener("input", () => {
        const v = regPw.value;
        let score = 0;
        if (v.length >= 6) score++;
        if (v.length >= 9) score++;
        if (/[A-Z]/.test(v) && /[0-9]/.test(v)) score++;
        if (/[^A-Za-z0-9]/.test(v)) score++;
        const widths = ["0%", "30%", "55%", "80%", "100%"];
        const colors = ["#e2e8f0", "#ef4444", "#f59e0b", "#0284c7", "#16a34a"];
        strengthEl.style.width = widths[score];
        strengthEl.style.background = colors[score];
      });
    }

    // Login Form Submit
    const loginForm = document.getElementById("login-form");
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const alertBox = document.getElementById("login-error");
      alertBox.classList.add("hidden");

      const idVal = (document.getElementById("login-identifier").value || "").trim();
      const pwVal = document.getElementById("login-password").value || "";
      let ok = true;
      if (!idVal) {
        setFieldError("login-identifier", "err-login-identifier", "Email or Enrollment ID cannot be empty.");
        ok = false;
      } else {
        setFieldError("login-identifier", "err-login-identifier", "");
      }
      if (!pwVal.trim()) {
        setFieldError("login-password", "err-login-password", "Password cannot be empty.");
        ok = false;
      } else {
        setFieldError("login-password", "err-login-password", "");
      }
      if (!ok) {
        alertBox.textContent = "Please fill in all required login fields.";
        alertBox.classList.remove("hidden");
        return;
      }

      const btn = document.getElementById("login-submit-btn");
      btn.disabled = true;
      try {
        const res = await api("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ identifier: idVal, password: pwVal }),
        });
        state.token = res.token || "";
        if (state.token) localStorage.setItem("navsphere_token", state.token);
        state.user = res.user;
        showToast(`Welcome back, ${res.user.full_name}!`, "success");
        await enterApplication();
      } catch (err) {
        alertBox.textContent = err.message;
        alertBox.classList.remove("hidden");
      } finally {
        btn.disabled = false;
      }
    });

    // Public Registration Form Submit
    const regForm = document.getElementById("register-form");
    regForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const alertBox = document.getElementById("register-error");
      alertBox.classList.add("hidden");

      const check = validateMemberPayload({
        name: "reg-name",
        collegeId: "reg-college-id",
        email: "reg-email",
        phone: "reg-phone",
        role: "reg-role",
        dept: "reg-dept",
        password: "reg-password",
        confirm: "reg-confirm",
        errPrefix: "err-reg-",
      });

      if (!check.valid) {
        alertBox.textContent = "Empty or invalid fields detected. Please complete all required fields.";
        alertBox.classList.remove("hidden");
        return;
      }

      const btn = document.getElementById("register-submit-btn");
      btn.disabled = true;
      try {
        const res = await api("/api/auth/register", {
          method: "POST",
          body: JSON.stringify(check.payload),
        });
        state.token = res.token || "";
        if (state.token) localStorage.setItem("navsphere_token", state.token);
        state.user = res.user;
        regForm.reset();
        showToast(`Account created for ${res.user.full_name}!`, "success");
        await enterApplication();
      } catch (err) {
        alertBox.textContent = err.message;
        alertBox.classList.remove("hidden");
      } finally {
        btn.disabled = false;
      }
    });
  }

  async function loadPublicStats() {
    try {
      const res = await fetch("/api/stats");
      if (!res.ok) return;
      const data = await res.json();
      const s = data.stats;
      if (!s) return;
      const setTxt = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
      };
      setTxt("stat-auth-locs", s.locations);
      setTxt("stat-auth-hostels", s.boys_rooms + s.girls_rooms);
      setTxt("stat-auth-faculty", s.faculty);
      setTxt("stat-auth-members", s.registered_members);
    } catch (_) {
      // Ignore if server offline
    }
  }

  // ==================== MAIN APP ENTRY & NAVIGATION ====================
  async function enterApplication() {
    document.getElementById("auth-view").classList.add("hidden");
    document.getElementById("app-view").classList.remove("hidden");

    const u = state.user;
    document.getElementById("topbar-user-name").textContent = u.full_name;
    document.getElementById("topbar-user-role").textContent = `${u.role} • ${u.department}`;
    document.getElementById("topbar-avatar").textContent = (u.full_name || "U")[0].toUpperCase();
    document.getElementById("dash-welcome-name").textContent = u.full_name;

    await Promise.all([
      refreshDashboardStats(),
      loadMapAndLocations(),
      loadEndpoints(),
      loadBookmarks(),
      loadFaculty(),
      loadHostels(),
      loadMess(),
      loadMembersAndRoutes(),
    ]);

    navigateTo("dashboard");
  }

  function navigateTo(pageName) {
    state.activePage = pageName;
    document.querySelectorAll(".page").forEach((p) => {
      p.classList.toggle("active", p.id === `page-${pageName}`);
    });
    document.querySelectorAll(".nav-item").forEach((n) => {
      n.classList.toggle("active", n.getAttribute("data-page") === pageName);
    });
    const sidebar = document.getElementById("sidebar");
    if (sidebar) sidebar.classList.remove("open");

    if (pageName === "search") {
      runSearch();
    } else if (pageName === "map") {
      window.CampusMap.renderMainMap();
    }
  }

  function initNavigation() {
    document.querySelectorAll(".nav-item[data-page]").forEach((btn) => {
      btn.addEventListener("click", () => navigateTo(btn.getAttribute("data-page")));
    });

    document.querySelectorAll("[data-jump-page]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const page = btn.getAttribute("data-jump-page");
        const layer = btn.getAttribute("data-map-layer");
        const hostelTab = btn.getAttribute("data-hostel-tab");
        if (layer) window.CampusMap.setLayer(layer);
        if (hostelTab) {
          switchHostelWing(hostelTab);
        }
        navigateTo(page);
      });
    });

    const menuBtn = document.getElementById("mobile-menu-btn");
    const sidebar = document.getElementById("sidebar");
    if (menuBtn && sidebar) {
      menuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
    }

    const gSearch = document.getElementById("global-search-form");
    if (gSearch) {
      gSearch.addEventListener("submit", (e) => {
        e.preventDefault();
        const q = document.getElementById("global-search-input").value.trim();
        document.getElementById("search-page-input").value = q;
        navigateTo("search");
      });
    }

    document.getElementById("logout-btn").addEventListener("click", async () => {
      try {
        await api("/api/auth/logout", { method: "POST", body: JSON.stringify({}) });
      } catch (_) {}
      handleSessionExpired();
      loadPublicStats();
      showToast("Signed out safely.", "success");
    });
  }

  async function refreshDashboardStats() {
    try {
      const data = await api("/api/stats");
      const s = data.stats;
      document.getElementById("kpi-locations").textContent = s.locations;
      document.getElementById("kpi-faculty").textContent = s.faculty;
      document.getElementById("kpi-boys-rooms").textContent = `${s.boys_rooms} Rooms`;
      document.getElementById("kpi-boys-beds").textContent = s.boys_available_beds;
      document.getElementById("kpi-girls-rooms").textContent = `${s.girls_rooms} Rooms`;
      document.getElementById("kpi-girls-beds").textContent = s.girls_available_beds;
      document.getElementById("kpi-members").textContent = s.registered_members;
      document.getElementById("sidebar-graph-info").textContent = `${s.graph_nodes} Nodes • ${s.graph_edges} Edges`;
    } catch (_) {}
  }

  // ==================== MAP & INSPECTOR ====================
  async function loadMapAndLocations() {
    const data = await api("/api/locations");
    state.locations = data.locations || [];
    state.graphNodes = data.graph_nodes || [];
    state.faculty = data.faculty || [];
    state.bookmarks = new Set(data.bookmarks || []);
    state.locationsById = {};
    state.locations.forEach((l) => {
      state.locationsById[l.id] = l;
    });

    window.CampusMap.setData(state.locations, state.graphNodes);
    renderInspectorQuickList();
  }

  function renderInspectorQuickList() {
    const quick = document.getElementById("inspector-quick-list");
    if (!quick) return;
    const picks = ["LOC_GATE", "LOC_PRINCIPAL", "LOC_HOD_CSE", "LOC_FC101", "LOC_MESS_BOYS", "LOC_HB_WARDEN", "LOC_HG_WARDEN"];
    quick.innerHTML = picks
      .map((id) => state.locationsById[id])
      .filter(Boolean)
      .map(
        (loc) => `
        <button type="button" class="btn btn-outline btn-sm" data-quick-inspect="${esc(loc.id)}" style="justify-content:space-between;">
          <span>${esc(loc.name)}</span>
          <small class="muted">${esc(loc.code)}</small>
        </button>
      `
      )
      .join("");
    quick.querySelectorAll("[data-quick-inspect]").forEach((b) => {
      b.addEventListener("click", () => {
        const loc = state.locationsById[b.getAttribute("data-quick-inspect")];
        if (!loc) return;
        window.CampusMap.setLayer(window.CampusMap.layerForLocation(loc));
        window.CampusMap.selectLocation(loc.id);
      });
    });
  }

  function showLocationInInspector(loc) {
    const panel = document.getElementById("map-inspector");
    if (!panel || !loc) return;

    const fac = state.faculty.find((f) => f.location_id === loc.id);
    const isBm = state.bookmarks.has(loc.id);
    const targetLayer = window.CampusMap.layerForLocation(loc);
    const currentLayer = window.CampusMap.getState().layer;

    panel.innerHTML = `
      <div class="inspector-detail">
        <span class="inspector-badge">${esc(loc.category)}</span>
        <h3>${esc(loc.name)}</h3>
        <div class="inspector-meta">
          <span class="pill pill-navy">${esc(loc.code)}</span>
          <span class="pill">${esc(loc.building)}</span>
          <span class="pill">${esc(loc.floor)}</span>
        </div>
        <p style="font-size:0.86rem;color:#334155;margin:0 0 10px;">${esc(loc.description)}</p>
        <div style="font-size:0.82rem;display:grid;gap:5px;background:#f8fafc;padding:10px;border-radius:8px;border:1px solid var(--border);">
          <div><strong>Type:</strong> ${esc(loc.room_type)}</div>
          <div><strong>Timings:</strong> ${esc(loc.timings)}</div>
          ${loc.capacity ? `<div><strong>Capacity:</strong> ${loc.capacity}</div>` : ""}
          <div><strong>Amenities:</strong> ${esc(loc.amenities)}</div>
          ${
            fac
              ? `<hr style="border:none;border-top:1px solid var(--border);margin:4px 0;"/>
                 <div><strong>Faculty:</strong> ${esc(fac.name)} (${esc(fac.status)})</div>
                 <div><strong>Designation:</strong> ${esc(fac.designation)}</div>
                 <div><strong>Email:</strong> ${esc(fac.email)} &bull; ${esc(fac.extension)}</div>`
              : ""
          }
        </div>
        <div class="inspector-actions">
          <button type="button" id="insp-route-btn" class="btn btn-primary btn-sm">
            Find Shortest Path Here (Dijkstra)
          </button>
          <button type="button" id="insp-here-btn" class="btn btn-outline btn-sm">
            Set as &ldquo;You Are Here&rdquo;
          </button>
          ${
            currentLayer === "campus" && targetLayer !== "campus"
              ? `<button type="button" id="insp-floor-btn" class="btn btn-accent btn-sm">Open Interior Floor Plan</button>`
              : ""
          }
          <button type="button" id="insp-bm-btn" class="btn btn-outline btn-sm">
            ${isBm ? "★ Bookmarked (Remove)" : "☆ Save Bookmark"}
          </button>
        </div>
      </div>
    `;

    document.getElementById("insp-route-btn").addEventListener("click", () => {
      const startNode = document.getElementById("map-you-are-here").value || "LOC_GATE";
      navigateTo("dijkstra");
      window.DijkstraUI.routeTo(startNode, loc.id);
    });

    document.getElementById("insp-here-btn").addEventListener("click", () => {
      const yah = document.getElementById("map-you-are-here");
      if (yah) yah.value = loc.graph_node_id;
      window.CampusMap.getState().youAreHereNodeId = loc.graph_node_id;
      window.CampusMap.renderMainMap();
      showToast(`"You Are Here" set to ${loc.name}`, "success");
    });

    const floorBtn = document.getElementById("insp-floor-btn");
    if (floorBtn) {
      floorBtn.addEventListener("click", () => {
        window.CampusMap.setLayer(targetLayer);
        window.CampusMap.selectLocation(loc.id);
      });
    }

    document.getElementById("insp-bm-btn").addEventListener("click", async () => {
      await toggleBookmark(loc.id);
      showLocationInInspector(loc);
    });
  }

  function initMapControls() {
    window.CampusMap.initInteractions(
      (loc) => showLocationInInspector(loc),
      (wing) => {
        switchHostelWing(wing);
        navigateTo("hostels");
      }
    );
    const clearBtn = document.getElementById("map-clear-route");
    if (clearBtn) {
      clearBtn.addEventListener("click", () => window.CampusMap.setActiveRoute(null));
    }
  }

  // ==================== BOOKMARKS ====================
  async function loadBookmarks() {
    try {
      const data = await api("/api/bookmarks");
      const list = data.bookmarks || [];
      state.bookmarks = new Set(list.map((b) => b.id));
      const container = document.getElementById("dash-bookmarks-list");
      if (!container) return;
      if (!list.length) {
        container.innerHTML = `<p class="muted">No bookmarks yet. Click any room on the Interactive Map or Search Page and click &ldquo;Save Bookmark&rdquo;.</p>`;
        return;
      }
      container.innerHTML = list
        .map(
          (b) => `
          <div class="mini-item">
            <div>
              <strong>${esc(b.name)} (${esc(b.code)})</strong>
              <small>${esc(b.building)} &bull; ${esc(b.floor)}</small>
            </div>
            <div style="display:flex;gap:6px;">
              <button type="button" class="btn btn-outline btn-sm" data-locate-id="${esc(b.id)}">Map</button>
              <button type="button" class="btn btn-primary btn-sm" data-route-id="${esc(b.id)}">Route</button>
            </div>
          </div>
        `
        )
        .join("");
      wireLocateAndRouteButtons(container);
    } catch (_) {}
  }

  async function toggleBookmark(locId) {
    try {
      const res = await api("/api/bookmarks/toggle", {
        method: "POST",
        body: JSON.stringify({ location_id: locId }),
      });
      if (res.bookmarked) {
        state.bookmarks.add(locId);
        showToast("Location bookmarked!", "success");
      } else {
        state.bookmarks.delete(locId);
        showToast("Bookmark removed.", "success");
      }
      loadBookmarks();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function wireLocateAndRouteButtons(container) {
    container.querySelectorAll("[data-locate-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-locate-id");
        const loc = state.locationsById[id];
        navigateTo("map");
        if (loc) {
          window.CampusMap.setLayer(window.CampusMap.layerForLocation(loc));
          window.CampusMap.selectLocation(loc.id);
        }
      });
    });
    container.querySelectorAll("[data-route-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-route-id");
        navigateTo("dijkstra");
        window.DijkstraUI.routeTo("LOC_GATE", id);
      });
    });
  }

  // ==================== SEARCH PAGE ====================
  function initSearchPage() {
    let timer = null;
    const inp = document.getElementById("search-page-input");
    const bSel = document.getElementById("search-building-filter");
    const fSel = document.getElementById("search-floor-filter");

    const trigger = () => {
      clearTimeout(timer);
      timer = setTimeout(runSearch, 180);
    };

    inp.addEventListener("input", trigger);
    bSel.addEventListener("change", runSearch);
    fSel.addEventListener("change", runSearch);

    document.querySelectorAll("#search-category-chips .cat-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        document.querySelectorAll("#search-category-chips .cat-chip").forEach((c) => c.classList.remove("active"));
        chip.classList.add("active");
        state.searchCategory = chip.getAttribute("data-cat");
        runSearch();
      });
    });
  }

  async function runSearch() {
    const q = document.getElementById("search-page-input").value.trim();
    const building = document.getElementById("search-building-filter").value;
    const floor = document.getElementById("search-floor-filter").value;
    const cat = state.searchCategory;

    const params = new URLSearchParams({ q, category: cat, building, floor });
    try {
      const data = await api(`/api/search?${params.toString()}`);
      const results = data.results || [];
      document.getElementById("search-result-count").textContent = `Showing ${results.length} matching campus result(s)`;

      const grid = document.getElementById("search-results-grid");
      if (!results.length) {
        grid.innerHTML = `<div class="panel-card"><p class="muted">No locations matched your search filter. Try clearing filters or searching a room like <code>G-101</code>, <code>FC-101</code>, <code>BH-105</code>, or <code>Mess</code>.</p></div>`;
        return;
      }

      grid.innerHTML = results
        .map((r) => {
          const isRoom = r.kind === "hostel_room";
          return `
            <article class="dir-card">
              <div>
                <div class="dir-card-top">
                  <span class="pill pill-navy">${esc(r.code)}</span>
                  <span class="pill ${isRoom ? "pill-amber" : "pill-purple"}">${esc(r.category)}</span>
                </div>
                <h4>${esc(r.name)}</h4>
                <p><strong>${esc(r.building)}</strong> &bull; ${esc(r.floor)} &bull; ${esc(r.room_type)}</p>
                <p style="margin-top:6px;">${esc(r.description)}</p>
                ${r.faculty ? `<p style="margin-top:5px;color:var(--navy);"><strong>Faculty:</strong> ${esc(r.faculty.name)} (${esc(r.faculty.visiting_hours)})</p>` : ""}
              </div>
              <div class="dir-card-actions">
                ${
                  isRoom
                    ? `<button type="button" class="btn btn-outline btn-sm" data-open-room="${esc(r.code)}" data-room-wing="${esc(r.hostel_type)}">Inspect Room</button>`
                    : `<button type="button" class="btn btn-outline btn-sm" data-locate-id="${esc(r.id)}">Show on Map</button>`
                }
                <button type="button" class="btn btn-primary btn-sm" data-route-id="${esc(r.id)}">Shortest Path</button>
              </div>
            </article>
          `;
        })
        .join("");

      wireLocateAndRouteButtons(grid);
      grid.querySelectorAll("[data-open-room]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const code = btn.getAttribute("data-open-room");
          const wing = btn.getAttribute("data-room-wing");
          document.getElementById("hostel-search-input").value = "";
          document.getElementById("hostel-floor-filter").value = "All";
          document.getElementById("hostel-status-filter").value = "All";
          document.getElementById("hostel-cat-filter").value = "All";
          state.hostelWing = wing;
          document.querySelectorAll(".wing-btn[data-hostel-wing]").forEach((b) => {
            b.classList.toggle("active", b.getAttribute("data-hostel-wing") === wing);
          });
          navigateTo("hostels");
          await loadHostels();
          const found = state.hostelRoomsCache.find((rm) => rm.room_number === code);
          if (found) openHostelModal(found);
        });
      });
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // ==================== HOSTEL ROOMS (BOYS & GIRLS 55 EACH) ====================
  function switchHostelWing(wing) {
    state.hostelWing = wing;
    document.querySelectorAll(".wing-btn[data-hostel-wing]").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-hostel-wing") === wing);
    });
    loadHostels();
  }

  function initHostelsPage() {
    document.querySelectorAll(".wing-btn[data-hostel-wing]").forEach((btn) => {
      btn.addEventListener("click", () => switchHostelWing(btn.getAttribute("data-hostel-wing")));
    });

    ["hostel-search-input", "hostel-floor-filter", "hostel-status-filter", "hostel-cat-filter"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener(id === "hostel-search-input" ? "input" : "change", loadHostels);
      }
    });
  }

  async function loadHostels() {
    const q = (document.getElementById("hostel-search-input")?.value || "").trim();
    const floor = document.getElementById("hostel-floor-filter")?.value || "All";
    const status = document.getElementById("hostel-status-filter")?.value || "All";
    const category = document.getElementById("hostel-cat-filter")?.value || "All";

    const params = new URLSearchParams({
      type: state.hostelWing,
      floor,
      status,
      category,
      q,
    });

    try {
      const data = await api(`/api/hostels?${params.toString()}`);
      const s = data.summary;
      const rooms = data.rooms || [];
      state.hostelRoomsCache = rooms;

      const kpiEl = document.getElementById("hostel-kpis");
      if (kpiEl) {
        kpiEl.innerHTML = `
          <div class="kpi-card"><span class="kpi-label">${esc(state.hostelWing)} Hostel Rooms</span><strong class="kpi-val">${s.total_rooms}</strong><small>Minimum 50 exceeded (55 rooms)</small></div>
          <div class="kpi-card"><span class="kpi-label">Vacant / Ready Rooms</span><strong class="kpi-val">${s.available_rooms}</strong><small>${s.partial_rooms} partially occupied</small></div>
          <div class="kpi-card"><span class="kpi-label">Available Beds</span><strong class="kpi-val">${s.available_beds}</strong><small>Out of ${s.total_beds} active beds</small></div>
          <div class="kpi-card"><span class="kpi-label">Full / Maintenance</span><strong class="kpi-val">${s.occupied_rooms} / ${s.maintenance_rooms}</strong><small>Live SQLite occupancy</small></div>
        `;
      }

      const grid = document.getElementById("hostel-rooms-grid");
      if (!grid) return;
      if (!rooms.length) {
        grid.innerHTML = `<div class="panel-card"><p class="muted">No ${esc(state.hostelWing)} Hostel rooms matched the current filters.</p></div>`;
        return;
      }

      grid.innerHTML = rooms
        .map((r) => {
          const stKey = r.status.split(" ")[0];
          const pillCls =
            r.status === "Available"
              ? "pill-green"
              : r.status === "Partially Occupied"
              ? "pill-amber"
              : r.status === "Occupied"
              ? "pill-navy"
              : "pill-red";
          return `
            <div class="room-tile status-${esc(stKey)}" data-room-idx="${esc(r.room_number)}">
              <div class="room-tile-head">
                <strong>${esc(r.room_number)}</strong>
                <span class="pill ${pillCls}">${esc(r.status)}</span>
              </div>
              <div style="font-size:0.78rem;color:#334155;">
                ${esc(r.floor)} &bull; ${esc(r.room_category)}
              </div>
              <div style="font-size:0.78rem;font-weight:600;color:var(--navy);">
                Beds: ${r.occupied_beds}/${r.capacity} &bull; &#8377;${r.monthly_fee}/mo
              </div>
              <div class="room-occ-text" title="${esc(r.occupants)}">${esc(r.occupants)}</div>
            </div>
          `;
        })
        .join("");

      grid.querySelectorAll("[data-room-idx]").forEach((card) => {
        card.addEventListener("click", () => {
          const num = card.getAttribute("data-room-idx");
          const room = state.hostelRoomsCache.find((rm) => rm.room_number === num);
          if (room) openHostelModal(room);
        });
      });
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function openHostelModal(room) {
    const modal = document.getElementById("hostel-modal");
    const title = document.getElementById("hostel-modal-title");
    const body = document.getElementById("hostel-modal-body");
    title.textContent = `${room.block_name} — Room ${room.room_number}`;

    const canAllot = room.status !== "Maintenance" && room.occupied_beds < room.capacity;
    const canVacate = room.occupied_beds > 0;

    body.innerHTML = `
      <div class="inspector-meta" style="margin-top:0;">
        <span class="pill pill-navy">${esc(room.hostel_type)} Hostel</span>
        <span class="pill">${esc(room.floor)}</span>
        <span class="pill">${esc(room.room_category)}</span>
        <span class="pill pill-amber">&#8377;${room.monthly_fee}/month</span>
      </div>
      <div style="background:#f8fafc;border:1px solid var(--border);border-radius:9px;padding:12px;font-size:0.86rem;display:grid;gap:6px;margin-bottom:14px;">
        <div><strong>Status:</strong> ${esc(room.status)} (${room.occupied_beds} / ${room.capacity} beds occupied)</div>
        <div><strong>Current Occupants:</strong> ${esc(room.occupants)}</div>
        <div><strong>Amenities:</strong> ${esc(room.amenities)}</div>
      </div>

      ${
        canAllot
          ? `<form id="room-allot-form" style="margin-bottom:12px;">
              <label style="display:block;font-size:0.82rem;font-weight:700;margin-bottom:5px;">Allot Vacant Bed in ${esc(room.room_number)} (Saved to SQLite):</label>
              <div style="display:flex;gap:8px;">
                <input type="text" id="allot-student-name" placeholder="Enter student full name" required />
                <button type="submit" class="btn btn-accent btn-sm">Allot Bed</button>
              </div>
            </form>`
          : ""
      }

      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px;">
        ${
          canVacate
            ? `<button type="button" id="room-vacate-btn" class="btn btn-outline btn-sm">Vacate 1 Bed</button>`
            : ""
        }
        <button type="button" id="room-maint-btn" class="btn btn-danger-outline btn-sm">
          ${room.status === "Maintenance" ? "Mark Ready (End Maintenance)" : "Set Maintenance"}
        </button>
      </div>

      <hr style="border:none;border-top:1px solid var(--border);margin:12px 0;" />
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        <button type="button" id="room-route-mess" class="btn btn-primary btn-sm">
          Shortest Path: Room &rarr; ${room.hostel_type} Mess
        </button>
        <button type="button" id="room-route-gate" class="btn btn-outline btn-sm">
          Shortest Path: Gate &rarr; Room
        </button>
      </div>
    `;

    modal.classList.remove("hidden");

    const allotForm = document.getElementById("room-allot-form");
    if (allotForm) {
      allotForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const studentName = document.getElementById("allot-student-name").value.trim();
        if (studentName.length < 2) {
          showToast("Please enter a valid student name.", "error");
          return;
        }
        await updateHostelRoom(room.room_number, "allot", studentName);
      });
    }

    const vacBtn = document.getElementById("room-vacate-btn");
    if (vacBtn) {
      vacBtn.addEventListener("click", () => updateHostelRoom(room.room_number, "vacate_one", ""));
    }

    document.getElementById("room-maint-btn").addEventListener("click", () => {
      updateHostelRoom(room.room_number, "toggle_maintenance", "");
    });

    document.getElementById("room-route-mess").addEventListener("click", () => {
      modal.classList.add("hidden");
      navigateTo("dijkstra");
      const messId = room.hostel_type === "Boys" ? "LOC_MESS_BOYS" : "LOC_MESS_GIRLS";
      window.DijkstraUI.routeTo(`ROOM:${room.room_number}`, messId);
    });

    document.getElementById("room-route-gate").addEventListener("click", () => {
      modal.classList.add("hidden");
      navigateTo("dijkstra");
      window.DijkstraUI.routeTo("LOC_GATE", `ROOM:${room.room_number}`);
    });
  }

  async function updateHostelRoom(roomNumber, action, residentName) {
    try {
      const res = await api("/api/hostels/allot", {
        method: "POST",
        body: JSON.stringify({
          room_number: roomNumber,
          action,
          resident_name: residentName,
        }),
      });
      showToast(`Room ${roomNumber} updated in database!`, "success");
      await Promise.all([loadHostels(), refreshDashboardStats()]);
      openHostelModal(res.room);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // ==================== FACULTY CABINS ====================
  function initFacultyPage() {
    document.getElementById("faculty-search-input").addEventListener("input", loadFaculty);
    document.getElementById("faculty-dept-filter").addEventListener("change", loadFaculty);
  }

  async function loadFaculty() {
    const q = document.getElementById("faculty-search-input")?.value.trim() || "";
    const department = document.getElementById("faculty-dept-filter")?.value || "All";
    const params = new URLSearchParams({ q, department });
    try {
      const data = await api(`/api/faculty?${params.toString()}`);
      const list = data.faculty || [];
      const grid = document.getElementById("faculty-grid");
      if (!grid) return;
      if (!list.length) {
        grid.innerHTML = `<div class="panel-card"><p class="muted">No faculty cabins matched your filter.</p></div>`;
        return;
      }
      grid.innerHTML = list
        .map((f) => {
          const statusCls = f.status === "Available" ? "pill-green" : "pill-amber";
          return `
            <article class="dir-card">
              <div>
                <div class="dir-card-top">
                  <span class="pill pill-purple">Cabin ${esc(f.cabin_id)}</span>
                  <span class="pill ${statusCls}">${esc(f.status)}</span>
                </div>
                <h4>${esc(f.name)}</h4>
                <p><strong>${esc(f.designation)}</strong> &bull; ${esc(f.department)}</p>
                <p style="margin-top:6px;">${esc(f.building)} &bull; ${esc(f.floor)}</p>
                <p style="margin-top:4px;">Hours: ${esc(f.visiting_hours)} &bull; ${esc(f.extension)}</p>
                <p style="margin-top:4px;">Specialization: ${esc(f.specialization)}</p>
              </div>
              <div class="dir-card-actions">
                <button type="button" class="btn btn-outline btn-sm" data-locate-id="${esc(f.location_id)}">Locate Cabin</button>
                <button type="button" class="btn btn-primary btn-sm" data-route-id="${esc(f.location_id)}">Shortest Path</button>
                <button type="button" class="btn btn-outline btn-sm" data-edit-cabin="${esc(f.id)}">Edit Cabin</button>
              </div>
            </article>
          `;
        })
        .join("");
      wireLocateAndRouteButtons(grid);
      grid.querySelectorAll("[data-edit-cabin]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const id = Number(btn.getAttribute("data-edit-cabin"));
          const faculty = list.find((item) => Number(item.id) === id);
          if (!faculty) return;
          document.getElementById("c-edit-id").value = String(faculty.id);
          document.getElementById("c-name").value = faculty.name || "";
          document.getElementById("c-cabin-id").value = faculty.cabin_id || "";
          document.getElementById("c-designation").value = faculty.designation || "";
          document.getElementById("c-department").value = faculty.department || "";
          document.getElementById("c-email").value = faculty.email || "";
          document.getElementById("c-extension").value = faculty.extension || "";
          document.getElementById("c-hours").value = faculty.visiting_hours || "";
          document.getElementById("c-status").value = faculty.status || "Available";
          document.getElementById("c-specialization").value = faculty.specialization || "";
          document.getElementById("edit-cabin-error").classList.add("hidden");
          document.getElementById("edit-cabin-modal").classList.remove("hidden");
        });
      });
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // ==================== MESS & FACILITIES ====================
  async function loadMess() {
    try {
      const data = await api("/api/mess");
      const facGrid = document.getElementById("mess-facilities-grid");
      if (facGrid) {
        facGrid.innerHTML = (data.facilities || [])
          .map(
            (f) => `
            <article class="dir-card">
              <div>
                <div class="dir-card-top">
                  <span class="pill pill-amber">${esc(f.code)}</span>
                  <span class="pill">${esc(f.building)}</span>
                </div>
                <h4>${esc(f.name)}</h4>
                <p>${esc(f.description)}</p>
                <p style="margin-top:6px;"><strong>Timings:</strong> ${esc(f.timings)}</p>
                <p><strong>Amenities:</strong> ${esc(f.amenities)}</p>
              </div>
              <div class="dir-card-actions">
                <button type="button" class="btn btn-outline btn-sm" data-locate-id="${esc(f.id)}">Show on Map</button>
                <button type="button" class="btn btn-primary btn-sm" data-route-id="${esc(f.id)}">Shortest Path</button>
              </div>
            </article>
          `
          )
          .join("");
        wireLocateAndRouteButtons(facGrid);
      }

      const tbody = document.querySelector("#mess-schedule-table tbody");
      if (tbody) {
        tbody.innerHTML = (data.schedule || [])
          .map(
            (m) => `
            <tr>
              <td><strong>${esc(m.meal_type)}</strong></td>
              <td style="white-space:nowrap;">${esc(m.timings)}</td>
              <td>${esc(m.monday_menu)}</td>
              <td>${esc(m.tuesday_menu)}</td>
              <td>${esc(m.wednesday_menu)}</td>
              <td>${esc(m.thursday_menu)}</td>
              <td>${esc(m.friday_menu)}</td>
              <td>${esc(m.saturday_menu)}</td>
              <td>${esc(m.sunday_menu)}</td>
            </tr>
          `
          )
          .join("");
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // ==================== DIJKSTRA ENDPOINTS ====================
  async function loadEndpoints() {
    try {
      const data = await api("/api/route/endpoints");
      window.DijkstraUI.populateEndpoints(data);
    } catch (_) {}
  }

  // ==================== MEMBERS & SAVED ROUTES ====================
  async function loadMembersAndRoutes() {
    try {
      const [mData, rData] = await Promise.all([api("/api/members"), api("/api/saved-routes")]);
      const members = mData.members || [];
      const routes = rData.saved_routes || [];

      document.getElementById("members-count-badge").textContent = `${members.length} members`;
      document.getElementById("saved-routes-count").textContent = `${routes.length} saved`;

      const tbody = document.querySelector("#members-table tbody");
      if (tbody) {
        tbody.innerHTML = members
          .map(
            (m) => `
            <tr>
              <td><strong>${esc(m.full_name)}</strong></td>
              <td><code>${esc(m.college_id)}</code></td>
              <td><span class="pill pill-navy">${esc(m.role)}</span></td>
              <td>${esc(m.department)}</td>
              <td>${esc(m.email)}</td>
              <td><button type="button" class="btn btn-outline btn-sm" data-edit-member="${esc(m.id)}">Edit</button></td>
            </tr>
          `
          )
          .join("");
        tbody.querySelectorAll("[data-edit-member]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const id = Number(btn.getAttribute("data-edit-member"));
            const member = members.find((item) => Number(item.id) === id);
            if (!member) return;
            document.getElementById("m-edit-id").value = String(member.id);
            document.getElementById("add-member-title").textContent = "Edit Campus Member";
            document.querySelector("#add-member-form button[type='submit']").textContent = "Save Member Changes";
            document.getElementById("m-name").value = member.full_name || "";
            document.getElementById("m-college-id").value = member.college_id || "";
            document.getElementById("m-email").value = member.email || "";
            document.getElementById("m-phone").value = member.phone || "";
            document.getElementById("m-role").value = member.role || "";
            document.getElementById("m-dept").value = member.department || "";
            document.getElementById("m-password").value = "";
            document.getElementById("m-confirm").value = "";
            document.querySelector('label[for="m-password"]').innerHTML = "New Password (optional)";
            document.querySelector('label[for="m-confirm"]').innerHTML = "Confirm New Password";
            document.getElementById("add-member-error").classList.add("hidden");
            document.getElementById("add-member-modal").classList.remove("hidden");
          });
        });
      }

      const list = document.getElementById("saved-routes-list");
      if (list) {
        if (!routes.length) {
          list.innerHTML = `<p class="muted">No saved routes yet. Use the Dijkstra Shortest Path page and click &ldquo;Save Route to Database&rdquo;.</p>`;
        } else {
          list.innerHTML = routes
            .map(
              (rt) => `
              <div class="mini-item">
                <div>
                  <strong>${esc(rt.from_label)} &rarr; ${esc(rt.to_label)}</strong>
                  <small>${rt.distance_m} m &bull; ${rt.walk_minutes} min ${rt.avoid_stairs ? "• Accessible" : ""}</small>
                </div>
                <div style="display:flex;gap:6px;">
                  <button type="button" class="btn btn-primary btn-sm" data-replay-from="${esc(rt.from_id)}" data-replay-to="${esc(rt.to_id)}">Run</button>
                  <button type="button" class="btn btn-danger-outline btn-sm" data-del-route="${rt.id}">Delete</button>
                </div>
              </div>
            `
            )
            .join("");

          list.querySelectorAll("[data-replay-from]").forEach((btn) => {
            btn.addEventListener("click", () => {
              navigateTo("dijkstra");
              window.DijkstraUI.routeTo(
                btn.getAttribute("data-replay-from"),
                btn.getAttribute("data-replay-to")
              );
            });
          });
          list.querySelectorAll("[data-del-route]").forEach((btn) => {
            btn.addEventListener("click", async () => {
              const id = btn.getAttribute("data-del-route");
              await api(`/api/saved-routes?id=${id}`, { method: "DELETE" });
              showToast("Saved route deleted.", "success");
              loadMembersAndRoutes();
            });
          });
        }
      }
    } catch (_) {}
  }

  // ==================== REGISTER NEW MEMBER MODAL ====================
  function initModals() {
    document.querySelectorAll("[data-close-modal]").forEach((el) => {
      el.addEventListener("click", () => {
        document.getElementById(el.getAttribute("data-close-modal")).classList.add("hidden");
      });
    });

    const openBtns = ["open-add-member-btn", "members-page-add-btn"];
    openBtns.forEach((id) => {
      const btn = document.getElementById(id);
      if (btn) {
        btn.addEventListener("click", () => {
          document.getElementById("m-edit-id").value = "";
          document.getElementById("add-member-title").textContent = "Register New Campus Member";
          document.querySelector("#add-member-form button[type='submit']").textContent = "Save Member to Database";
          document.querySelector('label[for="m-password"]').innerHTML = 'Password (min 6 chars) <span class="req">*</span>';
          document.querySelector('label[for="m-confirm"]').innerHTML = 'Confirm Password <span class="req">*</span>';
          addForm.reset();
          document.getElementById("add-member-error").classList.add("hidden");
          document.getElementById("add-member-modal").classList.remove("hidden");
        });
      }
    });

    const addForm = document.getElementById("add-member-form");
    addForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const alertBox = document.getElementById("add-member-error");
      alertBox.classList.add("hidden");
      const editId = document.getElementById("m-edit-id").value;

      if (editId) {
        const password = document.getElementById("m-password").value || "";
        const confirm = document.getElementById("m-confirm").value || "";
        if (password && (password.length < 6 || password !== confirm)) {
          alertBox.textContent = "New password must be at least 6 characters and passwords must match.";
          alertBox.classList.remove("hidden");
          return;
        }
        const payload = {
          full_name: document.getElementById("m-name").value.trim(),
          college_id: document.getElementById("m-college-id").value.trim(),
          email: document.getElementById("m-email").value.trim(),
          phone: document.getElementById("m-phone").value.trim(),
          role: document.getElementById("m-role").value,
          department: document.getElementById("m-dept").value,
        };
        if (password) payload.password = password;
        try {
          await api(`/api/members/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
          addForm.reset();
          document.getElementById("add-member-modal").classList.add("hidden");
          showToast("Member updated in SQLite!", "success");
          await Promise.all([loadMembersAndRoutes(), refreshDashboardStats()]);
        } catch (err) {
          alertBox.textContent = err.message;
          alertBox.classList.remove("hidden");
        }
      } else {
        const check = validateMemberPayload({
          name: "m-name",
          collegeId: "m-college-id",
          email: "m-email",
          phone: "m-phone",
          role: "m-role",
          dept: "m-dept",
          password: "m-password",
          confirm: "m-confirm",
          errPrefix: "err-m-",
        });
        if (!check.valid) {
          alertBox.textContent = "Empty or invalid fields detected. Please fill every field properly.";
          alertBox.classList.remove("hidden");
          return;
        }
        try {
          const res = await api("/api/members", {
            method: "POST",
            body: JSON.stringify(check.payload),
          });
          addForm.reset();
          document.getElementById("add-member-modal").classList.add("hidden");
          showToast(`New member ${res.user.full_name} saved to SQLite!`, "success");
          await Promise.all([loadMembersAndRoutes(), refreshDashboardStats()]);
        } catch (err) {
          alertBox.textContent = err.message;
          alertBox.classList.remove("hidden");
        }
      }
    });

    const cabinForm = document.getElementById("edit-cabin-form");
    cabinForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const alertBox = document.getElementById("edit-cabin-error");
      alertBox.classList.add("hidden");
      const payload = {
        name: document.getElementById("c-name").value.trim(),
        cabin_id: document.getElementById("c-cabin-id").value.trim(),
        designation: document.getElementById("c-designation").value.trim(),
        department: document.getElementById("c-department").value.trim(),
        email: document.getElementById("c-email").value.trim(),
        extension: document.getElementById("c-extension").value.trim(),
        visiting_hours: document.getElementById("c-hours").value.trim(),
        status: document.getElementById("c-status").value,
        specialization: document.getElementById("c-specialization").value.trim(),
      };
      if (Object.values(payload).some((value) => !String(value).trim())) {
        alertBox.textContent = "All cabin fields are required.";
        alertBox.classList.remove("hidden");
        return;
      }
      try {
        const id = document.getElementById("c-edit-id").value;
        await api(`/api/faculty/${id}`, { method: "PUT", body: JSON.stringify(payload) });
        document.getElementById("edit-cabin-modal").classList.add("hidden");
        showToast("Faculty cabin updated in SQLite!", "success");
        await loadFaculty();
      } catch (err) {
        alertBox.textContent = err.message;
        alertBox.classList.remove("hidden");
      }
    });
  }

  // ==================== BOOTSTRAP ====================
  async function boot() {
    if (window.location.protocol === "file:") {
      document.getElementById("file-protocol-warning").classList.remove("hidden");
    }

    initPasswordToggles();
    initAuthPortal();
    initNavigation();
    initMapControls();
    initSearchPage();
    initHostelsPage();
    initFacultyPage();
    initModals();

    window.DijkstraUI.init({
      api,
      toast: showToast,
      onNavigateMap: () => navigateTo("map"),
      onRouteSaved: loadMembersAndRoutes,
    });

    await loadPublicStats();

    try {
      const me = await api("/api/auth/me");
      if (me.authenticated && me.user) {
        state.user = me.user;
        await enterApplication();
      }
    } catch (_) {
      // Stay on Auth Portal
    }
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
