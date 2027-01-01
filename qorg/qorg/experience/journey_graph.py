"""Graph projection for advisory journey branches, parallel lanes and joins."""
from __future__ import annotations

from collections import defaultdict, deque

FORWARD_TYPES = {"Next", "Branch", "Parallel", "Join"}
CORRECTIVE_TYPES = {"Return", "Reopen"}


def build_graph(stages, transitions, *, strict=False):
    ordered = sorted((dict(row) for row in stages), key=lambda row: row.get("sequence") or 0)
    stage_map = {row["key"]: row for row in ordered}
    valid = set(stage_map)
    edges = [dict(row) for row in transitions if row.get("from_stage") in valid and row.get("to_stage") in valid]
    if not edges and not strict:
        edges = [{"from_stage": a["key"], "to_stage": b["key"], "transition_type": "Next", "priority": 100} for a, b in zip(ordered, ordered[1:])]
    incoming = {key: [] for key in valid}
    outgoing = {key: [] for key in valid}
    for edge in edges:
        outgoing[edge["from_stage"]].append(edge)
        incoming[edge["to_stage"]].append(edge)

    roots = [row["key"] for row in ordered if not [edge for edge in incoming[row["key"]] if edge.get("transition_type") in FORWARD_TYPES]]
    if not roots and ordered:
        roots = [ordered[0]["key"]]

    level = {key: 0 for key in roots}
    for _ in range(max(1, len(ordered))):
        changed = False
        for edge in edges:
            if edge.get("transition_type") not in FORWARD_TYPES or edge["from_stage"] not in level:
                continue
            candidate = level[edge["from_stage"]] + 1
            if candidate > level.get(edge["to_stage"], -1):
                level[edge["to_stage"]] = candidate
                changed = True
        if not changed:
            break
    for index, row in enumerate(ordered):
        level.setdefault(row["key"], index)

    lane_for = {}
    lane_keys = []
    for row in ordered:
        group = row.get("parallel_group") or "main"
        branch_edges = [edge for edge in incoming[row["key"]] if edge.get("branch_key")]
        if branch_edges:
            group = branch_edges[0].get("branch_key") or group
        lane_for[row["key"]] = group
        if group not in lane_keys:
            lane_keys.append(group)

    lanes = []
    for lane_index, lane_key in enumerate(lane_keys):
        lane_stages = [row["key"] for row in ordered if lane_for.get(row["key"]) == lane_key]
        lane_stages.sort(key=lambda key: (level.get(key, 0), stage_map[key].get("sequence") or 0))
        lanes.append({"key": lane_key, "label": "Main Route" if lane_key == "main" else lane_key, "index": lane_index, "stages": lane_stages})

    return {
        "is_branched": len(lanes) > 1 or any(edge.get("transition_type") in {"Branch", "Parallel", "Join", "Return", "Reopen"} for edge in edges),
        "roots": roots,
        "lanes": lanes,
        "edges": edges,
        "incoming": incoming,
        "outgoing": outgoing,
        "levels": level,
        "guidance_only": True,
        "blocking": False,
    }


def forward_prerequisites(stage_key, graph):
    return [edge for edge in graph.get("incoming", {}).get(stage_key, []) if edge.get("transition_type") in FORWARD_TYPES]


def prerequisites_satisfied(stage_key, states, graph):
    edges = forward_prerequisites(stage_key, graph)
    if not edges:
        return True
    joins = [edge for edge in edges if edge.get("transition_type") == "Join"]
    if joins:
        policy = next((edge.get("join_policy") for edge in joins if edge.get("join_policy")), "All")
        checks = [edge.get("condition_status") != "unknown" and states.get(edge["from_stage"]) in {"completed", "skipped", "not_applicable"} for edge in edges]
        return any(checks) if policy == "Any" else all(checks)
    return any(edge.get("condition_status") != "unknown" and states.get(edge["from_stage"]) in {"completed", "skipped", "not_applicable"} for edge in edges)



def project_transitions(stages, transitions, *, strict=False):
    """Reconnect paths through hidden/disabled stages without inventing cross-branch edges."""
    keys = [row["key"] for row in stages]
    valid = set(keys)
    if strict:
        return [dict(edge) for edge in transitions if edge.get("from_stage") in valid and edge.get("to_stage") in valid]
    if not transitions:
        return [{"from_stage": a, "to_stage": b, "transition_type": "Next", "priority":100}
                for a,b in zip(keys, keys[1:])]
    outgoing = defaultdict(list)
    for edge in transitions:
        if edge.get("transition_type") in FORWARD_TYPES:
            outgoing[edge["from_stage"]].append(edge)
    result = [dict(edge) for edge in transitions if edge.get("from_stage") in valid and edge.get("to_stage") in valid]
    known = {(edge["from_stage"],edge["to_stage"],edge.get("transition_type")) for edge in result}
    for source in keys:
        queue = deque((edge["to_stage"],dict(edge)) for edge in outgoing[source] if edge["to_stage"] not in valid)
        visited = set()
        while queue:
            target, path = queue.popleft()
            identity = (target,path.get("transition_type"),path.get("branch_key"),path.get("parallel_group"))
            if identity in visited:
                continue
            visited.add(identity)
            if target in valid:
                projected = {**path,"from_stage":source,"to_stage":target}
                key = (source,target,projected.get("transition_type"))
                if target != source and key not in known:
                    result.append(projected);known.add(key)
                continue
            for edge in outgoing[target]:
                # Keep branch labels most relevant to the outgoing path, and
                # the join policy at the eventual join target.
                merged = dict(path)
                if edge.get("transition_type") != "Next":
                    merged.update({key:value for key,value in edge.items() if value is not None})
                if path.get("condition_status") == "unknown" or edge.get("condition_status") == "unknown":
                    merged["condition_status"] = "unknown"
                queue.append((edge["to_stage"],merged))
    return result
