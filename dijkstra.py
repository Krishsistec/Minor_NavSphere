"""
Dijkstra's Shortest Path Engine for SISTec GN NavSphere.
Computes true weighted shortest paths across the campus graph stored in SQLite,
supporting individual classrooms, faculty cabins, hostels (110 rooms), mess,
outdoor landmarks, multi-floor stairs/elevators, and execution trace logging.
"""

import heapq
import sqlite3
from typing import Any, Dict, List, Optional, Tuple


def resolve_endpoint(conn: sqlite3.Connection, endpoint_id: str) -> Optional[Dict[str, Any]]:
    """
    Resolve a location ID (LOC_*), hostel room (ROOM:BH-101 or BH-101),
    or raw graph node ID (NODE_*) into routing metadata.
    """
    if not endpoint_id or not isinstance(endpoint_id, str):
        return None
    raw = endpoint_id.strip()
    if not raw:
        return None

    # 1. Check locations table
    loc = conn.execute(
        """
        SELECT l.id, l.code, l.name, l.category, l.building, l.floor,
               l.graph_node_id, l.door_offset_m, l.map_x, l.map_y
        FROM locations l
        WHERE l.id = ? OR UPPER(l.code) = UPPER(?)
        """,
        (raw, raw),
    ).fetchone()
    if loc:
        return {
            "ref_id": loc["id"],
            "label": f"{loc['name']} ({loc['code']})",
            "building": loc["building"],
            "floor": loc["floor"],
            "node_id": loc["graph_node_id"],
            "door_offset_m": float(loc["door_offset_m"] or 0.0),
            "x": float(loc["map_x"]),
            "y": float(loc["map_y"]),
        }

    # 2. Check hostel_rooms table (accepts 'ROOM:BH-101' or 'BH-101')
    room_key = raw[5:] if raw.upper().startswith("ROOM:") else raw
    room = conn.execute(
        """
        SELECT h.room_number, h.hostel_type, h.block_name, h.floor,
               h.graph_node_id, h.door_offset_m, n.x, n.y
        FROM hostel_rooms h
        JOIN graph_nodes n ON n.id = h.graph_node_id
        WHERE UPPER(h.room_number) = UPPER(?)
        """,
        (room_key,),
    ).fetchone()
    if room:
        return {
            "ref_id": f"ROOM:{room['room_number']}",
            "label": f"Hostel Room {room['room_number']} ({room['block_name']} — {room['floor']})",
            "building": room["block_name"],
            "floor": room["floor"],
            "node_id": room["graph_node_id"],
            "door_offset_m": float(room["door_offset_m"] or 0.0),
            "x": float(room["x"]),
            "y": float(room["y"]),
        }

    # 3. Check graph_nodes directly
    node = conn.execute(
        "SELECT id, name, zone, floor, x, y FROM graph_nodes WHERE id = ?",
        (raw,),
    ).fetchone()
    if node:
        return {
            "ref_id": node["id"],
            "label": node["name"],
            "building": node["zone"],
            "floor": node["floor"],
            "node_id": node["id"],
            "door_offset_m": 0.0,
            "x": float(node["x"]),
            "y": float(node["y"]),
        }

    return None


