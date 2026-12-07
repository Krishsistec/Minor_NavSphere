# SISTec GN NavSphere — Smart Campus Map, Hostel & Dijkstra Navigation Portal

A full-stack campus navigation, directory, hostel management, and shortest-path web application built for **Sagar Institute of Science & Technology (SISTec GN), Gandhi Nagar, Bhopal**.

## Features Implemented

1. **Login & Registration Portal (Full SQLite Persistence)**
   - **Self-Registration & Add New Member**: Register yourself on the public Registration Panel or register additional members inside the app via `+ Register New Member`.
   - **No Empty Registration Possible**: Strict frontend + backend validation blocks blank/whitespace-only values, invalid emails, invalid mobile numbers, short passwords, mismatched confirmations, and duplicate Email / Enrollment IDs (`HTTP 400` / `409`).
   - **Password Show / Hide Buttons**: Accessible eye-toggle buttons on Login, Registration, Confirm Password, and Add Member password fields, plus live password strength feedback.
   - **Database-Backed Sessions**: Passwords hashed with `PBKDF2-HMAC-SHA256` and per-user random salt; sessions persisted in SQLite (`sessions` table) via `HttpOnly` cookie and Bearer token.

2. **Interactive SISTec GN Campus Map & Multi-Floor Blueprints**
   - Modeled directly on the SISTec GN campus layout:
     - **Aerial Campus Map**: `Main Entrance (Gate)`, `Parking Area`, `Central Ground`, `Sports Area`, `Canteen`, `Central Library`, `Hostel Block A (Boys)`, `Hostel Block B (Girls)`, `Central Student Mess`, `Academic Block - A`, `Academic Block - B`, `Computer Labs Block`, `Administrative Block`, `To Airport` & `To Bhopal` roads, North Compass, and Legend.
     - **Academic Block A Floors**:
       - **Ground Floor**: `G-101`, `G-102`, `Computer Lab-1`, `Computer Lab-2`, `Reception & Enquiry`, `Admin Office`, `Lobby`, `Principal Office`, `Washrooms`, Stairs & Lift.
       - **First Floor & Faculty Cabins**: `F-201`, `F-202`, `Seminar Hall`, `Faculty Room` + individual cabins `FC-101` to `FC-106`, `HOD Office (CSE)`, `Staff Room`, `Dept. Library`, `Washrooms`.
       - **Second Floor**: `Project Lab`, `S-301`, `S-302`, `Research Lab`, `Conference Room`, `Computer Lab-3`, `Department Office`, `Washrooms`.
     - **Academic Block B, Computer Labs & Library, Admin & Sports, Hostels & Mess** dedicated blueprint tabs.
   - Interactive **Zoom / Pan**, **"You Are Here"** marker selector, Room/Cabin **Inspector Drawer**, and **Bookmarks** persisted in SQLite.

3. **Shortest Distance Finder (Dijkstra's Algorithm)**
   - Implemented in `dijkstra.py` using a `heapq` min-priority queue over the weighted campus graph stored in SQLite (`graph_nodes` & `graph_edges`).
   - Routes between any two locations, classrooms, faculty cabins, mess wings, or any of the **110 hostel rooms** (`BH-101..318` / `GH-101..318`).
   - Optional **Accessible Route (Prefer Lift / Avoid Stairs)** mode.
   - Displays total meters, walking time, turn-by-turn floor/corridor/outdoor instructions, live animated SVG route overlay, **Dijkstra Priority Queue Execution Trace**, and **Save Route to Database**.

4. **Hostel Rooms Directory (Boys & Girls Separate — 55 Rooms Each = 110 Total)**
   - **Boys Hostel (Block A)**: 55 rooms (`BH-101` to `BH-118`, `BH-201` to `BH-219`, `BH-301` to `BH-318`).
   - **Girls Hostel (Block B)**: 55 rooms (`GH-101` to `GH-118`, `GH-201` to `GH-219`, `GH-301` to `GH-318`).
   - Filter by Floor, Status (`Available`, `Partially Occupied`, `Occupied`, `Maintenance`), Room Type (`Single AC`, `Double Sharing`, `Triple Sharing`), or search by room number/student name.
   - **Live Bed Allotment / Vacate / Maintenance Updates** saved directly to SQLite.

5. **Search Page, Faculty Cabins Directory, Mess & Facilities, Members Panel**
   - Unified SQLite search across all campus rooms, faculty cabins, labs, offices, and all 110 hostel rooms.
   - Dedicated Faculty Cabins directory (`FC-101..106`, `B-FC-01..06`, Principal, Director, HODs, Librarians, Wardens, Mess Supervisor).
   - Mess & Facilities panel with Boys/Girls Dining Wings and 7-day weekly meal timetable.

## How to Run Locally

No external `pip` packages are needed — runs on **Python 3.8+** standard library (`http.server` + `sqlite3`).

### Windows
Double-click **`start.bat`**, or open PowerShell / Command Prompt in this folder and run:
```bat
python app.py
```
Then open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in your browser.

### macOS / Linux
```sh
chmod +x start.sh
./start.sh
```

> **Note:** SQLite database file is created and auto-seeded automatically at `data/navsphere.db` on first run.

## Pre-Seeded Demo Accounts
| Role | Email | College ID | Password |
| :--- | :--- | :--- | :--- |
| Student | `student@sistecgn.ac.in` | `0187CS231045` | `Sistec@123` |
| Faculty | `faculty@sistecgn.ac.in` | `FAC-CSE-101` | `Faculty@123` |
| Admin | `admin@sistecgn.ac.in` | `ADMIN-GN-01` | `Admin@123` |

## Project Structure
- `app.py` — HTTP server, REST API endpoints, session auth & validation
- `db.py` — SQLite schema initialization & SISTec GN campus seed data
- `dijkstra.py` — Weighted shortest-path algorithm (`heapq` priority queue) & trace generator
- `static/index.html` — Single-page application markup
- `static/css/styles.css` — Responsive styling & animated route overlay styles
- `static/js/campus-map.js` — Interactive SVG campus & multi-floor blueprint engine
- `static/js/dijkstra-ui.js` — Shortest path calculator UI & trace viewer
- `static/js/app.js` — Auth, search, hostels, faculty, mess, bookmarks & members controller
- `start.bat` / `start.sh` — Quick launchers
