/**
 * SISTec GN NavSphere — Interactive SVG Campus Map & Multi-Floor Blueprints.
 * Faithfully mirrors the SISTec GN campus layout and Ground/1st/2nd floor plans,
 * plus Block B, Labs, Library, Admin, Mess, Boys Hostel (55 rooms) & Girls Hostel (55 rooms).
 */

window.CampusMap = (function () {
  const SVG_NS = "http://www.w3.org/2000/svg";

  const state = {
    layer: "campus",
    zoom: 1,
    panX: 0,
    panY: 0,
    dragging: false,
    dragStartX: 0,
    dragStartY: 0,
    selectedLocId: null,
    youAreHereNodeId: "NODE_GATE",
    activeRoute: null,
    locationsById: {},
    nodesById: {},
    onSelectLocation: null,
  };

  function el(tag, attrs, textContent) {
    const node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach((k) => node.setAttribute(k, String(attrs[k])));
    }
    if (textContent !== undefined && textContent !== null) {
      node.textContent = String(textContent);
    }
    return node;
  }

  function addClickableRect(parent, locId, x, y, w, h, fill, stroke, rx, titleLines, subLine, badge) {
    const g = el("g", { class: "map-clickable", "data-loc-id": locId });
    const isSel = state.selectedLocId === locId;
    const rect = el("rect", {
      x,
      y,
      width: w,
      height: h,
      rx: rx || 6,
      fill,
      stroke: isSel ? "#eab308" : (stroke || "#1e3a5f"),
      "stroke-width": isSel ? 4 : 2,
      class: isSel ? "map-selected-shape" : "",
    });
    g.appendChild(rect);

    const cx = x + w / 2;
    const lines = Array.isArray(titleLines) ? titleLines : [titleLines];
    const baseY = y + h / 2 - ((lines.length - 1) * 7) - (subLine ? 5 : 0);

    lines.forEach((line, i) => {
      const t = el(
        "text",
        {
          x: cx,
          y: baseY + i * 15,
          "text-anchor": "middle",
          "font-size": w < 110 ? "11" : "12.5",
          "font-weight": "700",
          fill: "#0f172a",
          "font-family": "Segoe UI, sans-serif",
        },
        line
      );
      g.appendChild(t);
    });

    if (subLine) {
      g.appendChild(
        el(
          "text",
          {
            x: cx,
            y: baseY + lines.length * 15 + 2,
            "text-anchor": "middle",
            "font-size": "10",
            "font-weight": "600",
            fill: "#475569",
            "font-family": "Segoe UI, sans-serif",
          },
          subLine
        )
      );
    }

    if (badge) {
      g.appendChild(
        el("rect", {
          x: x + 6,
          y: y + 5,
          width: badge.length * 6.5 + 10,
          height: 15,
          rx: 4,
          fill: "#0f2a56",
        })
      );
      g.appendChild(
        el(
          "text",
          {
            x: x + 11,
            y: y + 15.5,
            "font-size": "9",
            "font-weight": "700",
            fill: "#fde047",
            "font-family": "Segoe UI, sans-serif",
          },
          badge
        )
      );
    }

    parent.appendChild(g);
    return g;
  }

  function addStairsBlock(parent, x, y, w, h, label) {
    const g = el("g");
    g.appendChild(
      el("rect", {
        x,
        y,
        width: w,
        height: h,
        fill: "#cbd5e1",
        stroke: "#334155",
        "stroke-width": 2,
      })
    );
    const steps = 8;
    const stepH = (h - 28) / steps;
    for (let i = 0; i < steps; i++) {
      g.appendChild(
        el("line", {
          x1: x + 5,
          y1: y + 24 + i * stepH,
          x2: x + w - 5,
          y2: y + 24 + i * stepH,
          stroke: "#475569",
          "stroke-width": 1.3,
        })
      );
    }
    g.appendChild(
      el(
        "text",
        {
          x: x + w / 2,
          y: y + 16,
          "text-anchor": "middle",
          "font-size": "11",
          "font-weight": "700",
          fill: "#0f172a",
        },
        label || "Stairs"
      )
    );
    parent.appendChild(g);
  }

  function addHeaderBanner(svg, title, subtitle) {
    svg.appendChild(
      el("rect", { x: 0, y: 0, width: 1000, height: 52, fill: "#0f2a56" })
    );
    svg.appendChild(
      el(
        "text",
        {
          x: 24,
          y: 26,
          "font-size": "17",
          "font-weight": "800",
          fill: "#ffffff",
          "font-family": "Segoe UI, sans-serif",
        },
        title
      )
    );
    svg.appendChild(
      el(
        "text",
        {
          x: 24,
          y: 43,
          "font-size": "11.5",
          fill: "#cbd5e1",
          "font-family": "Segoe UI, sans-serif",
        },
        subtitle
      )
    );
    svg.appendChild(
      el(
        "text",
        {
          x: 976,
          y: 31,
          "text-anchor": "end",
          "font-size": "11.5",
          "font-weight": "600",
          fill: "#fde047",
          "font-family": "Segoe UI, sans-serif",
        },
        "SISTec GN • Learn • Innovate • Excel"
      )
    );
  }

  function renderCampusAerial(svg, routeData, showYouAreHere) {
    // Background grass & roads
    svg.appendChild(el("rect", { x: 0, y: 0, width: 1000, height: 720, fill: "#d9ebd2" }));

    // Outer West Road (To Airport) & East Road (To Bhopal)
    svg.appendChild(el("rect", { x: 8, y: 0, width: 52, height: 720, fill: "#334155" }));
    svg.appendChild(el("line", { x1: 34, y1: 12, x2: 34, y2: 708, stroke: "#cbd5e1", "stroke-width": 2, "stroke-dasharray": "14 10" }));
    const airportTxt = el("text", {
      x: 34,
      y: 360,
      "text-anchor": "middle",
      "font-size": "13",
      "font-weight": "700",
      fill: "#ffffff",
      transform: "rotate(-90 34 360)",
    }, "← To Airport (Gandhi Nagar)");
    svg.appendChild(airportTxt);

    svg.appendChild(el("rect", { x: 940, y: 0, width: 52, height: 720, fill: "#334155" }));
    svg.appendChild(el("line", { x1: 966, y1: 12, x2: 966, y2: 708, stroke: "#cbd5e1", "stroke-width": 2, "stroke-dasharray": "14 10" }));
    const bhopalTxt = el("text", {
      x: 966,
      y: 360,
      "text-anchor": "middle",
      "font-size": "13",
      "font-weight": "700",
      fill: "#ffffff",
      transform: "rotate(-90 966 360)",
    }, "← To Bhopal");
    svg.appendChild(bhopalTxt);

    // Campus Perimeter Border
    svg.appendChild(el("rect", { x: 64, y: 18, width: 872, height: 684, rx: 14, fill: "#cfe6c6", stroke: "#65a30d", "stroke-width": 2 }));

    // Walkways & Internal Paved Roads (matching graph edges!)
    const roads = [
      { x: 284, y: 175, w: 392, h: 20 },  // North Avenue
      { x: 284, y: 515, w: 382, h: 20 },  // South Drive
      { x: 284, y: 175, w: 22, h: 360 },   // West Promenade
      { x: 654, y: 175, w: 22, h: 360 },   // East Promenade
      { x: 468, y: 175, w: 28, h: 485 },   // Central Axis (Gate -> Plaza -> Ground -> Block A)
    ];
    roads.forEach((r) => {
      svg.appendChild(el("rect", { x: r.x, y: r.y, width: r.w, height: r.h, rx: 5, fill: "#cbd5e1", stroke: "#94a3b8", "stroke-width": 1.2 }));
    });

    // Decorative Campus Trees along avenues
    const trees = [
      [78, 38], [130, 38], [245, 38], [320, 38], [640, 38], [720, 38], [890, 38],
      [308, 240], [308, 320], [308, 400], [652, 240], [652, 320], [652, 400],
      [78, 675], [375, 675], [590, 675], [905, 675],
    ];
    trees.forEach(([tx, ty]) => {
      svg.appendChild(el("circle", { cx: tx, cy: ty, r: 9, fill: "#15803d", opacity: "0.85" }));
      svg.appendChild(el("circle", { cx: tx - 2, cy: ty - 2, r: 5, fill: "#22c55e", opacity: "0.85" }));
    });

    // North Compass
    svg.appendChild(el("circle", { cx: 906, cy: 44, r: 18, fill: "#ffffff", stroke: "#0f2a56", "stroke-width": 2 }));
    svg.appendChild(el("polygon", { points: "906,29 900,45 906,41 912,45", fill: "#0f2a56" }));
    svg.appendChild(el("text", { x: 906, y: 58, "text-anchor": "middle", "font-size": "10", "font-weight": "800", fill: "#0f2a56" }, "N"));

    // CENTRAL GROUND (center lawn + fountain)
    const cg = el("g", { class: "map-clickable", "data-loc-id": "LOC_GROUND" });
    cg.appendChild(el("rect", { x: 325, y: 210, width: 314, height: 224, rx: 12, fill: "#4ade80", stroke: "#15803d", "stroke-width": 2.5 }));
    cg.appendChild(el("rect", { x: 337, y: 222, width: 290, height: 200, rx: 8, fill: "#22c55e", opacity: "0.5" }));
    cg.appendChild(el("circle", { cx: 482, cy: 322, r: 24, fill: "#bae6fd", stroke: "#0284c7", "stroke-width": 3 }));
    cg.appendChild(el("circle", { cx: 482, cy: 322, r: 9, fill: "#38bdf8" }));
    cg.appendChild(el("text", { x: 482, y: 280, "text-anchor": "middle", "font-size": "17", "font-weight": "800", fill: "#052e16" }, "Central Ground"));
    cg.appendChild(el("text", { x: 482, y: 368, "text-anchor": "middle", "font-size": "11", "font-weight": "600", fill: "#064e3b" }, "Fountain Plaza & Assembly Lawn"));
    svg.appendChild(cg);

    // Entry Roundabout Plaza
    svg.appendChild(el("circle", { cx: 482, cy: 525, r: 34, fill: "#94a3b8", stroke: "#475569", "stroke-width": 2 }));
    svg.appendChild(el("circle", { cx: 482, cy: 525, r: 16, fill: "#4ade80", stroke: "#15803d", "stroke-width": 2 }));

    // WEST COLUMN: Boys Hostel A, Girls Hostel B, Mess, Library, Canteen, Parking
    addClickableRect(svg, "LOC_HB_WARDEN", 84, 58, 190, 94, "#fef3c7", "#b45309", 8, ["Hostel Block A", "(Boys Hostel)"], "55 Rooms: BH-101 to BH-318", "BOYS");
    addClickableRect(svg, "LOC_HG_WARDEN", 84, 166, 190, 86, "#fce7f3", "#be185d", 8, ["Hostel Block B", "(Girls Hostel)"], "55 Rooms: GH-101 to GH-318", "GIRLS");
    addClickableRect(svg, "LOC_MESS_BOYS", 84, 266, 190, 86, "#ffedd5", "#c2410c", 8, ["Central Student Mess", "& Dining Hall"], "Boys Wing & Girls Wing", "MESS");
    addClickableRect(svg, "LOC_LIB_MAIN", 84, 366, 190, 86, "#e0f2fe", "#0369a1", 8, ["Central Library"], "Reading Hall & E-Journals", "LIB");
    addClickableRect(svg, "LOC_CANTEEN", 84, 466, 190, 68, "#fef9c3", "#a16207", 8, ["Campus Canteen"], "Snacks, Tea & Fast Food", null);

    // Parking Area with bay lines
    const pk = addClickableRect(svg, "LOC_PARKING", 84, 548, 258, 104, "#475569", "#1e293b", 8, ["Parking Area"], "Two-Wheeler & Car Bays", "P");
    for (let px = 104; px <= 318; px += 26) {
      pk.appendChild(el("line", { x1: px, y1: 626, x2: px, y2: 646, stroke: "#cbd5e1", "stroke-width": 1.5 }));
    }
    pk.querySelectorAll("text").forEach((t) => t.setAttribute("fill", "#ffffff"));

    // TOP-CENTER: Academic Block - A (Main Multi-Floor Building)
    addClickableRect(svg, "LOC_LOBBY", 312, 58, 340, 108, "#e2e8f0", "#0f2a56", 10, ["Academic Block - A"], "GF (G-101..), 1F (F-201.., Cabins), 2F (S-301..)", "3 FLOORS");

    // EAST COLUMN: Academic Block - B, Computer Labs Block, Administrative Block, Sports Area
    addClickableRect(svg, "LOC_B101", 690, 58, 224, 114, "#e0e7ff", "#3730a3", 8, ["Academic Block - B"], "B-101..201, T&P Cell, IoT & Faculty Cabins", "BLOCK B");
    addClickableRect(svg, "LOC_CL_AI", 690, 212, 224, 134, "#ede9fe", "#5b21b6", 8, ["Computer Labs Block"], "AI/ML, Data Science, Cloud, Cyber & Server", "LABS");
    addClickableRect(svg, "LOC_ADM_DIR", 672, 392, 242, 106, "#dbeafe", "#1d4ed8", 8, ["Administrative Block"], "Director, Registrar, Accounts, Exam & Medical", "ADMIN");

    // Sports Area (Basketball court graphic)
    const sp = addClickableRect(svg, "LOC_SPORTS", 672, 532, 242, 120, "#bbf7d0", "#166534", 8, ["Sports Area"], "Basketball, Volleyball & Athletics", "SPORTS");
    sp.appendChild(el("rect", { x: 702, y: 552, width: 82, height: 80, rx: 4, fill: "#ea580c", opacity: "0.28", stroke: "#9a3412", "stroke-width": 1.5 }));
    sp.appendChild(el("circle", { cx: 743, cy: 592, r: 10, fill: "none", stroke: "#9a3412", "stroke-width": 1.3 }));

    // MAIN ENTRANCE (GATE)
    const gate = addClickableRect(svg, "LOC_GATE", 398, 622, 168, 56, "#0f2a56", "#eab308", 9, ["Main Entrance (Gate)"], "24x7 Security Checkpost", null);
    gate.querySelectorAll("text").forEach((t, idx) => t.setAttribute("fill", idx === 0 ? "#ffffff" : "#fde047"));

    // Overlay Dijkstra Route if present
    if (routeData && routeData.path_nodes && routeData.path_nodes.length > 0) {
      drawDijkstraOverlay(svg, routeData);
    }

    // Draw "You Are Here" Pin
    if (showYouAreHere && state.nodesById[state.youAreHereNodeId]) {
      const n = state.nodesById[state.youAreHereNodeId];
      const pin = el("g");
      pin.appendChild(el("circle", { cx: n.x, cy: n.y, r: 14, fill: "rgba(220, 38, 38, 0.22)" }));
      pin.appendChild(el("circle", { cx: n.x, cy: n.y, r: 7, fill: "#dc2626", stroke: "#ffffff", "stroke-width": 2.5 }));
      pin.appendChild(el("rect", { x: n.x - 42, y: n.y - 31, width: 84, height: 18, rx: 9, fill: "#dc2626" }));
      pin.appendChild(el("text", { x: n.x, y: n.y - 18.5, "text-anchor": "middle", "font-size": "9.5", "font-weight": "800", fill: "#ffffff" }, "YOU ARE HERE"));
      svg.appendChild(pin);
    }
  }

  function drawDijkstraOverlay(svg, routeData) {
    const pts = routeData.path_nodes.map((n) => `${n.x},${n.y}`).join(" ");
    if (routeData.path_nodes.length >= 2) {
      svg.appendChild(el("polyline", { points: pts, class: "dijkstra-path-glow" }));
      svg.appendChild(el("polyline", { points: pts, class: "dijkstra-path-line" }));
    }
    const first = routeData.path_nodes[0];
    const last = routeData.path_nodes[routeData.path_nodes.length - 1];

    // Intermediate waypoint markers
    routeData.path_nodes.slice(1, -1).forEach((n) => {
      svg.appendChild(el("circle", { cx: n.x, cy: n.y, r: 4.5, fill: "#fde047", stroke: "#991b1b", "stroke-width": 1.8 }));
    });

    // Start marker
    svg.appendChild(el("circle", { cx: first.x, cy: first.y, r: 9, fill: "#16a34a", stroke: "#ffffff", "stroke-width": 2.5 }));
    svg.appendChild(el("text", { x: first.x, y: first.y + 3.5, "text-anchor": "middle", "font-size": "9.5", "font-weight": "800", fill: "#ffffff" }, "S"));

    // End marker
    svg.appendChild(el("circle", { cx: last.x, cy: last.y, r: 10, fill: "#dc2626", stroke: "#ffffff", "stroke-width": 2.5 }));
    svg.appendChild(el("text", { x: last.x, y: last.y + 3.5, "text-anchor": "middle", "font-size": "9.5", "font-weight": "800", fill: "#ffffff" }, "D"));
  }

  function renderAcademicFloor(svg, floorKey) {
    svg.appendChild(el("rect", { x: 0, y: 0, width: 1000, height: 720, fill: "#f1f5f9" }));

    if (floorKey === "acad-a-gf") {
      addHeaderBanner(svg, "Ground Floor — Academic Block A", "Click any classroom, lab, office, or lobby to inspect or route here");
      // Outer shell
      svg.appendChild(el("rect", { x: 40, y: 120, width: 920, height: 470, rx: 10, fill: "#ffffff", stroke: "#0f2a56", "stroke-width": 3 }));
      addStairsBlock(svg, 46, 128, 76, 454, "West Stairs");
      addStairsBlock(svg, 878, 128, 76, 454, "East Stairs");

      // Central horizontal corridor
      svg.appendChild(el("rect", { x: 126, y: 318, width: 748, height: 64, fill: "#fef3c7", stroke: "#cbd5e1", "stroke-width": 1.5 }));
      svg.appendChild(el("text", { x: 500, y: 355, "text-anchor": "middle", "font-size": "13", "font-weight": "700", fill: "#78350f" }, "GROUND FLOOR CORRIDOR & LIFT ACCESS"));

      // Top row: G-101, G-102, Computer Lab-1, Computer Lab-2
      addClickableRect(svg, "LOC_G101", 132, 134, 178, 176, "#e0f2fe", "#0369a1", 8, ["Classroom", "G-101"], "70 Seats • Smart Board", "ROOM");
      addClickableRect(svg, "LOC_G102", 318, 134, 178, 176, "#e0f2fe", "#0369a1", 8, ["Classroom", "G-102"], "70 Seats • Projector", "ROOM");
      addClickableRect(svg, "LOC_LAB1", 504, 134, 178, 176, "#ede9fe", "#5b21b6", 8, ["Computer Lab-1"], "60 Systems • C/Python", "LAB");
      addClickableRect(svg, "LOC_LAB2", 690, 134, 180, 176, "#ede9fe", "#5b21b6", 8, ["Computer Lab-2"], "60 Systems • DBMS/Web", "LAB");

      // Bottom row: Reception & Enquiry, Admin Office, Lobby, Principal Office, Washrooms
      addClickableRect(svg, "LOC_RECEPTION", 132, 390, 136, 190, "#f1f5f9", "#475569", 8, ["Reception &", "Enquiry"], "Helpdesk", "DESK");
      addClickableRect(svg, "LOC_ADMIN_A", 276, 390, 128, 190, "#ffedd5", "#c2410c", 8, ["Admin Office"], "Student Records", "ADMIN");
      addClickableRect(svg, "LOC_LOBBY", 412, 390, 176, 190, "#fef3c7", "#b45309", 8, ["Main Lobby"], "Main Entrance Doors", "ENTRY");
      addClickableRect(svg, "LOC_PRINCIPAL", 596, 390, 146, 190, "#f3e8ff", "#6b21a8", 8, ["Principal", "Office"], "Dr. Swati Saxena", "CABIN");
      addClickableRect(svg, "LOC_GF_WASH", 750, 390, 120, 190, "#dcfce7", "#15803d", 8, ["Washrooms"], "Men & Women", "WC");

      // Main Entrance pill at bottom
      svg.appendChild(el("rect", { x: 432, y: 572, width: 136, height: 32, rx: 16, fill: "#0f2a56" }));
      svg.appendChild(el("text", { x: 500, y: 593, "text-anchor": "middle", "font-size": "12", "font-weight": "700", fill: "#ffffff" }, "Main Entrance"));
      return;
    }

    if (floorKey === "acad-a-ff") {
      addHeaderBanner(svg, "First Floor — Academic Block A & Faculty Cabins", "Includes F-201, F-202, Seminar Hall, HOD Office, Staff Room, Dept Library & Cabins FC-101..FC-106");
      svg.appendChild(el("rect", { x: 40, y: 100, width: 920, height: 550, rx: 10, fill: "#ffffff", stroke: "#0f2a56", "stroke-width": 3 }));
      addStairsBlock(svg, 46, 108, 76, 352, "West Stairs");
      addStairsBlock(svg, 878, 108, 76, 352, "East Stairs");

      svg.appendChild(el("rect", { x: 126, y: 266, width: 748, height: 48, fill: "#fef3c7", stroke: "#cbd5e1", "stroke-width": 1.5 }));
      svg.appendChild(el("text", { x: 500, y: 295, "text-anchor": "middle", "font-size": "12.5", "font-weight": "700", fill: "#78350f" }, "FIRST FLOOR CENTRAL CORRIDOR"));

      // Top row: F-201, F-202, Seminar Hall, Faculty Room
      addClickableRect(svg, "LOC_F201", 132, 112, 178, 146, "#e0f2fe", "#0369a1", 8, ["Classroom", "F-201"], "70 Seats", "ROOM");
      addClickableRect(svg, "LOC_F202", 318, 112, 178, 146, "#e0f2fe", "#0369a1", 8, ["Classroom", "F-202"], "70 Seats", "ROOM");
      addClickableRect(svg, "LOC_SEMINAR", 504, 112, 178, 146, "#dbeafe", "#1d4ed8", 8, ["Seminar Hall"], "180 Seats • AC", "HALL");
      addClickableRect(svg, "LOC_FACULTY_RM", 690, 112, 180, 146, "#f3e8ff", "#6b21a8", 8, ["Faculty Room"], "Cabins FC-101..106", "SUITE");

      // Bottom row: HOD Office, Staff Room, Corridor Lounge, Library, Washrooms
      addClickableRect(svg, "LOC_HOD_CSE", 132, 322, 148, 138, "#f3e8ff", "#6b21a8", 8, ["HOD Office", "(CSE)"], "Dr. Ajitabh Verma", "CABIN");
      addClickableRect(svg, "LOC_STAFF_RM", 288, 322, 146, 138, "#ffedd5", "#c2410c", 8, ["Staff Room"], "Teaching Staff", "STAFF");
      svg.appendChild(el("rect", { x: 442, y: 322, width: 158, height: 138, rx: 8, fill: "#fef3c7", stroke: "#cbd5e1", "stroke-width": 1.5 }));
      svg.appendChild(el("text", { x: 521, y: 396, "text-anchor": "middle", "font-size": "13", "font-weight": "700", fill: "#78350f" }, "Lobby / Atrium"));
      addClickableRect(svg, "LOC_DEPT_LIB", 608, 322, 140, 138, "#e0f2fe", "#0369a1", 8, ["Dept. Library"], "Journals & Books", "LIB");
      addClickableRect(svg, "LOC_FF_WASH", 756, 322, 114, 138, "#dcfce7", "#15803d", 8, ["Washrooms"], "Men & Women", "WC");

      // Expanded Individual Faculty Cabins Strip at bottom!
      svg.appendChild(el("text", { x: 64, y: 490, "font-size": "13", "font-weight": "800", fill: "#0f2a56" }, "Individual Cabins inside Faculty Room (1st Floor East):"));
      const cabins = [
        ["LOC_FC101", "FC-101", "Dr. Ananya Verma"],
        ["LOC_FC102", "FC-102", "Prof. R. Deshmukh"],
        ["LOC_FC103", "FC-103", "Prof. Neha Tiwari"],
        ["LOC_FC104", "FC-104", "Dr. V. Kulkarni"],
        ["LOC_FC105", "FC-105", "Prof. Priya Nair"],
        ["LOC_FC106", "FC-106", "Prof. Amitabh Joshi"],
      ];
      cabins.forEach(([id, code, name], idx) => {
        addClickableRect(svg, id, 64 + idx * 146, 504, 138, 120, "#f3e8ff", "#7c3aed", 8, [code, name], "Click for hours", "CABIN");
      });
      return;
    }

    if (floorKey === "acad-a-sf") {
      addHeaderBanner(svg, "Second Floor — Academic Block A", "Project Lab, S-301, S-302, Research Lab, Conference Room, Computer Lab-3 & Dept Office");
      svg.appendChild(el("rect", { x: 40, y: 120, width: 920, height: 470, rx: 10, fill: "#ffffff", stroke: "#0f2a56", "stroke-width": 3 }));
      addStairsBlock(svg, 46, 128, 76, 454, "West Stairs");
      addStairsBlock(svg, 878, 128, 76, 454, "East Stairs");

      svg.appendChild(el("rect", { x: 126, y: 318, width: 748, height: 64, fill: "#fef3c7", stroke: "#cbd5e1", "stroke-width": 1.5 }));
      svg.appendChild(el("text", { x: 500, y: 355, "text-anchor": "middle", "font-size": "13", "font-weight": "700", fill: "#78350f" }, "SECOND FLOOR CORRIDOR"));

      // Top row: Project Lab, S-301, S-302, Research Lab
      addClickableRect(svg, "LOC_PROJ_LAB", 132, 134, 178, 176, "#ede9fe", "#5b21b6", 8, ["Project Lab"], "Minor & Major Builds", "LAB");
      addClickableRect(svg, "LOC_S301", 318, 134, 178, 176, "#e0f2fe", "#0369a1", 8, ["Classroom", "S-301"], "70 Seats", "ROOM");
      addClickableRect(svg, "LOC_S302", 504, 134, 178, 176, "#e0f2fe", "#0369a1", 8, ["Classroom", "S-302"], "70 Seats", "ROOM");
      addClickableRect(svg, "LOC_RES_LAB", 690, 134, 180, 176, "#ede9fe", "#5b21b6", 8, ["Research Lab"], "GPU & Innovation", "R&D");

      // Bottom row: Conference Room, Computer Lab-3, Corridor, Department Office, Washrooms
      addClickableRect(svg, "LOC_CONF_RM", 132, 390, 152, 190, "#dbeafe", "#1d4ed8", 8, ["Conference", "Room"], "30-Seat Boardroom", "HALL");
      addClickableRect(svg, "LOC_LAB3", 292, 390, 156, 190, "#ede9fe", "#5b21b6", 8, ["Computer", "Lab-3"], "60 Systems • SE/Test", "LAB");
      svg.appendChild(el("rect", { x: 456, y: 390, width: 136, height: 190, rx: 8, fill: "#fef3c7", stroke: "#cbd5e1", "stroke-width": 1.5 }));
      svg.appendChild(el("text", { x: 524, y: 490, "text-anchor": "middle", "font-size": "13", "font-weight": "700", fill: "#78350f" }, "Central Corridor"));
      addClickableRect(svg, "LOC_DEPT_OFF", 600, 390, 146, 190, "#ffedd5", "#c2410c", 8, ["Department", "Office"], "CSE & IT Desk", "OFFICE");
      addClickableRect(svg, "LOC_SF_WASH", 754, 390, 116, 190, "#dcfce7", "#15803d", 8, ["Washrooms"], "Men & Women", "WC");
      return;
    }

    if (floorKey === "acad-b") {
      addHeaderBanner(svg, "Academic Block B — Classrooms, Science/IoT Labs, T&P Cell & Faculty Cabins", "Ground & First Floor overview of Academic Block B");
      svg.appendChild(el("rect", { x: 40, y: 80, width: 920, height: 280, rx: 10, fill: "#ffffff", stroke: "#3730a3", "stroke-width": 2.5 }));
      svg.appendChild(el("text", { x: 60, y: 108, "font-size": "14", "font-weight": "800", fill: "#3730a3" }, "Ground Floor — Lecture Halls & Applied Science Labs"));
      addClickableRect(svg, "LOC_B101", 60, 124, 170, 212, "#e0f2fe", "#0369a1", 8, ["Lecture Hall", "B-101"], "75 Seats", "ROOM");
      addClickableRect(svg, "LOC_B102", 242, 124, 170, 212, "#e0f2fe", "#0369a1", 8, ["Lecture Hall", "B-102"], "75 Seats", "ROOM");
      addClickableRect(svg, "LOC_B_PHY", 424, 124, 170, 212, "#ede9fe", "#5b21b6", 8, ["Physics Lab"], "Optics & Lasers", "LAB");
      addClickableRect(svg, "LOC_B_CHEM", 606, 124, 170, 212, "#ede9fe", "#5b21b6", 8, ["Chemistry Lab"], "Analytical Lab", "LAB");
      addClickableRect(svg, "LOC_B_FC04", 788, 124, 152, 212, "#f3e8ff", "#7c3aed", 8, ["B-FC-04", "Dr. R. Chouhan"], "Applied Sciences", "CABIN");

      svg.appendChild(el("rect", { x: 40, y: 382, width: 920, height: 300, rx: 10, fill: "#ffffff", stroke: "#3730a3", "stroke-width": 2.5 }));
      svg.appendChild(el("text", { x: 60, y: 410, "font-size": "14", "font-weight": "800", fill: "#3730a3" }, "First Floor — T&P Cell, IoT Lab & Department HOD Cabins"));
      addClickableRect(svg, "LOC_B201", 60, 426, 130, 120, "#e0f2fe", "#0369a1", 8, ["Hall B-201"], "70 Seats", "ROOM");
      addClickableRect(svg, "LOC_B_IOT", 200, 426, 170, 120, "#ede9fe", "#5b21b6", 8, ["Robotics &", "IoT Lab"], "3D Printer • Kits", "LAB");
      addClickableRect(svg, "LOC_B_TP", 380, 426, 220, 120, "#ffedd5", "#c2410c", 8, ["Training & Placement", "(T&P) Cell"], "Interview & GD Rooms", "T&P");
      addClickableRect(svg, "LOC_B_FC01", 612, 426, 160, 120, "#f3e8ff", "#7c3aed", 8, ["B-FC-01", "Dr. S. Mishra"], "HOD (ECE)", "CABIN");
      addClickableRect(svg, "LOC_B_FC02", 782, 426, 158, 120, "#f3e8ff", "#7c3aed", 8, ["B-FC-02", "Prof. K. Saxena"], "HOD (AI & ML)", "CABIN");

      addClickableRect(svg, "LOC_B_FC03", 60, 560, 286, 104, "#f3e8ff", "#7c3aed", 8, ["B-FC-03 — Prof. Manish Dubey"], "Training & Placement Officer Cabin", "CABIN");
      addClickableRect(svg, "LOC_B_FC05", 358, 560, 286, 104, "#f3e8ff", "#7c3aed", 8, ["B-FC-05 — Prof. Harshvardhan Patel"], "Mechanical Engineering Cabin", "CABIN");
      addClickableRect(svg, "LOC_B_FC06", 656, 560, 284, 104, "#f3e8ff", "#7c3aed", 8, ["B-FC-06 — Prof. Shreya Agrawal"], "Civil Engineering Cabin", "CABIN");
      return;
    }

    if (floorKey === "labs-lib") {
      addHeaderBanner(svg, "Computer Labs Block & Central Library", "Detailed rooms inside Computer Labs Block (East) & Central Library (West)");
      // Left: Central Library
      svg.appendChild(el("rect", { x: 36, y: 78, width: 446, height: 604, rx: 10, fill: "#ffffff", stroke: "#0369a1", "stroke-width": 2.5 }));
      svg.appendChild(el("text", { x: 56, y: 108, "font-size": "15", "font-weight": "800", fill: "#0369a1" }, "Central Library Block (West Wing)"));
      addClickableRect(svg, "LOC_LIB_MAIN", 56, 128, 406, 200, "#e0f2fe", "#0369a1", 8, ["Central Reading Hall"], "220 Silent Study Seats • 35,000+ Books", "LIBRARY");
      addClickableRect(svg, "LOC_LIB_DIGI", 56, 342, 406, 150, "#dbeafe", "#1d4ed8", 8, ["Digital Library & E-Journals"], "45 Terminals • IEEE / NPTEL / Springer", "DIGITAL");
      addClickableRect(svg, "LOC_LIB_ISSUE", 56, 506, 196, 154, "#fef3c7", "#b45309", 8, ["Issue & Return", "Counter"], "RFID Desk", "DESK");
      addClickableRect(svg, "LOC_LIB_CABIN", 266, 506, 196, 154, "#f3e8ff", "#7c3aed", 8, ["Chief Librarian", "Cabin"], "Mrs. S. Shrivastava", "CABIN");

      // Right: Computer Labs Block
      svg.appendChild(el("rect", { x: 514, y: 78, width: 450, height: 604, rx: 10, fill: "#ffffff", stroke: "#5b21b6", "stroke-width": 2.5 }));
      svg.appendChild(el("text", { x: 534, y: 108, "font-size": "15", "font-weight": "800", fill: "#5b21b6" }, "Computer Labs Block (East Wing)"));
      addClickableRect(svg, "LOC_CL_AI", 534, 128, 200, 170, "#ede9fe", "#5b21b6", 8, ["AI & ML Lab"], "64 GPU-Ready PCs", "GF LAB");
      addClickableRect(svg, "LOC_CL_DS", 746, 128, 198, 170, "#ede9fe", "#5b21b6", 8, ["Data Science", "& Big Data Lab"], "60 Workstations", "GF LAB");
      addClickableRect(svg, "LOC_CL_CLOUD", 534, 312, 200, 170, "#e0e7ff", "#3730a3", 8, ["Cloud & DevOps", "Lab"], "60 Systems • 1F", "1F LAB");
      addClickableRect(svg, "LOC_CL_CYBER", 746, 312, 198, 170, "#e0e7ff", "#3730a3", 8, ["Cybersecurity &", "Network Lab"], "Cisco Rack • 1F", "1F LAB");
      addClickableRect(svg, "LOC_CL_SERVER", 534, 496, 200, 164, "#fee2e2", "#b91c1c", 8, ["Central Server", "& NOC Room"], "24x7 Monitored", "NOC");
      addClickableRect(svg, "LOC_CL_CABIN", 746, 496, 198, 164, "#f3e8ff", "#7c3aed", 8, ["Cabin CL-01", "Mr. Deepak Soni"], "Labs In-Charge", "CABIN");
      return;
    }

    if (floorKey === "hostel-mess") {
      addHeaderBanner(svg, "Hostel Complex (Boys & Girls — 110 Rooms) & Central Student Mess", "Click any wing, warden cabin, or mess hall — or open the 110-Room Hostel Directory");
      // Boys Hostel Block A
      svg.appendChild(el("rect", { x: 36, y: 78, width: 454, height: 340, rx: 10, fill: "#ffffff", stroke: "#b45309", "stroke-width": 2.5 }));
      svg.appendChild(el("text", { x: 56, y: 108, "font-size": "15", "font-weight": "800", fill: "#b45309" }, "Boys Hostel — Block A (55 Rooms: BH-101 to BH-318)"));
      addClickableRect(svg, "LOC_HB_WARDEN", 56, 124, 196, 124, "#f3e8ff", "#7c3aed", 8, ["Boys Warden", "Cabin"], "Mr. Rajeshwar Tiwari", "CABIN");
      addClickableRect(svg, "LOC_HB_COMMON", 268, 124, 202, 124, "#fef3c7", "#b45309", 8, ["Boys Common", "& TV Lounge"], "TT, Carrom, Wi-Fi", "LOUNGE");
      const bGrid = el("g", { class: "map-clickable", "data-open-hostel": "Boys" });
      bGrid.appendChild(el("rect", { x: 56, y: 262, width: 414, height: 136, rx: 8, fill: "#fffbeb", stroke: "#d97706", "stroke-width": 2 }));
      bGrid.appendChild(el("text", { x: 263, y: 298, "text-anchor": "middle", "font-size": "14", "font-weight": "800", fill: "#92400e" }, "GF: BH-101..118 | 1F: BH-201..219 | 2F: BH-301..318"));
      bGrid.appendChild(el("text", { x: 263, y: 326, "text-anchor": "middle", "font-size": "12", "font-weight": "600", fill: "#b45309" }, "Single AC, Double & Triple Sharing Rooms"));
      bGrid.appendChild(el("rect", { x: 148, y: 344, width: 230, height: 36, rx: 8, fill: "#b45309" }));
      bGrid.appendChild(el("text", { x: 263, y: 367, "text-anchor": "middle", "font-size": "12", "font-weight": "700", fill: "#ffffff" }, "Open All 55 Boys Rooms →"));
      svg.appendChild(bGrid);

      // Girls Hostel Block B
      svg.appendChild(el("rect", { x: 510, y: 78, width: 454, height: 340, rx: 10, fill: "#ffffff", stroke: "#be185d", "stroke-width": 2.5 }));
      svg.appendChild(el("text", { x: 530, y: 108, "font-size": "15", "font-weight": "800", fill: "#be185d" }, "Girls Hostel — Block B (55 Rooms: GH-101 to GH-318)"));
      addClickableRect(svg, "LOC_HG_WARDEN", 530, 124, 196, 124, "#f3e8ff", "#7c3aed", 8, ["Girls Warden", "Cabin"], "Mrs. Meenakshi Sharma", "CABIN");
      addClickableRect(svg, "LOC_HG_COMMON", 742, 124, 202, 124, "#fce7f3", "#be185d", 8, ["Girls Study &", "Recreation Hall"], "24x7 Security Wing", "LOUNGE");
      const gGrid = el("g", { class: "map-clickable", "data-open-hostel": "Girls" });
      gGrid.appendChild(el("rect", { x: 530, y: 262, width: 414, height: 136, rx: 8, fill: "#fdf2f8", stroke: "#db2777", "stroke-width": 2 }));
      gGrid.appendChild(el("text", { x: 737, y: 298, "text-anchor": "middle", "font-size": "14", "font-weight": "800", fill: "#9d174d" }, "GF: GH-101..118 | 1F: GH-201..219 | 2F: GH-301..318"));
      gGrid.appendChild(el("text", { x: 737, y: 326, "text-anchor": "middle", "font-size": "12", "font-weight": "600", fill: "#be185d" }, "Single AC, Double & Triple Sharing Rooms"));
      gGrid.appendChild(el("rect", { x: 622, y: 344, width: 230, height: 36, rx: 8, fill: "#be185d" }));
      gGrid.appendChild(el("text", { x: 737, y: 367, "text-anchor": "middle", "font-size": "12", "font-weight": "700", fill: "#ffffff" }, "Open All 55 Girls Rooms →"));
      svg.appendChild(gGrid);

      // Central Mess & Canteen Complex
      svg.appendChild(el("rect", { x: 36, y: 440, width: 928, height: 242, rx: 10, fill: "#ffffff", stroke: "#c2410c", "stroke-width": 2.5 }));
      svg.appendChild(el("text", { x: 56, y: 470, "font-size": "15", "font-weight": "800", fill: "#c2410c" }, "Central Student Mess & Campus Canteen Complex"));
      addClickableRect(svg, "LOC_MESS_BOYS", 56, 488, 224, 174, "#ffedd5", "#c2410c", 8, ["Boys Mess", "Dining Wing"], "250 Seats • 4 Meals/Day", "MESS");
      addClickableRect(svg, "LOC_MESS_GIRLS", 294, 488, 224, 174, "#fce7f3", "#be185d", 8, ["Girls Mess", "Dining Wing"], "200 Seats • 4 Meals/Day", "MESS");
      addClickableRect(svg, "LOC_MESS_CABIN", 532, 488, 198, 174, "#f3e8ff", "#7c3aed", 8, ["Mess Manager", "Cabin"], "Mr. Rakesh Yadav", "CABIN");
      addClickableRect(svg, "LOC_CANTEEN", 744, 488, 200, 174, "#fef9c3", "#a16207", 8, ["Campus Canteen"], "Snacks & Beverages", "CAFE");
      return;
    }

    if (floorKey === "admin") {
      addHeaderBanner(svg, "Administrative Block, Medical Room, Parking & Sports Complex", "Executive administration, student counters & outdoor campus facilities");
      svg.appendChild(el("rect", { x: 36, y: 78, width: 928, height: 380, rx: 10, fill: "#ffffff", stroke: "#1d4ed8", "stroke-width": 2.5 }));
      svg.appendChild(el("text", { x: 56, y: 108, "font-size": "15", "font-weight": "800", fill: "#1d4ed8" }, "Administrative Block (South-East Wing)"));
      addClickableRect(svg, "LOC_ADM_DIR", 56, 126, 286, 150, "#f3e8ff", "#7c3aed", 8, ["Director Executive Cabin"], "Dr. Keshavendra Choudhary", "CABIN");
      addClickableRect(svg, "LOC_ADM_REG", 356, 126, 286, 150, "#dbeafe", "#1d4ed8", 8, ["Registrar & Academic Cell"], "RGPV & Enrollment Desk", "OFFICE");
      addClickableRect(svg, "LOC_ADM_ACC", 656, 126, 288, 150, "#e0f2fe", "#0369a1", 8, ["Accounts & Fee Counter"], "Fee Payment & Receipts", "FINANCE");

      addClickableRect(svg, "LOC_ADM_EXAM", 56, 290, 286, 148, "#ffedd5", "#c2410c", 8, ["Examination & Results Cell"], "Admit Cards & Grade Sheets", "EXAM");
      addClickableRect(svg, "LOC_ADM_SCHOL", 356, 290, 286, 148, "#fef3c7", "#b45309", 8, ["Scholarship & Welfare"], "MP Scholarship & Bus Pass", "WELFARE");
      addClickableRect(svg, "LOC_MED_ROOM", 656, 290, 288, 148, "#fee2e2", "#dc2626", 8, ["First-Aid & Medical Room"], "Campus Infirmary • On-Call", "MEDICAL");

      // Outdoor bottom facilities
      addClickableRect(svg, "LOC_GATE", 36, 480, 294, 198, "#e0e7ff", "#0f2a56", 10, ["Main Entrance (Gate)"], "Gandhi Nagar Road Entry", "GATE");
      addClickableRect(svg, "LOC_PARKING", 352, 480, 294, 198, "#e2e8f0", "#334155", 10, ["Parking Area"], "350+ Vehicles Capacity", "PARKING");
      addClickableRect(svg, "LOC_SPORTS", 668, 480, 296, 198, "#dcfce7", "#15803d", 10, ["Sports Area"], "Basketball, Volleyball & Track", "SPORTS");
    }
  }

  function applyTransform(svg) {
    // Wrap or scale via viewBox manipulation or CSS transform on inner group
    const inner = svg.querySelector("#map-zoom-root");
    if (inner) {
      inner.setAttribute(
        "transform",
        `translate(${state.panX}, ${state.panY}) scale(${state.zoom})`
      );
    }
  }

  function renderMainMap() {
    const svg = document.getElementById("campus-svg");
    if (!svg) return;
    svg.innerHTML = "";
    const root = el("g", { id: "map-zoom-root" });
    svg.appendChild(root);

    if (state.layer === "campus") {
      renderCampusAerial(root, state.activeRoute, true);
    } else {
      renderAcademicFloor(root, state.layer);
    }
    applyTransform(svg);
  }

  function renderRoutePreview(svgElement, routeData) {
    if (!svgElement) return;
    svgElement.innerHTML = "";
    renderCampusAerial(svgElement, routeData, false);
  }

  function initInteractions(onSelectLocation, onOpenHostelWing) {
    state.onSelectLocation = onSelectLocation;
    const svg = document.getElementById("campus-svg");
    const viewport = document.getElementById("map-svg-viewport");
    if (!svg || !viewport) return;

    svg.addEventListener("click", (e) => {
      const hostelTrigger = e.target.closest("[data-open-hostel]");
      if (hostelTrigger && onOpenHostelWing) {
        onOpenHostelWing(hostelTrigger.getAttribute("data-open-hostel"));
        return;
      }
      const clickable = e.target.closest("[data-loc-id]");
      if (!clickable) return;
      const locId = clickable.getAttribute("data-loc-id");
      selectLocation(locId);
    });

    // Zoom controls
    const zIn = document.getElementById("map-zoom-in");
    const zOut = document.getElementById("map-zoom-out");
    const zReset = document.getElementById("map-zoom-reset");
    if (zIn) zIn.addEventListener("click", () => setZoom(state.zoom + 0.2));
    if (zOut) zOut.addEventListener("click", () => setZoom(state.zoom - 0.2));
    if (zReset) zReset.addEventListener("click", resetZoom);

    // Pan with mouse drag
    viewport.addEventListener("mousedown", (e) => {
      if (e.target.closest("[data-loc-id]") || e.target.closest("[data-open-hostel]")) {
        return;
      }
      state.dragging = true;
      state.dragStartX = e.clientX - state.panX;
      state.dragStartY = e.clientY - state.panY;
    });
    window.addEventListener("mousemove", (e) => {
      if (!state.dragging) return;
      state.panX = Math.max(-400, Math.min(400, e.clientX - state.dragStartX));
      state.panY = Math.max(-300, Math.min(300, e.clientY - state.dragStartY));
      applyTransform(svg);
    });
    window.addEventListener("mouseup", () => {
      state.dragging = false;
    });

    // Layer tabs
    document.querySelectorAll("#map-layer-tabs .layer-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        setLayer(btn.getAttribute("data-layer"));
      });
    });

    // You Are Here dropdown
    const yah = document.getElementById("map-you-are-here");
    if (yah) {
      yah.addEventListener("change", () => {
        state.youAreHereNodeId = yah.value;
        renderMainMap();
      });
    }
  }

  function setZoom(nextZoom) {
    state.zoom = Math.max(0.75, Math.min(2.4, Number(nextZoom.toFixed(2))));
    const svg = document.getElementById("campus-svg");
    if (svg) applyTransform(svg);
  }

  function resetZoom() {
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    const svg = document.getElementById("campus-svg");
    if (svg) applyTransform(svg);
  }

  function setLayer(layerKey) {
    state.layer = layerKey || "campus";
    resetZoom();
    document.querySelectorAll("#map-layer-tabs .layer-tab").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-layer") === state.layer);
    });
    renderMainMap();
  }

  function selectLocation(locId) {
    state.selectedLocId = locId;
    renderMainMap();
    if (state.onSelectLocation && state.locationsById[locId]) {
      state.onSelectLocation(state.locationsById[locId]);
    }
  }

  function layerForLocation(loc) {
    if (!loc) return "campus";
    if (loc.building === "Academic Block A") {
      if (loc.floor === "Ground Floor") return "acad-a-gf";
      if (loc.floor === "First Floor") return "acad-a-ff";
      if (loc.floor === "Second Floor") return "acad-a-sf";
    }
    if (loc.building === "Academic Block B") return "acad-b";
    if (loc.building === "Computer Labs Block" || loc.building === "Library Block") return "labs-lib";
    if (
      loc.building === "Boys Hostel (Block A)" ||
      loc.building === "Girls Hostel (Block B)" ||
      loc.building === "Mess Complex" ||
      loc.building === "Canteen"
    ) {
      return "hostel-mess";
    }
    if (loc.building === "Administrative Block") return "admin";
    return "campus";
  }

  function setData(locations, nodes) {
    state.locationsById = {};
    locations.forEach((l) => {
      state.locationsById[l.id] = l;
    });
    state.nodesById = {};
    nodes.forEach((n) => {
      state.nodesById[n.id] = n;
    });

    const yah = document.getElementById("map-you-are-here");
    if (yah) {
      yah.innerHTML = "";
      const keyNodes = nodes.filter((n) =>
        ["gate", "parking", "sports", "building", "landmark", "indoor"].includes(n.node_type)
      );
      keyNodes.forEach((n) => {
        const opt = document.createElement("option");
        opt.value = n.id;
        opt.textContent = n.name;
        if (n.id === state.youAreHereNodeId) opt.selected = true;
        yah.appendChild(opt);
      });
    }

    renderMainMap();
  }

  function setActiveRoute(routeData) {
    state.activeRoute = routeData;
    const banner = document.getElementById("map-route-banner");
    const clearBtn = document.getElementById("map-clear-route");
    if (routeData) {
      if (banner) {
        banner.classList.remove("hidden");
        banner.innerHTML = `
          <div>
            <strong>Active Dijkstra Route:</strong> ${routeData.from.label} &rarr; ${routeData.to.label}
            &nbsp;&bull;&nbsp; <strong>${routeData.total_distance_m} m</strong> (${routeData.walk_time_display})
          </div>
        `;
      }
      if (clearBtn) clearBtn.classList.remove("hidden");
      setLayer("campus");
    } else {
      if (banner) banner.classList.add("hidden");
      if (clearBtn) clearBtn.classList.add("hidden");
      renderMainMap();
    }
  }

  function getState() {
    return state;
  }

  return {
    initInteractions,
    setData,
    setLayer,
    selectLocation,
    layerForLocation,
    setActiveRoute,
    renderMainMap,
    renderRoutePreview,
    getState,
  };
})();