def _run_dijkstra_core(
    nodes_map: Dict[str, Dict[str, Any]],
    adjacency: Dict[str, List[Dict[str, Any]]],
    start_node: str,
    end_node: str,
    stair_penalty: float = 0.0,
    forbid_stairs: bool = False,
) -> Optional[Tuple[float, List[str], List[Dict[str, Any]], List[Dict[str, Any]]]]:
    """
    Core priority-queue Dijkstra's algorithm.
    Returns (weighted_cost, node_path, edge_steps, trace_log) or None if unreachable.
    """
    dist: Dict[str, float] = {start_node: 0.0}
    real_dist: Dict[str, float] = {start_node: 0.0}
    prev_node: Dict[str, Optional[str]] = {start_node: None}
    prev_edge: Dict[str, Optional[Dict[str, Any]]] = {start_node: None}
    visited = set()
    heap: List[Tuple[float, str]] = [(0.0, start_node)]
    trace: List[Dict[str, Any]] = []
    step_num = 0

    while heap:
        curr_cost, u = heapq.heappop(heap)
        if u in visited:
            continue
        visited.add(u)
        step_num += 1

        relaxed_neighbors: List[str] = []
        if u == end_node:
            trace.append(
                {
                    "step": step_num,
                    "settled_node": u,
                    "settled_name": nodes_map[u]["name"],
                    "distance_m": round(real_dist[u], 1),
                    "relaxed": ["DESTINATION REACHED"],
                }
            )
            break

        for edge in adjacency.get(u, []):
            if forbid_stairs and edge["is_stairs"]:
                continue
            v = edge["to"]
            if v in visited:
                continue
            weight = edge["distance_m"] + (stair_penalty if edge["is_stairs"] else 0.0)
            alt_cost = curr_cost + weight
            alt_real = real_dist[u] + edge["distance_m"]
            if alt_cost < dist.get(v, float("inf")):
                dist[v] = alt_cost
                real_dist[v] = alt_real
                prev_node[v] = u
                prev_edge[v] = edge
                heapq.heappush(heap, (alt_cost, v))
                relaxed_neighbors.append(f"{nodes_map[v]['name']} ({round(alt_real, 1)}m)")

        trace.append(
            {
                "step": step_num,
                "settled_node": u,
                "settled_name": nodes_map[u]["name"],
                "distance_m": round(real_dist[u], 1),
                "relaxed": relaxed_neighbors[:4],
            }
        )

    if end_node not in prev_node and start_node != end_node:
        return None

    node_path: List[str] = []
    edge_steps: List[Dict[str, Any]] = []
    curr: Optional[str] = end_node
    while curr is not None:
        node_path.append(curr)
        edge = prev_edge.get(curr)
        if edge is not None:
            edge_steps.append(edge)
        curr = prev_node.get(curr)

    node_path.reverse()
    edge_steps.reverse()
    return real_dist.get(end_node, 0.0), node_path, edge_steps, trace


