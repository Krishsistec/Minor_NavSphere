"""
SISTec GN NavSphere — Full-Stack Campus Navigation & Hostel Portal Server.
Runs on Python 3 standard library (ThreadingHTTPServer + sqlite3).
Start with: python app.py
Open in browser: http://localhost:8000
"""

from datetime import datetime, timedelta, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import re
import secrets
import sys
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from db import get_connection, hash_password, init_db, verify_password
from dijkstra import find_shortest_path

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
COLLEGE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,24}$")
PHONE_RE = re.compile(r"^[0-9]{10}$")
VALID_ROLES = {"Student", "Faculty", "Staff", "Visitor"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def clean_str(val: Any, strip: bool = True) -> str:
    if val is None or isinstance(val, (dict, list, bool)):
        return ""
    text = str(val)
    return text.strip() if strip else text


def sanitize_user(row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "college_id": row["college_id"],
        "email": row["email"],
        "role": row["role"],
        "department": row["department"],
        "phone": row["phone"],
        "created_at": row["created_at"],
    }


class NavSphereHandler(BaseHTTPRequestHandler):
    server_version = "NavSphereSISTecGN/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        sys.stdout.write(f"[{timestamp}] {self.address_string()} - {format % args}\n")

    def _send_json(
        self,
        status: int,
        payload: Dict[str, Any],
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            raise ValueError("Request body cannot be empty.")
        if length > 1_048_576:
            raise ValueError("Request payload too large.")
        raw = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid JSON payload.") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON payload must be an object.")
        return data

    def _extract_token(self) -> Optional[str]:
        auth_header = self.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
            if token:
                return token
        cookie_header = self.headers.get("Cookie", "")
        if cookie_header:
            c = cookies.SimpleCookie()
            try:
                c.load(cookie_header)
                if "navsphere_session" in c:
                    val = c["navsphere_session"].value.strip()
                    if val:
                        return val
            except cookies.CookieError:
                pass
        return None

    def _get_authenticated_user(self):
        token = self._extract_token()
        if not token:
            return None, None
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT u.*, s.expires_at
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ?
                """,
                (token,),
            ).fetchone()
            if not row:
                return None, None
            if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                conn.commit()
                return None, None
            return sanitize_user(row), token
        finally:
            conn.close()

    def _require_auth(self):
        user, token = self._get_authenticated_user()
        if not user:
            self._send_json(401, {"error": "Authentication required. Please log in."})
            return None, None
        return user, token

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path.startswith("/api/"):
            self._handle_api_get(path, query)
            return
        self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "Endpoint not found."})
            return
        self._handle_api_post(path)

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "Endpoint not found."})
            return

        user, _ = self._require_auth()
        if not user:
            return

        try:
            data = self._read_json_body()
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        if path.startswith("/api/members/"):
            member_id = path.rsplit("/", 1)[-1]
            if not member_id.isdigit():
                self._send_json(400, {"error": "Valid member ID is required."})
                return

            full_name = clean_str(data.get("full_name", ""))
            college_id = clean_str(data.get("college_id", "")).upper()
            email = clean_str(data.get("email", "")).lower()
            phone = re.sub(r"[\s\-()]", "", clean_str(data.get("phone", "")))
            role = clean_str(data.get("role", ""))
            department = clean_str(data.get("department", ""))
            password = data.get("password")

            if len(full_name) < 2 or not re.search(r"[A-Za-z]", full_name):
                self._send_json(400, {"error": "Enter a valid full name."})
                return
            if not COLLEGE_ID_RE.match(college_id):
                self._send_json(400, {"error": "Valid College / Employee ID is required."})
                return
            if not EMAIL_RE.match(email):
                self._send_json(400, {"error": "Enter a valid email address."})
                return
            if not PHONE_RE.match(phone):
                self._send_json(400, {"error": "Enter a 10-digit mobile number."})
                return
            if role not in {"Student", "Faculty", "Staff", "Admin", "Visitor"}:
                self._send_json(400, {"error": "Select a valid campus role."})
                return
            if not department:
                self._send_json(400, {"error": "Department is required."})
                return

            conn = get_connection()
            try:
                existing = conn.execute("SELECT id FROM users WHERE id = ?", (int(member_id),)).fetchone()
                if not existing:
                    self._send_json(404, {"error": "Member not found."})
                    return

                if password:
                    password = str(password)
                    if len(password) < 6:
                        self._send_json(400, {"error": "Password must be at least 6 characters."})
                        return
                    password_hash, password_salt = hash_password(password)
                    conn.execute(
                        """
                        UPDATE users
                        SET full_name = ?, college_id = ?, email = ?, role = ?, department = ?, phone = ?,
                            password_hash = ?, password_salt = ?
                        WHERE id = ?
                        """,
                        (full_name, college_id, email, role, department, phone, password_hash, password_salt, int(member_id)),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE users
                        SET full_name = ?, college_id = ?, email = ?, role = ?, department = ?, phone = ?
                        WHERE id = ?
                        """,
                        (full_name, college_id, email, role, department, phone, int(member_id)),
                    )
                conn.commit()
                row = conn.execute(
                    "SELECT id, full_name, college_id, email, role, department, phone, created_at FROM users WHERE id = ?",
                    (int(member_id),),
                ).fetchone()
                self._send_json(200, {"member": dict(row)})
            except Exception as exc:
                if "UNIQUE constraint failed" in str(exc):
                    self._send_json(409, {"error": "Email or College / Employee ID is already in use."})
                else:
                    self._send_json(400, {"error": str(exc)})
            finally:
                conn.close()
            return

        if path.startswith("/api/faculty/"):
            faculty_id = path.rsplit("/", 1)[-1]
            if not faculty_id.isdigit():
                self._send_json(400, {"error": "Valid cabin record ID is required."})
                return

            required = ("name", "designation", "department", "cabin_id", "email", "extension", "visiting_hours", "specialization", "status")
            values = {key: clean_str(data.get(key, "")) for key in required}
            if any(not values[key] for key in required):
                self._send_json(400, {"error": "All cabin fields are required."})
                return
            values["cabin_id"] = values["cabin_id"].upper()
            values["email"] = values["email"].lower()
            if not EMAIL_RE.match(values["email"]):
                self._send_json(400, {"error": "Enter a valid cabin email address."})
                return

            conn = get_connection()
            try:
                existing = conn.execute("SELECT id FROM faculty WHERE id = ?", (int(faculty_id),)).fetchone()
                if not existing:
                    self._send_json(404, {"error": "Faculty cabin not found."})
                    return
                conn.execute(
                    """
                    UPDATE faculty
                    SET name = ?, designation = ?, department = ?, cabin_id = ?, email = ?,
                        extension = ?, visiting_hours = ?, specialization = ?, status = ?
                    WHERE id = ?
                    """,
                    (
                        values["name"], values["designation"], values["department"], values["cabin_id"],
                        values["email"], values["extension"], values["visiting_hours"],
                        values["specialization"], values["status"], int(faculty_id),
                    ),
                )
                conn.commit()
                row = conn.execute(
                    """
                    SELECT f.*, l.building, l.floor
                    FROM faculty f JOIN locations l ON l.id = f.location_id
                    WHERE f.id = ?
                    """,
                    (int(faculty_id),),
                ).fetchone()
                self._send_json(200, {"faculty": dict(row)})
            except Exception as exc:
                if "UNIQUE constraint failed" in str(exc):
                    self._send_json(409, {"error": "Cabin ID is already assigned."})
                else:
                    self._send_json(400, {"error": str(exc)})
            finally:
                conn.close()
            return

        self._send_json(404, {"error": "Endpoint not found."})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path == "/api/saved-routes":
            user, _ = self._require_auth()
            if not user:
                return
            route_id = (query.get("id", [""])[0]).strip()
            if not route_id.isdigit():
                self._send_json(400, {"error": "Valid numeric route ID is required."})
                return
            conn = get_connection()
            try:
                cur = conn.execute(
                    "DELETE FROM saved_routes WHERE id = ? AND user_id = ?",
                    (int(route_id), user["id"]),
                )
                conn.commit()
                if cur.rowcount == 0:
                    self._send_json(404, {"error": "Saved route not found."})
                    return
                self._send_json(200, {"ok": True})
            finally:
                conn.close()
            return
        self._send_json(404, {"error": "Endpoint not found."})

    def _serve_static(self, req_path: str) -> None:
        rel = "index.html" if req_path in ("/", "") else req_path.lstrip("/")
        target = os.path.realpath(os.path.join(STATIC_DIR, rel))
        static_real = os.path.realpath(STATIC_DIR)
        if not target.startswith(static_real + os.sep) and target != static_real:
            self._send_json(403, {"error": "Forbidden"})
            return
        if not os.path.isfile(target):
            # SPA fallback for non-asset paths
            if "." not in os.path.basename(rel):
                target = os.path.join(static_real, "index.html")
            else:
                self._send_json(404, {"error": "File not found."})
                return

        mime_type, _ = mimetypes.guess_type(target)
        if target.endswith(".js"):
            mime_type = "application/javascript; charset=utf-8"
        elif target.endswith(".css"):
            mime_type = "text/css; charset=utf-8"
        elif target.endswith(".html"):
            mime_type = "text/html; charset=utf-8"
        elif target.endswith(".svg"):
            mime_type = "image/svg+xml"
        elif not mime_type:
            mime_type = "application/octet-stream"

        with open(target, "rb") as fh:
            data = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle_api_get(self, path: str, query: Dict[str, list]) -> None:
        if path == "/api/health":
            conn = get_connection()
            try:
                conn.execute("SELECT 1").fetchone()
                self._send_json(200, {"ok": True, "database": "sqlite_connected", "campus": "SISTec GN"})
            finally:
                conn.close()
            return

        if path == "/api/stats":
            conn = get_connection()
            try:
                stats = {
                    "locations": conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0],
                    "faculty": conn.execute("SELECT COUNT(*) FROM faculty").fetchone()[0],
                    "boys_rooms": conn.execute("SELECT COUNT(*) FROM hostel_rooms WHERE hostel_type = 'Boys'").fetchone()[0],
                    "girls_rooms": conn.execute("SELECT COUNT(*) FROM hostel_rooms WHERE hostel_type = 'Girls'").fetchone()[0],
                    "boys_available_beds": conn.execute(
                        "SELECT COALESCE(SUM(capacity - occupied_beds), 0) FROM hostel_rooms WHERE hostel_type = 'Boys' AND status != 'Maintenance'"
                    ).fetchone()[0],
                    "girls_available_beds": conn.execute(
                        "SELECT COALESCE(SUM(capacity - occupied_beds), 0) FROM hostel_rooms WHERE hostel_type = 'Girls' AND status != 'Maintenance'"
                    ).fetchone()[0],
                    "registered_members": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                    "graph_nodes": conn.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()[0],
                    "graph_edges": conn.execute("SELECT COUNT(*) FROM graph_edges").fetchone()[0],
                }
                self._send_json(200, {"stats": stats})
            finally:
                conn.close()
            return

        if path == "/api/auth/me":
            user, _ = self._get_authenticated_user()
            if not user:
                self._send_json(401, {"authenticated": False})
                return
            self._send_json(200, {"authenticated": True, "user": user})
            return

        # Protected endpoints below
        user, _ = self._require_auth()
        if not user:
            return

        if path == "/api/members":
            conn = get_connection()
            try:
                rows = conn.execute(
                    "SELECT id, full_name, college_id, email, role, department, phone, created_at FROM users ORDER BY id DESC"
                ).fetchall()
                self._send_json(200, {"members": [dict(r) for r in rows]})
            finally:
                conn.close()
            return

        if path == "/api/locations":
            conn = get_connection()
            try:
                locs = conn.execute("SELECT * FROM locations ORDER BY building, floor, code").fetchall()
                nodes = conn.execute("SELECT * FROM graph_nodes").fetchall()
                edges = conn.execute("SELECT * FROM graph_edges").fetchall()
                faculty_rows = conn.execute("SELECT * FROM faculty ORDER BY id").fetchall()
                bms = conn.execute(
                    "SELECT location_id FROM bookmarks WHERE user_id = ?", (user["id"],)
                ).fetchall()
                self._send_json(
                    200,
                    {
                        "locations": [dict(r) for r in locs],
                        "graph_nodes": [dict(r) for r in nodes],
                        "graph_edges": [dict(r) for r in edges],
                        "faculty": [dict(r) for r in faculty_rows],
                        "bookmarks": [r["location_id"] for r in bms],
                    },
                )
            finally:
                conn.close()
            return

        if path == "/api/search":
            q = (query.get("q", [""])[0]).strip().lower()
            category = (query.get("category", ["All"])[0]).strip()
            building = (query.get("building", ["All"])[0]).strip()
            floor = (query.get("floor", ["All"])[0]).strip()

            conn = get_connection()
            try:
                results = []

                # 1. Search campus locations & rooms
                locs = conn.execute("SELECT * FROM locations ORDER BY building, floor, code").fetchall()
                fac_by_loc = {}
                for f in conn.execute("SELECT * FROM faculty").fetchall():
                    fac_by_loc[f["location_id"]] = dict(f)

                for r in locs:
                    if category != "All" and category != "Hostel Rooms" and r["category"] != category:
                        continue
                    if category == "Hostel Rooms":
                        continue
                    if building != "All" and r["building"] != building:
                        continue
                    if floor != "All" and r["floor"] != floor:
                        continue
                    fac = fac_by_loc.get(r["id"])
                    haystack = " ".join(
                        [
                            r["code"],
                            r["name"],
                            r["category"],
                            r["building"],
                            r["floor"],
                            r["room_type"],
                            r["description"],
                            r["amenities"],
                            fac["name"] if fac else "",
                            fac["designation"] if fac else "",
                            fac["department"] if fac else "",
                            fac["specialization"] if fac else "",
                        ]
                    ).lower()
                    if q and q not in haystack:
                        continue
                    item = dict(r)
                    item["kind"] = "location"
                    item["faculty"] = fac
                    results.append(item)

                # 2. Search Hostel Rooms (110 rooms) when category is All or Hostel Rooms (or matching query)
                if category in ("All", "Hostels", "Hostel Rooms"):
                    h_rows = conn.execute(
                        """
                        SELECT h.*, n.x AS map_x, n.y AS map_y
                        FROM hostel_rooms h
                        JOIN graph_nodes n ON n.id = h.graph_node_id
                        ORDER BY h.hostel_type, h.room_number
                        """
                    ).fetchall()
                    for h in h_rows:
                        if building != "All" and h["block_name"] != building:
                            continue
                        if floor != "All" and h["floor"] != floor:
                            continue
                        haystack = " ".join(
                            [
                                h["room_number"],
                                h["hostel_type"],
                                h["block_name"],
                                h["floor"],
                                h["room_category"],
                                h["status"],
                                h["occupants"],
                                h["amenities"],
                            ]
                        ).lower()
                        if q and q not in haystack:
                            continue
                        # If query is empty and category is All, show a concise sample or all? Return all if filtered, or limit hostel spam when q=="" and category=="All"
                        if not q and category == "All":
                            continue
                        results.append(
                            {
                                "id": f"ROOM:{h['room_number']}",
                                "code": h["room_number"],
                                "name": f"{h['hostel_type']} Hostel Room {h['room_number']}",
                                "category": "Hostels",
                                "building": h["block_name"],
                                "floor": h["floor"],
                                "room_type": f"{h['room_category']} ({h['occupied_beds']}/{h['capacity']} beds)",
                                "capacity": h["capacity"],
                                "timings": "24x7 Hostel Access",
                                "description": f"Status: {h['status']} | Occupants: {h['occupants']}",
                                "amenities": h["amenities"],
                                "graph_node_id": h["graph_node_id"],
                                "map_x": h["map_x"],
                                "map_y": h["map_y"],
                                "kind": "hostel_room",
                                "hostel_type": h["hostel_type"],
                                "status": h["status"],
                            }
                        )

                self._send_json(200, {"results": results, "count": len(results)})
            finally:
                conn.close()
            return

        if path == "/api/faculty":
            dept = (query.get("department", ["All"])[0]).strip()
            q = (query.get("q", [""])[0]).strip().lower()
            conn = get_connection()
            try:
                rows = conn.execute(
                    """
                    SELECT f.*, l.building, l.floor, l.graph_node_id, l.map_x, l.map_y
                    FROM faculty f
                    JOIN locations l ON l.id = f.location_id
                    ORDER BY f.id
                    """
                ).fetchall()
                filtered = []
                for r in rows:
                    if dept != "All" and r["department"] != dept:
                        continue
                    hay = f"{r['name']} {r['designation']} {r['department']} {r['cabin_id']} {r['specialization']} {r['building']}".lower()
                    if q and q not in hay:
                        continue
                    filtered.append(dict(r))
                self._send_json(200, {"faculty": filtered})
            finally:
                conn.close()
            return

        if path == "/api/hostels":
            h_type = (query.get("type", ["Boys"])[0]).strip()
            floor = (query.get("floor", ["All"])[0]).strip()
            status = (query.get("status", ["All"])[0]).strip()
            category = (query.get("category", ["All"])[0]).strip()
            q = (query.get("q", [""])[0]).strip().lower()

            if h_type not in ("Boys", "Girls", "All"):
                h_type = "Boys"

            conn = get_connection()
            try:
                if h_type == "All":
                    rows = conn.execute(
                        "SELECT * FROM hostel_rooms ORDER BY hostel_type, room_number"
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM hostel_rooms WHERE hostel_type = ? ORDER BY room_number",
                        (h_type,),
                    ).fetchall()

                all_for_summary = [dict(r) for r in rows]
                filtered = []
                for r in all_for_summary:
                    if floor != "All" and r["floor"] != floor:
                        continue
                    if status != "All" and r["status"] != status:
                        continue
                    if category != "All" and r["room_category"] != category:
                        continue
                    if q:
                        hay = f"{r['room_number']} {r['occupants']} {r['room_category']} {r['floor']} {r['status']}".lower()
                        if q not in hay:
                            continue
                    filtered.append(r)

                summary = {
                    "total_rooms": len(all_for_summary),
                    "available_rooms": sum(1 for r in all_for_summary if r["status"] == "Available"),
                    "partial_rooms": sum(1 for r in all_for_summary if r["status"] == "Partially Occupied"),
                    "occupied_rooms": sum(1 for r in all_for_summary if r["status"] == "Occupied"),
                    "maintenance_rooms": sum(1 for r in all_for_summary if r["status"] == "Maintenance"),
                    "total_beds": sum(r["capacity"] for r in all_for_summary if r["status"] != "Maintenance"),
                    "available_beds": sum(
                        max(0, r["capacity"] - r["occupied_beds"])
                        for r in all_for_summary
                        if r["status"] != "Maintenance"
                    ),
                }
                self._send_json(200, {"rooms": filtered, "summary": summary, "hostel_type": h_type})
            finally:
                conn.close()
            return

        if path == "/api/mess":
            conn = get_connection()
            try:
                schedule = conn.execute("SELECT * FROM mess_schedule ORDER BY id").fetchall()
                facilities = conn.execute(
                    """
                    SELECT * FROM locations
                    WHERE category = 'Mess & Canteen'
                       OR id IN ('LOC_MESS_CABIN', 'LOC_HB_WARDEN', 'LOC_HG_WARDEN', 'LOC_MED_ROOM', 'LOC_LIB_MAIN', 'LOC_SPORTS')
                    ORDER BY code
                    """
                ).fetchall()
                self._send_json(
                    200,
                    {
                        "schedule": [dict(r) for r in schedule],
                        "facilities": [dict(r) for r in facilities],
                    },
                )
            finally:
                conn.close()
            return

        if path == "/api/route/endpoints":
            conn = get_connection()
            try:
                locs = conn.execute(
                    "SELECT id, code, name, category, building, floor FROM locations ORDER BY category, building, floor, code"
                ).fetchall()
                rooms = conn.execute(
                    "SELECT room_number, hostel_type, block_name, floor, status FROM hostel_rooms ORDER BY hostel_type, room_number"
                ).fetchall()
                self._send_json(
                    200,
                    {
                        "locations": [dict(r) for r in locs],
                        "hostel_rooms": [dict(r) for r in rooms],
                    },
                )
            finally:
                conn.close()
            return

        if path == "/api/route":
            from_id = (query.get("from", [""])[0]).strip()
            to_id = (query.get("to", [""])[0]).strip()
            avoid_stairs = (query.get("avoid_stairs", ["0"])[0]).strip() in ("1", "true", "yes")
            if not from_id or not to_id:
                self._send_json(400, {"error": "Both 'from' and 'to' locations are required."})
                return
            conn = get_connection()
            try:
                route = find_shortest_path(conn, from_id, to_id, avoid_stairs=avoid_stairs)
                self._send_json(200, {"route": route})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            finally:
                conn.close()
            return

        if path == "/api/bookmarks":
            conn = get_connection()
            try:
                rows = conn.execute(
                    """
                    SELECT l.*
                    FROM bookmarks b
                    JOIN locations l ON l.id = b.location_id
                    WHERE b.user_id = ?
                    ORDER BY b.created_at DESC
                    """,
                    (user["id"],),
                ).fetchall()
                self._send_json(200, {"bookmarks": [dict(r) for r in rows]})
            finally:
                conn.close()
            return

        if path == "/api/saved-routes":
            conn = get_connection()
            try:
                rows = conn.execute(
                    "SELECT * FROM saved_routes WHERE user_id = ? ORDER BY id DESC LIMIT 25",
                    (user["id"],),
                ).fetchall()
                self._send_json(200, {"saved_routes": [dict(r) for r in rows]})
            finally:
                conn.close()
            return

        self._send_json(404, {"error": "API endpoint not found."})

    def _handle_api_post(self, path: str) -> None:
        try:
            data = self._read_json_body()
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        if path == "/api/auth/register":
            self._handle_register(data, auto_login=True)
            return

        if path == "/api/auth/login":
            self._handle_login(data)
            return

        if path == "/api/auth/logout":
            token = self._extract_token()
            if token:
                conn = get_connection()
                try:
                    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                    conn.commit()
                finally:
                    conn.close()
            self._send_json(
                200,
                {"ok": True},
                {"Set-Cookie": "navsphere_session=; Path=/; HttpOnly; Max-Age=0; SameSite=Lax"},
            )
            return

        # Protected POST endpoints
        user, _ = self._require_auth()
        if not user:
            return

        if path == "/api/members":
            self._handle_register(data, auto_login=False)
            return

        if path == "/api/route":
            from_id = clean_str(data.get("from", ""))
            to_id = clean_str(data.get("to", ""))
            avoid_stairs = bool(data.get("avoid_stairs", False))
            if not from_id or not to_id:
                self._send_json(400, {"error": "Both starting point and destination must be selected."})
                return
            conn = get_connection()
            try:
                route = find_shortest_path(conn, from_id, to_id, avoid_stairs=avoid_stairs)
                self._send_json(200, {"route": route})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            finally:
                conn.close()
            return

        if path == "/api/bookmarks/toggle":
            loc_id = clean_str(data.get("location_id", ""))
            if not loc_id:
                self._send_json(400, {"error": "location_id is required."})
                return
            conn = get_connection()
            try:
                exists_loc = conn.execute("SELECT id FROM locations WHERE id = ?", (loc_id,)).fetchone()
                if not exists_loc:
                    self._send_json(404, {"error": "Location not found."})
                    return
                existing = conn.execute(
                    "SELECT id FROM bookmarks WHERE user_id = ? AND location_id = ?",
                    (user["id"], loc_id),
                ).fetchone()
                if existing:
                    conn.execute("DELETE FROM bookmarks WHERE id = ?", (existing["id"],))
                    bookmarked = False
                else:
                    conn.execute(
                        "INSERT INTO bookmarks (user_id, location_id, created_at) VALUES (?, ?, ?)",
                        (user["id"], loc_id, utc_now_iso()),
                    )
                    bookmarked = True
                conn.commit()
                self._send_json(200, {"bookmarked": bookmarked, "location_id": loc_id})
            finally:
                conn.close()
            return

        if path == "/api/saved-routes":
            from_id = clean_str(data.get("from_id", ""))
            from_label = clean_str(data.get("from_label", ""))
            to_id = clean_str(data.get("to_id", ""))
            to_label = clean_str(data.get("to_label", ""))
            if not from_id or not to_id or not from_label or not to_label:
                self._send_json(400, {"error": "Route fields cannot be empty."})
                return
            try:
                distance_m = float(data.get("distance_m", 0))
                walk_minutes = float(data.get("walk_minutes", 0))
            except (TypeError, ValueError):
                self._send_json(400, {"error": "Invalid distance or time values."})
                return
            avoid_stairs = 1 if data.get("avoid_stairs") else 0
            conn = get_connection()
            try:
                cur = conn.execute(
                    """
                    INSERT INTO saved_routes (
                        user_id, from_id, from_label, to_id, to_label,
                        distance_m, walk_minutes, avoid_stairs, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user["id"],
                        from_id,
                        from_label,
                        to_id,
                        to_label,
                        distance_m,
                        walk_minutes,
                        avoid_stairs,
                        utc_now_iso(),
                    ),
                )
                conn.commit()
                self._send_json(201, {"ok": True, "id": cur.lastrowid})
            finally:
                conn.close()
            return

        if path == "/api/hostels/allot":
            room_number = clean_str(data.get("room_number", "")).upper()
            action = clean_str(data.get("action", "")).lower()
            resident_name = clean_str(data.get("resident_name", ""))
            if not room_number or action not in ("allot", "vacate_one", "toggle_maintenance"):
                self._send_json(400, {"error": "Invalid hostel room action."})
                return

            conn = get_connection()
            try:
                room = conn.execute(
                    "SELECT * FROM hostel_rooms WHERE UPPER(room_number) = ?",
                    (room_number,),
                ).fetchone()
                if not room:
                    self._send_json(404, {"error": f"Hostel room {room_number} not found."})
                    return

                cap = int(room["capacity"])
                occ = int(room["occupied_beds"])
                curr_status = room["status"]
                occ_list = [
                    n.strip()
                    for n in room["occupants"].split(",")
                    if n.strip() and "Vacant" not in n and "Maintenance" not in n
                ]

                if action == "toggle_maintenance":
                    if curr_status == "Maintenance":
                        new_occ = len(occ_list)
                        if new_occ == 0:
                            new_status = "Available"
                            new_occupants = "Vacant — Ready for Allotment"
                        elif new_occ < cap:
                            new_status = "Partially Occupied"
                            new_occupants = ", ".join(occ_list)
                        else:
                            new_status = "Occupied"
                            new_occupants = ", ".join(occ_list)
                    else:
                        new_occ = 0
                        new_status = "Maintenance"
                        new_occupants = "Scheduled Painting & Plumbing Maintenance"
                elif action == "allot":
                    if curr_status == "Maintenance":
                        self._send_json(400, {"error": "Cannot allot a room under maintenance."})
                        return
                    if occ >= cap:
                        self._send_json(400, {"error": f"Room {room_number} is already full ({occ}/{cap} beds occupied)."})
                        return
                    if len(resident_name) < 2:
                        self._send_json(400, {"error": "Please enter a valid student full name to allot a bed."})
                        return
                    occ_list.append(resident_name)
                    new_occ = min(cap, occ + 1)
                    new_status = "Occupied" if new_occ >= cap else "Partially Occupied"
                    new_occupants = ", ".join(occ_list)
                else:  # vacate_one
                    if occ <= 0:
                        self._send_json(400, {"error": f"Room {room_number} has no occupied beds to vacate."})
                        return
                    if occ_list:
                        occ_list.pop()
                    new_occ = max(0, occ - 1)
                    if new_occ == 0:
                        new_status = "Available"
                        new_occupants = "Vacant — Ready for Allotment"
                    else:
                        new_status = "Partially Occupied"
                        new_occupants = ", ".join(occ_list) if occ_list else f"{new_occ} Resident(s)"

                conn.execute(
                    "UPDATE hostel_rooms SET occupied_beds = ?, status = ?, occupants = ? WHERE id = ?",
                    (new_occ, new_status, new_occupants, room["id"]),
                )
                conn.commit()
                updated = conn.execute(
                    "SELECT * FROM hostel_rooms WHERE id = ?", (room["id"],)
                ).fetchone()
                self._send_json(200, {"ok": True, "room": dict(updated)})
            finally:
                conn.close()
            return

        self._send_json(404, {"error": "API endpoint not found."})

    def _handle_register(self, data: Dict[str, Any], auto_login: bool = True) -> None:
        # Strict validation: NO empty registration is possible!
        full_name = clean_str(data.get("full_name", ""))
        college_id = clean_str(data.get("college_id", "")).upper()
        email = clean_str(data.get("email", "")).lower()
        role = clean_str(data.get("role", ""))
        department = clean_str(data.get("department", ""))
        phone = re.sub(r"[\s\-()]", "", clean_str(data.get("phone", "")))
        password = clean_str(data.get("password", ""), strip=False)
        confirm_password = clean_str(data.get("confirm_password", ""), strip=False)

        if not full_name or len(full_name) < 2 or not re.search(r"[A-Za-z]", full_name):
            self._send_json(400, {"error": "Full Name is required (at least 2 alphabetic characters)."})
            return
        if not college_id or not COLLEGE_ID_RE.match(college_id):
            self._send_json(400, {"error": "Valid Enrollment / Employee ID is required (3-24 letters, digits, '-' or '_')."})
            return
        if not email or not EMAIL_RE.match(email):
            self._send_json(400, {"error": "A valid Email Address is required."})
            return
        if role not in VALID_ROLES:
            self._send_json(400, {"error": "Please select a valid Role (Student, Faculty, Staff, or Visitor)."})
            return
        if not department:
            self._send_json(400, {"error": "Department / Branch cannot be empty."})
            return
        if not phone or not PHONE_RE.match(phone):
            self._send_json(400, {"error": "A valid 10-digit Phone Number is required."})
            return
        if not password or not password.strip() or len(password) < 6:
            self._send_json(400, {"error": "Password is required and must be at least 6 non-space characters."})
            return
        if password != confirm_password:
            self._send_json(400, {"error": "Password and Confirm Password do not match."})
            return

        conn = get_connection()
        try:
            dup_email = conn.execute(
                "SELECT id FROM users WHERE LOWER(email) = ?", (email,)
            ).fetchone()
            if dup_email:
                self._send_json(409, {"error": "An account with this Email Address already exists."})
                return

            dup_id = conn.execute(
                "SELECT id FROM users WHERE UPPER(college_id) = ?", (college_id,)
            ).fetchone()
            if dup_id:
                self._send_json(409, {"error": "This Enrollment / Employee ID is already registered."})
                return

            pw_hash, salt = hash_password(password)
            now_iso = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO users (
                    full_name, college_id, email, role, department, phone,
                    password_hash, password_salt, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (full_name, college_id, email, role, department, phone, pw_hash, salt, now_iso),
            )
            new_user_id = cur.lastrowid

            new_user = conn.execute("SELECT * FROM users WHERE id = ?", (new_user_id,)).fetchone()
            headers = None
            token = None
            if auto_login:
                token = secrets.token_hex(32)
                expires = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
                conn.execute(
                    "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                    (token, new_user_id, now_iso, expires),
                )
                headers = {
                    "Set-Cookie": f"navsphere_session={token}; Path=/; HttpOnly; Max-Age=604800; SameSite=Lax"
                }

            conn.commit()
            resp = {"ok": True, "user": sanitize_user(new_user), "message": "Registration successful."}
            if token:
                resp["token"] = token
            self._send_json(201, resp, headers)
        finally:
            conn.close()

    def _handle_login(self, data: Dict[str, Any]) -> None:
        identifier = clean_str(data.get("identifier", ""))
        password = clean_str(data.get("password", ""), strip=False)

        if not identifier:
            self._send_json(400, {"error": "Email or Enrollment/Employee ID cannot be empty."})
            return
        if not password or not password.strip():
            self._send_json(400, {"error": "Password cannot be empty."})
            return

        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT * FROM users
                WHERE LOWER(email) = ? OR UPPER(college_id) = ?
                """,
                (identifier.lower(), identifier.upper()),
            ).fetchone()
            if not row or not verify_password(password, row["password_hash"], row["password_salt"]):
                self._send_json(401, {"error": "Invalid Email/College ID or Password."})
                return

            token = secrets.token_hex(32)
            now_iso = utc_now_iso()
            expires = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (token, row["id"], now_iso, expires),
            )
            conn.commit()

            self._send_json(
                200,
                {
                    "ok": True,
                    "token": token,
                    "user": sanitize_user(row),
                },
                {
                    "Set-Cookie": f"navsphere_session={token}; Path=/; HttpOnly; Max-Age=604800; SameSite=Lax"
                },
            )
        finally:
            conn.close()


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    init_db()
    server = ThreadingHTTPServer((host, port), NavSphereHandler)
    server.daemon_threads = True
    print("=" * 64)
    print("  SISTec GN NavSphere — Campus Map, Hostel & Dijkstra Portal")
    print("=" * 64)
    print(f"  Database : {os.path.join(BASE_DIR, 'data', 'navsphere.db')}")
    print(f"  Server   : http://{host}:{port}")
    print("  Press Ctrl+C to stop the server.")
    print("=" * 64)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down NavSphere server...")
        server.server_close()


if __name__ == "__main__":
    run_port = int(os.environ.get("PORT", "8000"))
    run_server(port=run_port)
