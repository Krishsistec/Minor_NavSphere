"""
Database layer for SISTec GN NavSphere.
Uses Python's built-in sqlite3 module with zero external dependencies.
Initializes normalized tables and seeds the full SISTec GN campus map,
rooms, faculty cabins, mess schedule, 110 hostel rooms (55 Boys + 55 Girls),
navigation graph nodes/edges, and demo user accounts.
"""

import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from typing import Optional, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "navsphere.db")


def get_connection():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def hash_password(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000
    ).hex()
    return digest, salt


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, stored_hash)


def init_db():
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                college_id TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                role TEXT NOT NULL CHECK(role IN ('Student', 'Faculty', 'Staff', 'Admin', 'Visitor')),
                department TEXT NOT NULL,
                phone TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS graph_nodes (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                zone TEXT NOT NULL,
                floor TEXT NOT NULL,
                x REAL NOT NULL,
                y REAL NOT NULL,
                node_type TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS graph_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_node TEXT NOT NULL,
                to_node TEXT NOT NULL,
                distance_m REAL NOT NULL,
                instruction_forward TEXT NOT NULL,
                instruction_backward TEXT NOT NULL,
                is_stairs INTEGER NOT NULL DEFAULT 0,
                is_elevator INTEGER NOT NULL DEFAULT 0,
                is_indoor INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (from_node) REFERENCES graph_nodes(id) ON DELETE CASCADE,
                FOREIGN KEY (to_node) REFERENCES graph_nodes(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS locations (
                id TEXT PRIMARY KEY,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                building TEXT NOT NULL,
                floor TEXT NOT NULL,
                room_type TEXT NOT NULL,
                capacity INTEGER DEFAULT 0,
                timings TEXT NOT NULL,
                description TEXT NOT NULL,
                amenities TEXT NOT NULL,
                graph_node_id TEXT NOT NULL,
                door_offset_m REAL NOT NULL DEFAULT 3.0,
                map_x REAL NOT NULL,
                map_y REAL NOT NULL,
                FOREIGN KEY (graph_node_id) REFERENCES graph_nodes(id)
            );

            CREATE TABLE IF NOT EXISTS faculty (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                designation TEXT NOT NULL,
                department TEXT NOT NULL,
                cabin_id TEXT NOT NULL UNIQUE,
                location_id TEXT NOT NULL,
                email TEXT NOT NULL,
                extension TEXT NOT NULL,
                visiting_hours TEXT NOT NULL,
                specialization TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Available',
                FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS hostel_rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_number TEXT NOT NULL UNIQUE,
                hostel_type TEXT NOT NULL CHECK(hostel_type IN ('Boys', 'Girls')),
                block_name TEXT NOT NULL,
                floor TEXT NOT NULL,
                room_category TEXT NOT NULL,
                capacity INTEGER NOT NULL,
                occupied_beds INTEGER NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Available', 'Partially Occupied', 'Occupied', 'Maintenance')),
                occupants TEXT NOT NULL,
                amenities TEXT NOT NULL,
                monthly_fee INTEGER NOT NULL,
                graph_node_id TEXT NOT NULL,
                door_offset_m REAL NOT NULL DEFAULT 8.0,
                FOREIGN KEY (graph_node_id) REFERENCES graph_nodes(id)
            );

            CREATE TABLE IF NOT EXISTS mess_schedule (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meal_type TEXT NOT NULL,
                timings TEXT NOT NULL,
                monday_menu TEXT NOT NULL,
                tuesday_menu TEXT NOT NULL,
                wednesday_menu TEXT NOT NULL,
                thursday_menu TEXT NOT NULL,
                friday_menu TEXT NOT NULL,
                saturday_menu TEXT NOT NULL,
                sunday_menu TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS bookmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                location_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(user_id, location_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS saved_routes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                from_id TEXT NOT NULL,
                from_label TEXT NOT NULL,
                to_id TEXT NOT NULL,
                to_label TEXT NOT NULL,
                distance_m REAL NOT NULL,
                walk_minutes REAL NOT NULL,
                avoid_stairs INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )

        _seed_graph(conn)
        _seed_locations(conn)
        _seed_faculty(conn)
        _seed_hostel_rooms(conn)
        _seed_mess_schedule(conn)
        _seed_demo_users(conn)

        conn.commit()
    finally:
        conn.close()


def _seed_graph(conn: sqlite3.Connection):
    count = conn.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()[0]
    if count > 0:
        return

    nodes = [
        # Outdoor Road, Entrance & Ground Junctions
        ("NODE_GATE", "Main Entrance (Gate)", "Campus Outdoor", "Ground", 482, 650, "gate"),
        ("NODE_PLAZA", "Entry Roundabout Plaza", "Campus Outdoor", "Ground", 482, 525, "junction"),
        ("NODE_PARKING", "Parking Area", "Campus Outdoor", "Ground", 215, 598, "parking"),
        ("NODE_SPORTS", "Sports Area (Basketball & Ground)", "Campus Outdoor", "Ground", 785, 590, "sports"),
        ("NODE_SW_CORNER", "South-West Campus Walkway", "Campus Outdoor", "Ground", 295, 525, "junction"),
        ("NODE_SE_CORNER", "South-East Campus Walkway", "Campus Outdoor", "Ground", 655, 525, "junction"),
        # West Campus Walkway & Buildings
        ("NODE_CANTEEN", "Campus Canteen", "Canteen", "Ground", 180, 498, "building"),
        ("NODE_W_CANTEEN", "West Walkway @ Canteen", "Campus Outdoor", "Ground", 295, 498, "junction"),
        ("NODE_LIBRARY", "Central Library Entrance", "Library Block", "Ground", 180, 408, "building"),
        ("NODE_W_LIB", "West Walkway @ Library", "Campus Outdoor", "Ground", 295, 408, "junction"),
        ("NODE_MESS", "Central Student Mess & Dining", "Mess Complex", "Ground", 180, 308, "building"),
        ("NODE_W_MESS", "West Walkway @ Mess", "Campus Outdoor", "Ground", 295, 308, "junction"),
        ("NODE_MESS_BOYS", "Boys Mess Dining Wing", "Mess Complex", "Ground", 145, 308, "indoor"),
        ("NODE_MESS_GIRLS", "Girls Mess Dining Wing", "Mess Complex", "Ground", 215, 308, "indoor"),
        ("NODE_HOSTEL_G", "Hostel Block B (Girls) Gate", "Girls Hostel", "Ground", 180, 208, "building"),
        ("NODE_W_HOSTEL_G", "West Walkway @ Girls Hostel", "Campus Outdoor", "Ground", 295, 208, "junction"),
        ("NODE_HOSTEL_B", "Hostel Block A (Boys) Gate", "Boys Hostel", "Ground", 180, 108, "building"),
        ("NODE_NW_CORNER", "North-West Campus Junction", "Campus Outdoor", "Ground", 295, 185, "junction"),
        # Central Ground
        ("NODE_GROUND_S", "Central Ground South Gate", "Central Ground", "Ground", 482, 435, "junction"),
        ("NODE_GROUND_C", "Central Ground Fountain", "Central Ground", "Ground", 482, 322, "landmark"),
        ("NODE_GROUND_N", "Central Ground North Promenade", "Central Ground", "Ground", 482, 185, "junction"),
        # East Campus Walkway & Buildings
        ("NODE_ADMIN", "Administrative Block Entrance", "Administrative Block", "Ground", 785, 448, "building"),
        ("NODE_E_ADMIN", "East Walkway @ Admin Block", "Campus Outdoor", "Ground", 665, 448, "junction"),
        ("NODE_LABS_BLK", "Computer Labs Block Entrance", "Computer Labs Block", "Ground", 795, 282, "building"),
        ("NODE_E_LABS", "East Walkway @ Computer Labs", "Campus Outdoor", "Ground", 665, 282, "junction"),
        ("NODE_ACAD_B", "Academic Block - B Entrance", "Academic Block B", "Ground", 795, 120, "building"),
        ("NODE_E_ACAD_B", "East Walkway @ Academic Block B", "Campus Outdoor", "Ground", 665, 120, "junction"),
        ("NODE_NE_CORNER", "North-East Campus Junction", "Campus Outdoor", "Ground", 665, 185, "junction"),
        # Academic Block A - Ground, First, Second Floors
        ("NODE_ACAD_A_LOBBY", "Academic Block A — Main Lobby", "Academic Block A", "Ground", 482, 152, "indoor"),
        ("NODE_ACAD_A_GF_W", "Academic Block A — GF West Wing", "Academic Block A", "Ground", 385, 132, "indoor"),
        ("NODE_ACAD_A_GF_E", "Academic Block A — GF East Wing", "Academic Block A", "Ground", 578, 132, "indoor"),
        ("NODE_ACAD_A_FF_W", "Academic Block A — 1st Floor West Wing", "Academic Block A", "First", 385, 114, "indoor"),
        ("NODE_ACAD_A_FF_C", "Academic Block A — 1st Floor Corridor", "Academic Block A", "First", 482, 114, "indoor"),
        ("NODE_ACAD_A_FF_E", "Academic Block A — 1st Floor East Wing", "Academic Block A", "First", 578, 114, "indoor"),
        ("NODE_ACAD_A_SF_W", "Academic Block A — 2nd Floor West Wing", "Academic Block A", "Second", 385, 96, "indoor"),
        ("NODE_ACAD_A_SF_C", "Academic Block A — 2nd Floor Corridor", "Academic Block A", "Second", 482, 96, "indoor"),
        ("NODE_ACAD_A_SF_E", "Academic Block A — 2nd Floor East Wing", "Academic Block A", "Second", 578, 96, "indoor"),
        # Academic Block B & Computer Labs Indoor
        ("NODE_ACAD_B_GF", "Academic Block B — Ground Floor", "Academic Block B", "Ground", 795, 108, "indoor"),
        ("NODE_ACAD_B_FF", "Academic Block B — First Floor Cabins", "Academic Block B", "First", 795, 94, "indoor"),
        ("NODE_LABS_GF", "Computer Labs Block — Ground Floor", "Computer Labs Block", "Ground", 795, 268, "indoor"),
        ("NODE_LABS_FF", "Computer Labs Block — First Floor", "Computer Labs Block", "First", 795, 252, "indoor"),
        # Hostel Interior Floor Hubs
        ("NODE_HB_GF", "Boys Hostel — Ground Floor (BH-101..118)", "Boys Hostel", "Ground", 155, 96, "indoor"),
        ("NODE_HB_FF", "Boys Hostel — First Floor (BH-201..219)", "Boys Hostel", "First", 155, 84, "indoor"),
        ("NODE_HB_SF", "Boys Hostel — Second Floor (BH-301..318)", "Boys Hostel", "Second", 155, 72, "indoor"),
        ("NODE_HG_GF", "Girls Hostel — Ground Floor (GH-101..118)", "Girls Hostel", "Ground", 155, 196, "indoor"),
        ("NODE_HG_FF", "Girls Hostel — First Floor (GH-201..219)", "Girls Hostel", "First", 155, 184, "indoor"),
        ("NODE_HG_SF", "Girls Hostel — Second Floor (GH-301..318)", "Girls Hostel", "Second", 155, 172, "indoor"),
    ]

    conn.executemany(
        "INSERT INTO graph_nodes (id, name, zone, floor, x, y, node_type) VALUES (?, ?, ?, ?, ?, ?, ?)",
        nodes,
    )

    # Undirected logical campus edges (stored once; dijkstra builds symmetric adjacency)
    edges = [
        # (from, to, dist_m, fwd, bwd, is_stairs, is_elevator, is_indoor)
        ("NODE_GATE", "NODE_PLAZA", 38, "Walk north from Main Entrance Gate to Entry Roundabout Plaza", "Walk south from Entry Roundabout Plaza to Main Entrance Gate", 0, 0, 0),
        ("NODE_PLAZA", "NODE_SW_CORNER", 45, "Head west along south drive toward Parking & West Wing", "Head east toward Entry Roundabout Plaza", 0, 0, 0),
        ("NODE_PLAZA", "NODE_SE_CORNER", 42, "Head east along south drive toward Admin Block & Sports Area", "Head west toward Entry Roundabout Plaza", 0, 0, 0),
        ("NODE_PLAZA", "NODE_GROUND_S", 26, "Walk north directly to Central Ground South Gate", "Walk south to Entry Roundabout Plaza", 0, 0, 0),
        ("NODE_SW_CORNER", "NODE_PARKING", 24, "Turn south-west into the Campus Parking Area", "Exit Parking Area to South-West Campus Walkway", 0, 0, 0),
        ("NODE_SW_CORNER", "NODE_W_CANTEEN", 14, "Walk north onto the West Campus Promenade near Canteen", "Walk south to South-West Campus Walkway", 0, 0, 0),
        ("NODE_SE_CORNER", "NODE_SPORTS", 32, "Head south-east into the Sports Area", "Exit Sports Area to South-East Campus Walkway", 0, 0, 0),
        ("NODE_SE_CORNER", "NODE_E_ADMIN", 22, "Walk north onto the East Campus Promenade near Admin Block", "Walk south to South-East Campus Walkway", 0, 0, 0),
        # West Promenade
        ("NODE_W_CANTEEN", "NODE_CANTEEN", 18, "Turn west into the Campus Canteen", "Exit Campus Canteen onto West Walkway", 0, 0, 0),
        ("NODE_W_CANTEEN", "NODE_W_LIB", 26, "Continue north along West Promenade toward Central Library", "Walk south along West Promenade toward Canteen", 0, 0, 0),
        ("NODE_W_LIB", "NODE_LIBRARY", 18, "Enter Central Library Building on the west", "Exit Central Library onto West Walkway", 0, 0, 0),
        ("NODE_W_LIB", "NODE_W_MESS", 28, "Walk north along West Promenade toward Central Mess", "Walk south along West Promenade toward Library", 0, 0, 0),
        ("NODE_W_MESS", "NODE_MESS", 18, "Enter Central Student Mess & Dining Hall", "Exit Central Mess onto West Walkway", 0, 0, 0),
        ("NODE_MESS", "NODE_MESS_BOYS", 10, "Walk to Boys Mess Dining Wing (left side)", "Return to Central Mess Hallway", 0, 0, 1),
        ("NODE_MESS", "NODE_MESS_GIRLS", 10, "Walk to Girls Mess Dining Wing (right side)", "Return to Central Mess Hallway", 0, 0, 1),
        ("NODE_W_MESS", "NODE_W_HOSTEL_G", 28, "Walk north along West Promenade to Girls Hostel Block B", "Walk south along West Promenade to Central Mess", 0, 0, 0),
        ("NODE_W_HOSTEL_G", "NODE_HOSTEL_G", 20, "Enter Hostel Block B (Girls) Security Gate", "Exit Hostel Block B (Girls) onto West Walkway", 0, 0, 0),
        ("NODE_W_HOSTEL_G", "NODE_NW_CORNER", 14, "Continue north to North-West Campus Junction", "Walk south toward Girls Hostel entrance", 0, 0, 0),
        ("NODE_NW_CORNER", "NODE_HOSTEL_B", 30, "Walk north-west into Hostel Block A (Boys) Gate", "Exit Hostel Block A (Boys) to North-West Junction", 0, 0, 0),
        ("NODE_NW_CORNER", "NODE_GROUND_N", 46, "Walk east along North Academic Avenue toward Academic Block A", "Walk west along North Academic Avenue toward Hostels", 0, 0, 0),
        # Central Ground Paths
        ("NODE_GROUND_S", "NODE_W_CANTEEN", 44, "Take the south lawn path west toward Canteen & Library", "Walk east along south lawn path to Central Ground South Gate", 0, 0, 0),
        ("NODE_GROUND_S", "NODE_E_ADMIN", 42, "Take the south lawn path east toward Admin Block", "Walk west along south lawn path to Central Ground South Gate", 0, 0, 0),
        ("NODE_GROUND_S", "NODE_GROUND_C", 32, "Walk north across Central Ground to the Fountain Plaza", "Walk south across Central Ground to South Gate", 0, 0, 0),
        ("NODE_GROUND_C", "NODE_GROUND_N", 38, "Continue north across Central Ground to North Promenade", "Walk south across Central Ground to the Fountain Plaza", 0, 0, 0),
        ("NODE_GROUND_C", "NODE_W_MESS", 46, "Take central cross-walk west to Central Mess & Hostels", "Walk east across Central Ground toward Fountain", 0, 0, 0),
        ("NODE_GROUND_C", "NODE_E_LABS", 46, "Take central cross-walk east to Computer Labs Block", "Walk west across Central Ground toward Fountain", 0, 0, 0),
        # East Promenade
        ("NODE_E_ADMIN", "NODE_ADMIN", 22, "Turn east into Administrative Block", "Exit Administrative Block onto East Promenade", 0, 0, 0),
        ("NODE_E_ADMIN", "NODE_E_LABS", 46, "Walk north along East Promenade toward Computer Labs Block", "Walk south along East Promenade toward Admin Block", 0, 0, 0),
        ("NODE_E_LABS", "NODE_LABS_BLK", 22, "Enter Computer Labs Block on the east", "Exit Computer Labs Block onto East Promenade", 0, 0, 0),
        ("NODE_E_LABS", "NODE_NE_CORNER", 28, "Continue north along East Promenade to North-East Junction", "Walk south along East Promenade to Computer Labs Block", 0, 0, 0),
        ("NODE_NE_CORNER", "NODE_GROUND_N", 46, "Walk west along North Academic Avenue toward Academic Block A", "Walk east along North Academic Avenue toward Academic Block B", 0, 0, 0),
        ("NODE_NE_CORNER", "NODE_E_ACAD_B", 20, "Continue north to Academic Block B walkway", "Walk south to North-East Junction", 0, 0, 0),
        ("NODE_E_ACAD_B", "NODE_ACAD_B", 24, "Enter Academic Block B Main Entrance", "Exit Academic Block B onto East Promenade", 0, 0, 0),
        # Academic Block A Multi-Floor Graph
        ("NODE_GROUND_N", "NODE_ACAD_A_LOBBY", 14, "Enter Academic Block A through the Main Lobby doors", "Exit Academic Block A Lobby onto North Promenade", 0, 0, 0),
        ("NODE_ACAD_A_LOBBY", "NODE_ACAD_A_GF_W", 18, "Walk west inside Ground Floor Lobby past Admin Office & Reception", "Walk east inside Ground Floor toward Main Lobby", 0, 0, 1),
        ("NODE_ACAD_A_LOBBY", "NODE_ACAD_A_GF_E", 18, "Walk east inside Ground Floor Lobby past Principal Office & Labs", "Walk west inside Ground Floor toward Main Lobby", 0, 0, 1),
        # Stairs & Accessible Lift in Academic Block A
        ("NODE_ACAD_A_GF_W", "NODE_ACAD_A_FF_W", 11, "Climb West Stairs in Academic Block A to First Floor", "Descend West Stairs in Academic Block A to Ground Floor", 1, 0, 1),
        ("NODE_ACAD_A_GF_E", "NODE_ACAD_A_FF_E", 11, "Climb East Stairs in Academic Block A to First Floor", "Descend East Stairs in Academic Block A to Ground Floor", 1, 0, 1),
        ("NODE_ACAD_A_LOBBY", "NODE_ACAD_A_FF_C", 14, "Take Academic Block A Central Elevator/Ramp Lift to First Floor", "Take Academic Block A Central Elevator/Ramp Lift to Ground Floor", 0, 1, 1),
        ("NODE_ACAD_A_FF_W", "NODE_ACAD_A_FF_C", 16, "Walk east along First Floor Corridor toward F-202 & Seminar Hall", "Walk west along First Floor Corridor toward HOD Office & F-201", 0, 0, 1),
        ("NODE_ACAD_A_FF_C", "NODE_ACAD_A_FF_E", 16, "Walk east along First Floor Corridor toward Faculty Room & Cabins", "Walk west along First Floor Corridor toward Central Corridor", 0, 0, 1),
        ("NODE_ACAD_A_FF_W", "NODE_ACAD_A_SF_W", 11, "Climb West Stairs to Academic Block A Second Floor", "Descend West Stairs to Academic Block A First Floor", 1, 0, 1),
        ("NODE_ACAD_A_FF_E", "NODE_ACAD_A_SF_E", 11, "Climb East Stairs to Academic Block A Second Floor", "Descend East Stairs to Academic Block A First Floor", 1, 0, 1),
        ("NODE_ACAD_A_FF_C", "NODE_ACAD_A_SF_C", 14, "Take Central Elevator/Lift from First Floor to Second Floor", "Take Central Elevator/Lift from Second Floor to First Floor", 0, 1, 1),
        ("NODE_ACAD_A_SF_W", "NODE_ACAD_A_SF_C", 16, "Walk east along Second Floor Corridor toward S-301 & S-302", "Walk west along Second Floor Corridor toward Project Lab & Lab-3", 0, 0, 1),
        ("NODE_ACAD_A_SF_C", "NODE_ACAD_A_SF_E", 16, "Walk east along Second Floor Corridor toward Research Lab & Dept Office", "Walk west along Second Floor Corridor toward S-302", 0, 0, 1),
        # Academic Block B & Computer Labs Floors
        ("NODE_ACAD_B", "NODE_ACAD_B_GF", 8, "Enter Academic Block B Ground Floor Corridor", "Exit to Academic Block B Main Door", 0, 0, 1),
        ("NODE_ACAD_B_GF", "NODE_ACAD_B_FF", 10, "Take Academic Block B Stairs to First Floor Cabins & T&P Cell", "Descend Academic Block B Stairs to Ground Floor", 1, 0, 1),
        ("NODE_LABS_BLK", "NODE_LABS_GF", 8, "Enter Computer Labs Block Ground Floor", "Exit to Computer Labs Block Main Door", 0, 0, 1),
        ("NODE_LABS_GF", "NODE_LABS_FF", 10, "Take Computer Labs Stairs to First Floor Labs", "Descend Computer Labs Stairs to Ground Floor", 1, 0, 1),
        # Boys Hostel Floors
        ("NODE_HOSTEL_B", "NODE_HB_GF", 8, "Enter Boys Hostel Block A Ground Floor Corridor (BH-101..118)", "Walk out to Boys Hostel Block A Gate", 0, 0, 1),
        ("NODE_HB_GF", "NODE_HB_FF", 10, "Climb Boys Hostel Stairs to First Floor (BH-201..219)", "Descend Boys Hostel Stairs to Ground Floor", 1, 0, 1),
        ("NODE_HB_FF", "NODE_HB_SF", 10, "Climb Boys Hostel Stairs to Second Floor (BH-301..318)", "Descend Boys Hostel Stairs to First Floor", 1, 0, 1),
        # Girls Hostel Floors
        ("NODE_HOSTEL_G", "NODE_HG_GF", 8, "Enter Girls Hostel Block B Ground Floor Corridor (GH-101..118)", "Walk out to Girls Hostel Block B Gate", 0, 0, 1),
        ("NODE_HG_GF", "NODE_HG_FF", 10, "Climb Girls Hostel Stairs to First Floor (GH-201..219)", "Descend Girls Hostel Stairs to Ground Floor", 1, 0, 1),
        ("NODE_HG_FF", "NODE_HG_SF", 10, "Climb Girls Hostel Stairs to Second Floor (GH-301..318)", "Descend Girls Hostel Stairs to First Floor", 1, 0, 1),
    ]

    conn.executemany(
        """
        INSERT INTO graph_edges (
            from_node, to_node, distance_m, instruction_forward, instruction_backward,
            is_stairs, is_elevator, is_indoor
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        edges,
    )


def _seed_locations(conn: sqlite3.Connection):
    count = conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
    if count > 0:
        return

    # (id, code, name, category, building, floor, room_type, capacity, timings, description, amenities, graph_node_id, door_offset_m, map_x, map_y)
    locs = [
        # Campus Outdoor & Main Landmarks
        ("LOC_GATE", "GATE-01", "Main Entrance (Gate)", "Amenities", "Campus Gate", "Ground", "Entry Gate", 0, "24x7 Security", "Primary entry/exit gate of SISTec GN facing Gandhi Nagar Airport Road with security cabin & visitor verification.", "24x7 Guard, CCTV, Boom Barrier", "NODE_GATE", 0, 482, 650),
        ("LOC_PARKING", "PARK-01", "Campus Parking Area", "Amenities", "Outdoor Zone", "Ground", "Parking", 350, "07:00 AM - 08:30 PM", "Dedicated student, faculty & visitor two-wheeler and four-wheeler parking near the main entrance.", "EV Charging, Covered Faculty Bay, Security", "NODE_PARKING", 0, 215, 598),
        ("LOC_GROUND", "GRND-01", "Central Ground & Fountain", "Amenities", "Outdoor Zone", "Ground", "Lawn & Plaza", 1500, "06:00 AM - 09:00 PM", "Lush central green ground at the heart of SISTec GN used for college fests, assemblies & evening recreation.", "Fountain Plaza, Seating Benches, Floodlights", "NODE_GROUND_C", 0, 482, 322),
        ("LOC_SPORTS", "SPRT-01", "Sports Area & Basketball Court", "Amenities", "Sports Zone", "Ground", "Sports Complex", 400, "06:00 AM - 08:00 PM", "Multi-sport complex with Basketball court, Volleyball court, Badminton & outdoor sports gear desk.", "Floodlit Court, Drinking Water, Changing Room", "NODE_SPORTS", 0, 785, 590),
        ("LOC_CANTEEN", "CANT-01", "Campus Canteen", "Mess & Canteen", "Canteen", "Ground", "Cafeteria", 120, "08:00 AM - 08:00 PM", "Student cafeteria serving snacks, South Indian, Maggi, beverages & quick lunch boxes.", "Indoor & Patio Seating, UPI Counter, Purified Water", "NODE_CANTEEN", 0, 180, 498),
        ("LOC_MED_ROOM", "MED-01", "First-Aid & Medical Room", "Amenities", "Administrative Block", "Ground", "Medical Aid", 6, "08:30 AM - 06:00 PM (On-call 24x7)", "Campus infirmary with trained nurse, first-aid supplies, rest beds & emergency ambulance linkage.", "First Aid, Blood Pressure Monitor, Rest Beds", "NODE_ADMIN", 5, 750, 465),

        # Academic Block A - Ground Floor (exact match to sample map!)
        ("LOC_G101", "G-101", "Classroom G-101", "Classrooms", "Academic Block A", "Ground Floor", "Lecture Hall", 70, "09:00 AM - 05:00 PM", "Ground floor smart classroom in Academic Block A west wing equipped with projector & acoustic panels.", "Smart Board, Projector, 70 Desks, Wi-Fi", "NODE_ACAD_A_GF_W", 3, 385, 110),
        ("LOC_G102", "G-102", "Classroom G-102", "Classrooms", "Academic Block A", "Ground Floor", "Lecture Hall", 70, "09:00 AM - 05:00 PM", "Ground floor classroom adjacent to Lobby & Computer Lab-1.", "Projector, Whiteboard, 70 Desks, Wi-Fi", "NODE_ACAD_A_GF_E", 3, 452, 110),
        ("LOC_LAB1", "LAB-1", "Computer Lab-1", "Labs", "Academic Block A", "Ground Floor", "Computing Lab", 60, "09:00 AM - 05:30 PM", "Primary programming & C/C++/Python laboratory with 60 high-speed Linux/Windows workstations.", "60 Workstations, Dual OS, LAN, AC", "NODE_ACAD_A_GF_E", 4, 520, 110),
        ("LOC_LAB2", "LAB-2", "Computer Lab-2", "Labs", "Academic Block A", "Ground Floor", "Computing Lab", 60, "09:00 AM - 05:30 PM", "Web development, DBMS & Java practice lab on the ground floor east wing.", "60 Workstations, Projector, UPS Backup, AC", "NODE_ACAD_A_GF_E", 6, 588, 110),
        ("LOC_RECEPTION", "REC-01", "Reception & Enquiry", "Offices & Admin", "Academic Block A", "Ground Floor", "Helpdesk", 15, "08:30 AM - 05:30 PM", "Campus front desk for admissions, parent enquiries, visitor passes & directional guidance.", "Visitor Desk, Prospectus Counter, Seating", "NODE_ACAD_A_GF_W", 4, 365, 152),
        ("LOC_ADMIN_A", "ADM-A1", "Admin Office (Block A)", "Offices & Admin", "Academic Block A", "Ground Floor", "Office", 12, "09:00 AM - 05:00 PM", "Academic Block A administrative desk handling student ID cards, attendance & circulars.", "Printer, Document Counter, Staff Desks", "NODE_ACAD_A_GF_W", 3, 418, 152),
        ("LOC_LOBBY", "LOB-01", "Academic Block A Lobby", "Amenities", "Academic Block A", "Ground Floor", "Main Lobby", 80, "08:00 AM - 07:00 PM", "Grand entrance lobby connecting North Promenade to Ground Floor classrooms, offices & lift.", "Notice Boards, Reception Access, Lift", "NODE_ACAD_A_LOBBY", 0, 482, 152),
        ("LOC_PRINCIPAL", "CAB-PRIN", "Principal Office", "Faculty Cabins", "Academic Block A", "Ground Floor", "Principal Cabin", 8, "09:30 AM - 05:00 PM", "Office of the Principal of SISTec GN on the ground floor east wing.", "Conference Table, PA Desk, AC", "NODE_ACAD_A_GF_E", 3, 548, 152),
        ("LOC_GF_WASH", "WC-GF", "Ground Floor Washrooms", "Amenities", "Academic Block A", "Ground Floor", "Restroom", 12, "24x7 Accessible", "Clean separate Men & Women washrooms on Ground Floor east end.", "Separate Wings, Drinking Water Point", "NODE_ACAD_A_GF_E", 5, 610, 152),

        # Academic Block A - First Floor (exact match to sample map + individual Faculty Cabins!)
        ("LOC_F201", "F-201", "Classroom F-201", "Classrooms", "Academic Block A", "First Floor", "Lecture Hall", 70, "09:00 AM - 05:00 PM", "First floor lecture hall for 2nd & 3rd year B.Tech core lectures.", "Smart Projector, Podium, Wi-Fi", "NODE_ACAD_A_FF_W", 3, 385, 108),
        ("LOC_F202", "F-202", "Classroom F-202", "Classrooms", "Academic Block A", "First Floor", "Lecture Hall", 70, "09:00 AM - 05:00 PM", "First floor classroom next to Seminar Hall.", "Projector, Whiteboard, Wi-Fi", "NODE_ACAD_A_FF_C", 3, 452, 108),
        ("LOC_SEMINAR", "SEM-01", "Seminar Hall", "Library & Halls", "Academic Block A", "First Floor", "Auditorium/Hall", 180, "09:00 AM - 06:00 PM", "Air-conditioned seminar hall for workshops, hackathons, guest lectures & viva presentations.", "180 Seats, Dual Projectors, PA System, AC", "NODE_ACAD_A_FF_C", 4, 520, 108),
        ("LOC_FACULTY_RM", "FAC-RM", "Faculty Room (Block A)", "Faculty Cabins", "Academic Block A", "First Floor", "Faculty Suite", 25, "09:00 AM - 05:00 PM", "Main CSE & Core Faculty suite housing cabins FC-101 through FC-106.", "6 Individual Cabins, Printer, Coffee Point", "NODE_ACAD_A_FF_E", 3, 588, 108),
        ("LOC_HOD_CSE", "HOD-CSE", "HOD Office (CSE)", "Faculty Cabins", "Academic Block A", "First Floor", "HOD Cabin", 6, "09:30 AM - 05:00 PM", "Cabin of the Head of Department (Computer Science & Engineering).", "Meeting Desk, Department Files, AC", "NODE_ACAD_A_FF_W", 3, 365, 134),
        ("LOC_STAFF_RM", "STF-01", "Staff Room", "Offices & Admin", "Academic Block A", "First Floor", "Staff Lounge", 20, "09:00 AM - 05:00 PM", "Teaching & technical staff preparation lounge on First Floor west wing.", "Lockers, Tea/Coffee, Notice Board", "NODE_ACAD_A_FF_W", 4, 418, 134),
        ("LOC_DEPT_LIB", "LIB-FF", "Departmental Library (1st Floor)", "Library & Halls", "Academic Block A", "First Floor", "Reading Library", 40, "09:00 AM - 05:00 PM", "First-floor departmental reference library housing university question banks & technical journals.", "Reference Books, Reading Tables, Wi-Fi", "NODE_ACAD_A_FF_E", 4, 548, 134),
        ("LOC_FF_WASH", "WC-FF", "First Floor Washrooms", "Amenities", "Academic Block A", "First Floor", "Restroom", 12, "08:00 AM - 08:00 PM", "Separate Men & Women washrooms on First Floor east end.", "RO Water Cooler Nearby", "NODE_ACAD_A_FF_E", 5, 610, 134),
        # Individual Cabins inside Faculty Room (Block A First Floor)
        ("LOC_FC101", "FC-101", "Cabin FC-101 (Dr. Ananya Verma)", "Faculty Cabins", "Academic Block A", "First Floor", "Faculty Cabin", 3, "10:00 AM - 04:30 PM", "Individual faculty cabin inside Faculty Room (1st Floor East).", "Workstation, Student Consultation Chairs", "NODE_ACAD_A_FF_E", 4, 575, 104),
        ("LOC_FC102", "FC-102", "Cabin FC-102 (Prof. Rohit Deshmukh)", "Faculty Cabins", "Academic Block A", "First Floor", "Faculty Cabin", 3, "10:00 AM - 04:30 PM", "Individual faculty cabin for Algorithms & Competitive Programming mentoring.", "Workstation, Whiteboard", "NODE_ACAD_A_FF_E", 4, 588, 104),
        ("LOC_FC103", "FC-103", "Cabin FC-103 (Prof. Neha Tiwari)", "Faculty Cabins", "Academic Block A", "First Floor", "Faculty Cabin", 3, "10:00 AM - 04:30 PM", "Individual faculty cabin for DBMS & Data Engineering guidance.", "Workstation, Student Seating", "NODE_ACAD_A_FF_E", 5, 601, 104),
        ("LOC_FC104", "FC-104", "Cabin FC-104 (Dr. Vikram Kulkarni)", "Faculty Cabins", "Academic Block A", "First Floor", "Faculty Cabin", 3, "10:30 AM - 04:30 PM", "Individual faculty cabin for Operating Systems & Systems Research.", "Workstation, Reference Rack", "NODE_ACAD_A_FF_E", 5, 575, 114),
        ("LOC_FC105", "FC-105", "Cabin FC-105 (Prof. Priya Nair)", "Faculty Cabins", "Academic Block A", "First Floor", "Faculty Cabin", 3, "10:00 AM - 04:30 PM", "Individual faculty cabin for Full-Stack Web & Minor Project mentoring.", "Workstation, Display Monitor", "NODE_ACAD_A_FF_E", 6, 588, 114),
        ("LOC_FC106", "FC-106", "Cabin FC-106 (Prof. Amitabh Joshi)", "Faculty Cabins", "Academic Block A", "First Floor", "Faculty Cabin", 3, "10:00 AM - 04:30 PM", "Individual faculty cabin for Computer Networks & Cloud Labs.", "Workstation, Network Kit", "NODE_ACAD_A_FF_E", 6, 601, 114),

        # Academic Block A - Second Floor (exact match to sample map!)
        ("LOC_PROJ_LAB", "LAB-PROJ", "Project Lab", "Labs", "Academic Block A", "Second Floor", "Project Studio", 50, "09:00 AM - 06:30 PM", "Dedicated Minor & Major Project laboratory for collaborative student builds and demos.", "Team Pods, High-Speed Wi-Fi, Soldering & Prototyping", "NODE_ACAD_A_SF_W", 3, 385, 88),
        ("LOC_S301", "S-301", "Classroom S-301", "Classrooms", "Academic Block A", "Second Floor", "Lecture Hall", 70, "09:00 AM - 05:00 PM", "Second floor smart classroom for final-year elective classes.", "Projector, Smart Screen, Wi-Fi", "NODE_ACAD_A_SF_C", 3, 452, 88),
        ("LOC_S302", "S-302", "Classroom S-302", "Classrooms", "Academic Block A", "Second Floor", "Lecture Hall", 70, "09:00 AM - 05:00 PM", "Second floor classroom near Research Lab.", "Projector, Acoustic Ceiling, Wi-Fi", "NODE_ACAD_A_SF_C", 4, 520, 88),
        ("LOC_RES_LAB", "LAB-RES", "Research Lab", "Labs", "Academic Block A", "Second Floor", "R&D Lab", 30, "09:00 AM - 06:30 PM", "Advanced Research & Innovation Lab supporting GPU compute and IEEE paper prototyping.", "GPU Nodes, IoT Kits, AC", "NODE_ACAD_A_SF_E", 3, 588, 88),
        ("LOC_CONF_RM", "CONF-01", "Conference Room", "Library & Halls", "Academic Block A", "Second Floor", "Boardroom", 30, "09:00 AM - 05:30 PM", "Executive conference room for faculty reviews, placement panels & academic council meetings.", "Video Conferencing, 30-Seat Table, AC", "NODE_ACAD_A_SF_W", 4, 365, 112),
        ("LOC_LAB3", "LAB-3", "Computer Lab-3", "Labs", "Academic Block A", "Second Floor", "Computing Lab", 60, "09:00 AM - 05:30 PM", "Software Engineering, Testing & Compiler Design Lab on Second Floor west wing.", "60 Systems, Projector, AC", "NODE_ACAD_A_SF_W", 4, 418, 112),
        ("LOC_DEPT_OFF", "DEPT-01", "Department Office", "Offices & Admin", "Academic Block A", "Second Floor", "Department Desk", 10, "09:00 AM - 05:00 PM", "Departmental administrative office for project synopsis, timetables & lab schedules.", "Notice Board, Student Helpdesk", "NODE_ACAD_A_SF_E", 4, 548, 112),
        ("LOC_SF_WASH", "WC-SF", "Second Floor Washrooms", "Amenities", "Academic Block A", "Second Floor", "Restroom", 12, "08:00 AM - 08:00 PM", "Separate Men & Women washrooms on Second Floor east end.", "RO Water Point", "NODE_ACAD_A_SF_E", 5, 610, 112),

        # Academic Block B (Classrooms, Science/IoT Labs & Faculty Cabins)
        ("LOC_B101", "B-101", "Lecture Hall B-101", "Classrooms", "Academic Block B", "Ground Floor", "Lecture Hall", 75, "09:00 AM - 05:00 PM", "First-year engineering & ECE lecture hall in Academic Block B.", "Projector, 75 Seats, Wi-Fi", "NODE_ACAD_B_GF", 3, 745, 100),
        ("LOC_B102", "B-102", "Lecture Hall B-102", "Classrooms", "Academic Block B", "Ground Floor", "Lecture Hall", 75, "09:00 AM - 05:00 PM", "Ground floor classroom for AI/ML and Mechanical sessions.", "Smart Display, Wi-Fi", "NODE_ACAD_B_GF", 4, 835, 100),
        ("LOC_B201", "B-201", "Lecture Hall B-201", "Classrooms", "Academic Block B", "First Floor", "Lecture Hall", 70, "09:00 AM - 05:00 PM", "First floor classroom in Academic Block B.", "Projector, Whiteboard", "NODE_ACAD_B_FF", 3, 745, 86),
        ("LOC_B_PHY", "LAB-PHY", "Engineering Physics Lab", "Labs", "Academic Block B", "Ground Floor", "Science Lab", 40, "09:00 AM - 05:00 PM", "Optics, laser & semiconductor physics laboratory.", "Optical Benches, Darkroom", "NODE_ACAD_B_GF", 5, 745, 126),
        ("LOC_B_CHEM", "LAB-CHM", "Engineering Chemistry Lab", "Labs", "Academic Block B", "Ground Floor", "Science Lab", 40, "09:00 AM - 05:00 PM", "Analytical chemistry & titration laboratory with fume hoods.", "Fume Hoods, Lab Benches", "NODE_ACAD_B_GF", 5, 835, 126),
        ("LOC_B_IOT", "LAB-IOT", "Robotics & IoT Lab", "Labs", "Academic Block B", "First Floor", "Hardware Lab", 45, "09:00 AM - 06:00 PM", "Embedded systems, Arduino, Raspberry Pi & Robotics hardware innovation lab.", "Oscilloscopes, 3D Printer, Soldering Stations", "NODE_ACAD_B_FF", 4, 835, 86),
        ("LOC_B_TP", "TP-CELL", "Training & Placement (T&P) Cell", "Offices & Admin", "Academic Block B", "First Floor", "Placement Office", 25, "09:00 AM - 05:30 PM", "Campus placement office with GD rooms, HR interview cabins & corporate hospitality desk.", "Interview Cabins, GD Room, AC", "NODE_ACAD_B_FF", 4, 795, 76),
        ("LOC_B_FC01", "B-FC-01", "Cabin B-FC-01 (Dr. Sandeep Mishra)", "Faculty Cabins", "Academic Block B", "First Floor", "HOD Cabin", 4, "09:30 AM - 05:00 PM", "HOD Cabin — Electronics & Communication Engineering.", "Workstation, Student Chairs, AC", "NODE_ACAD_B_FF", 5, 725, 112),
        ("LOC_B_FC02", "B-FC-02", "Cabin B-FC-02 (Prof. Kavita Saxena)", "Faculty Cabins", "Academic Block B", "First Floor", "HOD Cabin", 4, "09:30 AM - 05:00 PM", "HOD Cabin — Artificial Intelligence & Machine Learning.", "Workstation, Whiteboard, AC", "NODE_ACAD_B_FF", 5, 765, 112),
        ("LOC_B_FC03", "B-FC-03", "Cabin B-FC-03 (Prof. Manish Dubey)", "Faculty Cabins", "Academic Block B", "First Floor", "Faculty Cabin", 4, "09:30 AM - 05:30 PM", "Training & Placement Coordinator Cabin.", "Placement Records, Student Chairs", "NODE_ACAD_B_FF", 6, 805, 112),
        ("LOC_B_FC04", "B-FC-04", "Cabin B-FC-04 (Dr. Ritu Chouhan)", "Faculty Cabins", "Academic Block B", "Ground Floor", "Faculty Cabin", 3, "09:30 AM - 05:00 PM", "Applied Sciences & Mathematics Lead Cabin.", "Desk, Book Shelf", "NODE_ACAD_B_GF", 4, 845, 112),
        ("LOC_B_FC05", "B-FC-05", "Cabin B-FC-05 (Prof. Harshvardhan Patel)", "Faculty Cabins", "Academic Block B", "First Floor", "Faculty Cabin", 3, "10:00 AM - 04:30 PM", "Mechanical Engineering Faculty Cabin.", "CAD Workstation, Models", "NODE_ACAD_B_FF", 6, 745, 140),
        ("LOC_B_FC06", "B-FC-06", "Cabin B-FC-06 (Prof. Shreya Agrawal)", "Faculty Cabins", "Academic Block B", "First Floor", "Faculty Cabin", 3, "10:00 AM - 04:30 PM", "Civil Engineering Faculty Cabin.", "Survey Charts, Workstation", "NODE_ACAD_B_FF", 6, 845, 140),

        # Computer Labs Block
        ("LOC_CL_AI", "CL-AI", "AI & Machine Learning Lab", "Labs", "Computer Labs Block", "Ground Floor", "Computing Lab", 64, "09:00 AM - 06:00 PM", "High-compute AI & Deep Learning laboratory inside Computer Labs Block.", "64 GPU-Ready PCs, Dual Monitors, AC", "NODE_LABS_GF", 3, 745, 252),
        ("LOC_CL_DS", "CL-DS", "Data Science & Big Data Lab", "Labs", "Computer Labs Block", "Ground Floor", "Computing Lab", 60, "09:00 AM - 05:30 PM", "Analytics, Python, R & Hadoop cluster simulation lab.", "60 Workstations, Projector, AC", "NODE_LABS_GF", 4, 835, 252),
        ("LOC_CL_CLOUD", "CL-CLD", "Cloud & DevOps Lab", "Labs", "Computer Labs Block", "First Floor", "Computing Lab", 60, "09:00 AM - 06:00 PM", "AWS/GCP/Docker/Kubernetes hands-on training laboratory.", "60 Workstations, Gigabit Fiber, AC", "NODE_LABS_FF", 3, 745, 305),
        ("LOC_CL_CYBER", "CL-CYB", "Cybersecurity & Network Lab", "Labs", "Computer Labs Block", "First Floor", "Computing Lab", 50, "09:00 AM - 05:30 PM", "Cisco switches, firewall sandboxes & ethical hacking testbed.", "Cisco Rack, 50 PCs, AC", "NODE_LABS_FF", 4, 835, 305),
        ("LOC_CL_SERVER", "CL-SRV", "Central Server & NOC Room", "Labs", "Computer Labs Block", "Ground Floor", "Server Facility", 4, "24x7 Monitored", "Campus data center, Wi-Fi controller & biometric/CCTV server room.", "Precision Cooling, Redundant UPS", "NODE_LABS_GF", 5, 795, 278),
        ("LOC_CL_CABIN", "CL-FC-01", "Cabin CL-01 (Mr. Deepak Soni)", "Faculty Cabins", "Computer Labs Block", "Ground Floor", "In-Charge Cabin", 3, "09:00 AM - 05:30 PM", "Cabin of the Central Computing & Labs In-Charge.", "Network Console, Help Desk", "NODE_LABS_GF", 3, 795, 326),

        # Central Library Block
        ("LOC_LIB_MAIN", "LIB-01", "Central Reading Hall", "Library & Halls", "Library Block", "Ground Floor", "Reading Hall", 220, "08:30 AM - 08:00 PM", "Quiet air-conditioned central reading room with 35,000+ engineering & management volumes.", "220 Study Seats, Silent Zone, Power Sockets, AC", "NODE_LIBRARY", 3, 155, 405),
        ("LOC_LIB_DIGI", "LIB-DIG", "Digital Library & E-Journals", "Library & Halls", "Library Block", "Ground Floor", "Digital Center", 45, "08:30 AM - 07:30 PM", "IEEE, Springer, NPTEL & Delnet e-library computer kiosk section.", "45 Terminals, Headphones, High-Speed Fiber", "NODE_LIBRARY", 4, 215, 405),
        ("LOC_LIB_ISSUE", "LIB-CNT", "Book Issue & Return Counter", "Library & Halls", "Library Block", "Ground Floor", "Service Desk", 10, "09:00 AM - 05:00 PM", "RFID barcode book circulation, semester book bank & no-dues counter.", "RFID Scanner, Book Drop Box", "NODE_LIBRARY", 2, 155, 432),
        ("LOC_LIB_CABIN", "LIB-FC-01", "Chief Librarian Cabin (Mrs. Sunita Shrivastava)", "Faculty Cabins", "Library Block", "Ground Floor", "Librarian Cabin", 3, "09:00 AM - 05:00 PM", "Cabin of Chief Librarian for research paper access & book requisitions.", "Catalog Terminal, AC", "NODE_LIBRARY", 3, 215, 432),

        # Administrative Block
        ("LOC_ADM_DIR", "ADM-DIR", "Director Executive Cabin", "Faculty Cabins", "Administrative Block", "Ground Floor", "Director Cabin", 8, "09:30 AM - 05:30 PM", "Office of the Campus Director inside Administrative Block.", "Executive Desk, Meeting Table, AC", "NODE_ADMIN", 3, 730, 425),
        ("LOC_ADM_REG", "ADM-REG", "Registrar & Academic Cell", "Offices & Admin", "Administrative Block", "Ground Floor", "Office", 10, "09:00 AM - 05:00 PM", "University RGPV enrollment, migration certificates, transcripts & academic records office.", "Record Vault, Student Counter", "NODE_ADMIN", 3, 835, 425),
        ("LOC_ADM_ACC", "ADM-ACC", "Accounts & Fee Counter", "Offices & Admin", "Administrative Block", "Ground Floor", "Finance Desk", 12, "09:30 AM - 04:30 PM", "Tuition, bus & hostel fee payment desk, receipt verification & DD counter.", "POS/UPI Desk, Token Queue", "NODE_ADMIN", 4, 730, 472),
        ("LOC_ADM_EXAM", "ADM-EXM", "Examination & Results Cell", "Offices & Admin", "Administrative Block", "Ground Floor", "Exam Office", 8, "09:00 AM - 05:00 PM", "Mid-sem/end-sem exam forms, admit cards, revaluation & grade sheet desk.", "Secure Storage, Exam Desk", "NODE_ADMIN", 4, 835, 472),
        ("LOC_ADM_SCHOL", "ADM-SCH", "Scholarship & Student Welfare", "Offices & Admin", "Administrative Block", "Ground Floor", "Welfare Cell", 6, "09:30 AM - 05:00 PM", "MP Scholarship, Post-Matric & student bus-pass assistance desk.", "Document Verification Desk", "NODE_ADMIN", 5, 795, 488),

        # Mess & Hostels Facilities
        ("LOC_MESS_BOYS", "MESS-B", "Boys Mess Dining Wing", "Mess & Canteen", "Mess Complex", "Ground Floor", "Dining Hall", 250, "07:30 AM - 09:30 PM", "Spacious boys dining hall serving 4 nutritious meals daily.", "250 Seats, RO Water, Buffet Counter", "NODE_MESS_BOYS", 2, 130, 308),
        ("LOC_MESS_GIRLS", "MESS-G", "Girls Mess Dining Wing", "Mess & Canteen", "Mess Complex", "Ground Floor", "Dining Hall", 200, "07:30 AM - 09:30 PM", "Clean, dedicated girls dining wing inside the Central Mess Complex.", "200 Seats, RO Water, Buffet Counter", "NODE_MESS_GIRLS", 2, 225, 308),
        ("LOC_MESS_CABIN", "MESS-FC", "Mess Manager Cabin (Mr. Rakesh Yadav)", "Faculty Cabins", "Mess Complex", "Ground Floor", "Supervisor Cabin", 4, "07:00 AM - 09:30 PM", "Mess feedback, monthly meal pass & hygiene supervision cabin.", "Feedback Register, Menu Display", "NODE_MESS", 3, 180, 332),
        ("LOC_HB_WARDEN", "HB-WRD", "Boys Hostel Warden Cabin (Mr. Rajeshwar Tiwari)", "Faculty Cabins", "Boys Hostel (Block A)", "Ground Floor", "Warden Cabin", 4, "24x7 On-Campus", "Warden office for Boys Hostel room allotment, gate pass & discipline.", "Biometric Desk, CCTV Monitor", "NODE_HB_GF", 2, 130, 126),
        ("LOC_HB_COMMON", "HB-COM", "Boys Hostel Common & TV Lounge", "Hostels", "Boys Hostel (Block A)", "Ground Floor", "Common Room", 60, "06:00 AM - 11:00 PM", "Indoor games (Table Tennis, Carrom, Chess) & TV lounge for Boys Hostel residents.", "Smart TV, TT Table, Wi-Fi", "NODE_HB_GF", 3, 225, 126),
        ("LOC_HG_WARDEN", "HG-WRD", "Girls Hostel Warden Cabin (Mrs. Meenakshi Sharma)", "Faculty Cabins", "Girls Hostel (Block B)", "Ground Floor", "Warden Cabin", 4, "24x7 On-Campus", "Warden office & 24x7 security desk for Girls Hostel Block B.", "Visitor Register, CCTV Monitor", "NODE_HG_GF", 2, 130, 226),
        ("LOC_HG_COMMON", "HG-COM", "Girls Hostel Study & Recreation Hall", "Hostels", "Girls Hostel (Block B)", "Ground Floor", "Common Room", 55, "06:00 AM - 11:00 PM", "Quiet study lounge & indoor recreation hall inside Girls Hostel Block B.", "Study Desks, Indoor Games, Wi-Fi", "NODE_HG_GF", 3, 225, 226),
    ]

    conn.executemany(
        """
        INSERT INTO locations (
            id, code, name, category, building, floor, room_type, capacity,
            timings, description, amenities, graph_node_id, door_offset_m, map_x, map_y
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        locs,
    )


def _seed_faculty(conn: sqlite3.Connection):
    count = conn.execute("SELECT COUNT(*) FROM faculty").fetchone()[0]
    if count > 0:
        return

    members = [
        ("Dr. Keshavendra Choudhary", "Campus Director", "Administration", "ADM-DIR", "LOC_ADM_DIR", "director@sistecgn.ac.in", "Ext. 101", "10:00 AM - 05:00 PM", "Academic Governance & Institutional Leadership", "Available"),
        ("Dr. Swati Saxena", "Principal", "Administration", "CAB-PRIN", "LOC_PRINCIPAL", "principal@sistecgn.ac.in", "Ext. 102", "09:30 AM - 05:00 PM", "Engineering Education & Quality Assurance", "Available"),
        ("Dr. Ananya Verma", "Professor & CSE Academic Lead", "CSE", "FC-101", "LOC_FC101", "ananya.verma@sistecgn.ac.in", "Ext. 201", "10:00 AM - 04:30 PM", "Artificial Intelligence & Distributed Systems", "Available"),
        ("Prof. Rohit Deshmukh", "Associate Professor", "CSE", "FC-102", "LOC_FC102", "rohit.deshmukh@sistecgn.ac.in", "Ext. 202", "10:00 AM - 04:30 PM", "Data Structures, Algorithms & Competitive Coding", "Available"),
        ("Prof. Neha Tiwari", "Assistant Professor", "CSE", "FC-103", "LOC_FC103", "neha.tiwari@sistecgn.ac.in", "Ext. 203", "10:00 AM - 04:30 PM", "Database Management Systems & Data Mining", "In Lecture"),
        ("Dr. Vikram Kulkarni", "Associate Professor", "CSE", "FC-104", "LOC_FC104", "vikram.kulkarni@sistecgn.ac.in", "Ext. 204", "10:30 AM - 04:30 PM", "Operating Systems & Linux Kernel Architecture", "Available"),
        ("Prof. Priya Nair", "Assistant Professor", "CSE", "FC-105", "LOC_FC105", "priya.nair@sistecgn.ac.in", "Ext. 205", "10:00 AM - 04:30 PM", "Full-Stack Web Engineering & Minor Projects", "Available"),
        ("Prof. Amitabh Joshi", "Assistant Professor", "CSE", "FC-106", "LOC_FC106", "amitabh.joshi@sistecgn.ac.in", "Ext. 206", "10:00 AM - 04:30 PM", "Computer Networks & Cloud Infrastructure", "Available"),
        ("Dr. Ajitabh Verma", "Head of Department (CSE)", "CSE", "HOD-CSE", "LOC_HOD_CSE", "hod.cse@sistecgn.ac.in", "Ext. 200", "09:30 AM - 05:00 PM", "Software Architecture & Machine Learning", "Available"),
        ("Dr. Sandeep Mishra", "Head of Department (ECE)", "ECE", "B-FC-01", "LOC_B_FC01", "hod.ece@sistecgn.ac.in", "Ext. 301", "09:30 AM - 05:00 PM", "VLSI Design & Embedded IoT Systems", "Available"),
        ("Prof. Kavita Saxena", "Head of Department (AI & ML)", "CSE-AIML", "B-FC-02", "LOC_B_FC02", "hod.aiml@sistecgn.ac.in", "Ext. 302", "09:30 AM - 05:00 PM", "Deep Learning, NLP & Computer Vision", "In Meeting"),
        ("Prof. Manish Dubey", "Training & Placement Officer", "T&P Cell", "B-FC-03", "LOC_B_FC03", "tpo@sistecgn.ac.in", "Ext. 305", "09:30 AM - 05:30 PM", "Campus Placements, Corporate Relations & Internships", "Available"),
        ("Dr. Ritu Chouhan", "Professor & First-Year Coordinator", "Applied Sciences", "B-FC-04", "LOC_B_FC04", "ritu.chouhan@sistecgn.ac.in", "Ext. 308", "09:30 AM - 05:00 PM", "Engineering Mathematics & Numerical Methods", "Available"),
        ("Prof. Harshvardhan Patel", "Assistant Professor", "ME", "B-FC-05", "LOC_B_FC05", "harsh.patel@sistecgn.ac.in", "Ext. 310", "10:00 AM - 04:30 PM", "CAD/CAM & Thermal Engineering", "Available"),
        ("Prof. Shreya Agrawal", "Assistant Professor", "CE", "B-FC-06", "LOC_B_FC06", "shreya.agrawal@sistecgn.ac.in", "Ext. 312", "10:00 AM - 04:30 PM", "Structural Analysis & Surveying", "In Lab"),
        ("Mr. Deepak Soni", "Central Labs In-Charge", "IT Infrastructure", "CL-FC-01", "LOC_CL_CABIN", "labs.admin@sistecgn.ac.in", "Ext. 401", "09:00 AM - 05:30 PM", "Campus Network, Server NOC & Computing Labs", "Available"),
        ("Mrs. Sunita Shrivastava", "Chief Librarian", "Library", "LIB-FC-01", "LOC_LIB_CABIN", "librarian@sistecgn.ac.in", "Ext. 501", "09:00 AM - 05:00 PM", "Digital Archives, IEEE Access & Book Circulation", "Available"),
        ("Mr. Rajeshwar Tiwari", "Boys Hostel Chief Warden", "Hostel", "HB-WRD", "LOC_HB_WARDEN", "warden.boys@sistecgn.ac.in", "Ext. 601", "24x7 Campus Residence", "Boys Hostel Welfare & Allotment", "Available"),
        ("Mrs. Meenakshi Sharma", "Girls Hostel Chief Warden", "Hostel", "HG-WRD", "LOC_HG_WARDEN", "warden.girls@sistecgn.ac.in", "Ext. 602", "24x7 Campus Residence", "Girls Hostel Welfare & Security", "Available"),
        ("Mr. Rakesh Yadav", "Mess & Dining Supervisor", "Mess", "MESS-FC", "LOC_MESS_CABIN", "mess@sistecgn.ac.in", "Ext. 610", "07:00 AM - 09:30 PM", "Hygiene, Meal Planning & Student Dining", "Available"),
    ]

    conn.executemany(
        """
        INSERT INTO faculty (
            name, designation, department, cabin_id, location_id,
            email, extension, visiting_hours, specialization, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        members,
    )


def _seed_hostel_rooms(conn: sqlite3.Connection):
    count = conn.execute("SELECT COUNT(*) FROM hostel_rooms").fetchone()[0]
    if count > 0:
        return

    boys_names = [
        "Aarav Sharma", "Vivaan Patel", "Aditya Verma", "Vihaan Gupta", "Arjun Tiwari",
        "Sai Dubey", "Reyansh Joshi", "Ayaan Khan", "Krishna Yadav", "Ishaan Mishra",
        "Kabir Chouhan", "Rohan Rajput", "Yash Agrawal", "Pranav Soni", "Karan Singh",
        "Nikhil Jain", "Harshvardhan Patel", "Siddharth Mehta", "Ankit Pandey", "Manav Kulkarni",
        "Devansh Saxena", "Tushar Deshmukh", "Gaurav Shrivastava", "Mayank Thakur", "Utkarsh Nair",
        "Shubham Lodhi", "Prashant Kurmi", "Ayush Chaturvedi", "Ritvik Bhargava", "Samarth Sen",
        "Tanmay Gour", "Aryan Malviya", "Chirag Solanki", "Lakshya Rathore", "Varun Tomar",
        "Abhishek Ahirwar", "Mohit Vishwakarma", "Deepak Kushwah", "Sumit Raghuwanshi", "Kunal Paliwal",
    ]
    girls_names = [
        "Ananya Verma", "Diya Sharma", "Aadhya Patel", "Myra Gupta", "Pari Tiwari",
        "Kavya Dubey", "Saanvi Joshi", "Riya Khan", "Meera Yadav", "Nandini Mishra",
        "Ishita Chouhan", "Tanya Rajput", "Sneha Agrawal", "Pooja Soni", "Shruti Singh",
        "Muskan Jain", "Simran Kaur", "Aakanksha Mehta", "Pragya Pandey", "Saloni Kulkarni",
        "Neha Saxena", "Vaishnavi Deshmukh", "Kriti Shrivastava", "Mansi Thakur", "Aditi Nair",
        "Palak Lodhi", "Swati Kurmi", "Radhika Chaturvedi", "Sanya Bhargava", "Niharika Sen",
        "Bhavna Gour", "Divya Malviya", "Komal Solanki", "Roshni Rathore", "Sakshi Tomar",
        "Garima Ahirwar", "Khushi Vishwakarma", "Priyanka Kushwah", "Nisha Raghuwanshi", "Vidhi Paliwal",
    ]

    floors_spec = [
        ("Ground Floor", 100, 18),  # 101..118 (18 rooms)
        ("First Floor", 200, 19),   # 201..219 (19 rooms)
        ("Second Floor", 300, 18),  # 301..318 (18 rooms) -> total 55 rooms per hostel!
    ]

    rows = []

    for hostel_type, prefix, block_name, node_map, names in [
        (
            "Boys",
            "BH",
            "Hostel Block A (Boys)",
            {"Ground Floor": "NODE_HB_GF", "First Floor": "NODE_HB_FF", "Second Floor": "NODE_HB_SF"},
            boys_names,
        ),
        (
            "Girls",
            "GH",
            "Hostel Block B (Girls)",
            {"Ground Floor": "NODE_HG_GF", "First Floor": "NODE_HG_FF", "Second Floor": "NODE_HG_SF"},
            girls_names,
        ),
    ]:
        idx = 0
        for floor_name, base_num, room_count in floors_spec:
            for offset in range(1, room_count + 1):
                num = base_num + offset
                room_number = f"{prefix}-{num}"
                # Deterministic mix of Single (AC/Non-AC), Double, Triple rooms and occupancy
                if offset % 6 == 0:
                    room_category = "Single AC"
                    capacity = 1
                    fee = 8500
                    amenities = "AC, Study Desk, Wardrobe, High-Speed Wi-Fi, Attached Washroom"
                elif offset % 3 == 0:
                    room_category = "Double Sharing"
                    capacity = 2
                    fee = 6200
                    amenities = "2 Beds, Study Desks, Almirahs, Ceiling Fan, High-Speed Wi-Fi"
                else:
                    room_category = "Triple Sharing"
                    capacity = 3
                    fee = 5000
                    amenities = "3 Beds, Study Tables, Book Racks, Ventilation, High-Speed Wi-Fi"

                # Pattern of Available, Partially Occupied, Occupied, and occasional Maintenance
                mod = (idx + (1 if hostel_type == "Girls" else 0)) % 11
                if mod == 10:
                    occupied = 0
                    status = "Maintenance"
                    occupants = "Scheduled Painting & Plumbing Maintenance"
                elif mod in (1, 5):
                    occupied = 0
                    status = "Available"
                    occupants = "Vacant — Ready for Allotment"
                elif mod in (2, 7) and capacity > 1:
                    occupied = max(1, capacity - 1)
                    status = "Partially Occupied"
                    picked = [names[(idx + k) % len(names)] for k in range(occupied)]
                    occupants = ", ".join(picked)
                else:
                    occupied = capacity
                    status = "Occupied"
                    picked = [names[(idx + k) % len(names)] for k in range(occupied)]
                    occupants = ", ".join(picked)

                door_offset = 6.0 + offset * 1.4
                rows.append(
                    (
                        room_number,
                        hostel_type,
                        block_name,
                        floor_name,
                        room_category,
                        capacity,
                        occupied,
                        status,
                        occupants,
                        amenities,
                        fee,
                        node_map[floor_name],
                        round(door_offset, 1),
                    )
                )
                idx += 1

    conn.executemany(
        """
        INSERT INTO hostel_rooms (
            room_number, hostel_type, block_name, floor, room_category,
            capacity, occupied_beds, status, occupants, amenities,
            monthly_fee, graph_node_id, door_offset_m
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


def _seed_mess_schedule(conn: sqlite3.Connection):
    count = conn.execute("SELECT COUNT(*) FROM mess_schedule").fetchone()[0]
    if count > 0:
        return

    meals = [
        (
            "Breakfast",
            "07:30 AM - 09:30 AM",
            "Poha, Jalebi, Sev, Masala Chai, Milk",
            "Aloo Paratha, Curd, Pickle, Tea",
            "Idli Sambhar, Coconut Chutney, Coffee",
            "Upma, Sprouts, Bread Butter, Tea",
            "Chole Bhature / Kulche, Tea, Banana",
            "Masala Dosa, Sambhar, Chutney, Tea",
            "Pav Bhaji / Stuffed Paratha, Curd, Tea",
        ),
        (
            "Lunch",
            "12:30 PM - 02:30 PM",
            "Rajma Masala, Jeera Rice, Aloo Gobhi, Roti, Salad, Boondi Raita",
            "Dal Tadka, Paneer Butter Masala, Pulao, Roti, Salad",
            "Kadhi Pakora, Bhindi Fry, Steamed Rice, Roti, Papad",
            "Chana Dal, Mix Veg, Jeera Rice, Roti, Curd",
            "Dal Makhani, Matar Paneer, Veg Pulao, Butter Roti, Sweet",
            "Moong Dal, Aloo Matar, Rice, Roti, Pickle, Buttermilk",
            "Special Thali: Paneer Kofta, Dal Fry, Pulao, Puri/Roti, Gulab Jamun",
        ),
        (
            "Evening Snacks",
            "05:00 PM - 06:00 PM",
            "Samosa & Tamarind Chutney, Ginger Tea",
            "Veg Sandwich, Green Chutney, Coffee",
            "Bread Pakora, Ketchup, Masala Chai",
            "Macaroni / Pasta, Lemon Tea",
            "Kachori / Khaman Dhokla, Tea",
            "Veg Cutlet, Chutney, Coffee",
            "Maggi / Bhel Puri, Cold Coffee / Tea",
        ),
        (
            "Dinner",
            "07:45 PM - 09:30 PM",
            "Dal Fry, Baingan Bharta, Rice, Roti, Kheer",
            "Arhar Dal, Sev Tamatar, Jeera Rice, Roti, Salad",
            "Shahi Paneer / Soyabean Curry, Dal, Pulao, Roti, Custard",
            "Chole Masala, Aloo Jeera, Rice, Roti, Halwa",
            "Mixed Dal, Tinda/Lauki Masala, Rice, Roti, Salad",
            "Khichdi / Dal Tadka, Aloo Bhujia, Roti, Ice Cream",
            "Light Special: Dal, Seasonal Veg, Rice, Roti, Sweet",
        ),
    ]

    conn.executemany(
        """
        INSERT INTO mess_schedule (
            meal_type, timings, monday_menu, tuesday_menu, wednesday_menu,
            thursday_menu, friday_menu, saturday_menu, sunday_menu
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        meals,
    )


def _seed_demo_users(conn: sqlite3.Connection):
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count > 0:
        return

    now = datetime.now(timezone.utc).isoformat()
    demo_accounts = [
        ("Krish Patidar", "0187CS231045", "student@sistecgn.ac.in", "Student", "CSE", "9876543210", "Sistec@123"),
        ("Dr. Ananya Verma", "FAC-CSE-101", "faculty@sistecgn.ac.in", "Faculty", "CSE", "9826012345", "Faculty@123"),
        ("Campus Administrator", "ADMIN-GN-01", "admin@sistecgn.ac.in", "Admin", "Administration", "9826000001", "Admin@123"),
    ]
    for full_name, college_id, email, role, dept, phone, raw_pw in demo_accounts:
        pw_hash, salt = hash_password(raw_pw)
        conn.execute(
            """
            INSERT INTO users (
                full_name, college_id, email, role, department, phone,
                password_hash, password_salt, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (full_name, college_id, email, role, dept, phone, pw_hash, salt, now),
        )