def find_shortest_path(
    conn: sqlite3.Connection,
    from_id: str,
    to_id: str,
    avoid_stairs: bool = False,
) -> Dict[str, Any]:
    """
    Compute the shortest campus path between any two SISTec GN locations/rooms/nodes
    using Dijkstra's algorithm.
    """
    start = resolve_endpoint(conn, from_id)
    end = resolve_endpoint(conn, to_id)

    if not start:
        raise ValueError(f"Unknown starting location: {from_id}")
    if not end:
        raise ValueError(f"Unknown destination location: {to_id}")

    node_rows = conn.execute("SELECT id, name, zone, floor, x, y, node_type FROM graph_nodes").fetchall()
    nodes_map: Dict[str, Dict[str, Any]] = {
        r["id"]: {
            "id": r["id"],
            "name": r["name"],
            "zone": r["zone"],
            "floor": r["floor"],
            "x": float(r["x"]),
            "y": float(r["y"]),
            "node_type": r["node_type"],
        }
        for r in node_rows
    }

    edge_rows = conn.execute(
        """
        SELECT from_node, to_node, distance_m, instruction_forward, instruction_backward,
               is_stairs, is_elevator, is_indoor
        FROM graph_edges
        """
    ).fetchall()

    adjacency: Dict[str, List[Dict[str, Any]]] = {nid: [] for nid in nodes_map}
    for e in edge_rows:
        d = float(e["distance_m"])
        adjacency[e["from_node"]].append(
            {
                "from": e["from_node"],
                "to": e["to_node"],
                "distance_m": d,
                "instruction": e["instruction_forward"],
                "is_stairs": bool(e["is_stairs"]),
                "is_elevator": bool(e["is_elevator"]),
                "is_indoor": bool(e["is_indoor"]),
            }
        )
        adjacency[e["to_node"]].append(
            {
                "from": e["to_node"],
                "to": e["from_node"],
                "distance_m": d,
                "instruction": e["instruction_backward"],
                "is_stairs": bool(e["is_stairs"]),
                "is_elevator": bool(e["is_elevator"]),
                "is_indoor": bool(e["is_indoor"]),
            }
        )

    accessibility_note = ""
    result = None
    if avoid_stairs:
        # First try strict stair-free route (uses Academic Block A Lift where available)
        result = _run_dijkstra_core(
            nodes_map, adjacency, start["node_id"], end["node_id"], forbid_stairs=True
        )
        if result is None:
            # Fall back to minimizing stairs heavily while still completing route
            result = _run_dijkstra_core(
                nodes_map, adjacency, start["node_id"], end["node_id"], stair_penalty=500.0
            )
            accessibility_note = (
                "Elevator access is available in Academic Block A; this upper hostel or wing floor "
                "requires stair access for the final floor transition."
            )
    else:
        result = _run_dijkstra_core(
            nodes_map, adjacency, start["node_id"], end["node_id"]
        )

    if result is None:
        raise ValueError("No walkable path exists between the selected locations.")

    graph_dist_m, node_path, edge_steps, trace = result

    # Same room check
    if start["ref_id"] == end["ref_id"]:
        return {
            "from": start,
            "to": end,
            "total_distance_m": 0.0,
            "walk_time_minutes": 0.0,
            "walk_time_display": "0 sec (You are already here)",
            "node_count": 1,
            "stairs_count": 0,
            "elevator_used": False,
            "avoid_stairs": avoid_stairs,
            "accessibility_note": "",
            "path_nodes": [nodes_map[start["node_id"]]],
            "steps": [
                {
                    "step_number": 1,
                    "instruction": f"You are already at {start['label']}.",
                    "distance_m": 0.0,
                    "cumulative_m": 0.0,
                    "kind": "arrive",
                    "floor": start["floor"],
                }
            ],
            "algorithm_trace": trace,
        }

    # Include room-door corridor offsets when rooms are in different places
    start_offset = start["door_offset_m"]
    end_offset = end["door_offset_m"]
    # If two rooms share the exact same corridor hub node, use sum of offsets (capped realistically)
    total_distance_m = round(graph_dist_m + start_offset + end_offset, 1)

    steps: List[Dict[str, Any]] = []
    cumulative = 0.0
    step_counter = 1

    if start_offset > 0:
        cumulative += start_offset
        steps.append(
            {
                "step_number": step_counter,
                "instruction": f"Exit {start['label']} into {nodes_map[start['node_id']]['name']}",
                "distance_m": round(start_offset, 1),
                "cumulative_m": round(cumulative, 1),
                "kind": "corridor",
                "floor": start["floor"],
            }
        )
        step_counter += 1

    stairs_count = 0
    elevator_used = False
    for edge in edge_steps:
        if edge["is_stairs"]:
            stairs_count += 1
        if edge["is_elevator"]:
            elevator_used = True
        cumulative += edge["distance_m"]
        kind = "stairs" if edge["is_stairs"] else ("elevator" if edge["is_elevator"] else ("indoor" if edge["is_indoor"] else "outdoor"))
        steps.append(
            {
                "step_number": step_counter,
                "instruction": edge["instruction"],
                "distance_m": round(edge["distance_m"], 1),
                "cumulative_m": round(cumulative, 1),
                "kind": kind,
                "floor": nodes_map[edge["to"]]["floor"],
            }
        )
        step_counter += 1

    if end_offset > 0:
        cumulative += end_offset
        steps.append(
            {
                "step_number": step_counter,
                "instruction": f"Proceed along corridor to arrive at {end['label']}",
                "distance_m": round(end_offset, 1),
                "cumulative_m": round(cumulative, 1),
                "kind": "arrive",
                "floor": end["floor"],
            }
        )
    elif steps:
        steps.append(
            {
                "step_number": step_counter,
                "instruction": f"Arrive at {end['label']}",
                "distance_m": 0.0,
                "cumulative_m": round(cumulative, 1),
                "kind": "arrive",
                "floor": end["floor"],
            }
        )

    # Walking speed ~ 1.25 m/s + 12s overhead per stair/elevator floor change
    seconds = int(round((total_distance_m / 1.25) + (stairs_count * 12) + (15 if elevator_used else 0)))
    walk_minutes = round(seconds / 60.0, 2)
    if seconds < 60:
        walk_display = f"{seconds} sec"
    else:
        mins, rem = divmod(seconds, 60)
        walk_display = f"{mins} min {rem} sec" if rem else f"{mins} min"

    return {
        "from": start,
        "to": end,
        "total_distance_m": total_distance_m,
        "walk_time_minutes": walk_minutes,
        "walk_time_display": walk_display,
        "node_count": len(node_path),
        "stairs_count": stairs_count,
        "elevator_used": elevator_used,
        "avoid_stairs": avoid_stairs,
        "accessibility_note": accessibility_note,
        "path_nodes": [nodes_map[nid] for nid in node_path],
        "steps": steps,
        "algorithm_trace": trace,
    }
