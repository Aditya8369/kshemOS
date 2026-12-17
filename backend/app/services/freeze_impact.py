import networkx as nx

SIMULATOR_ACCOUNTS = {
    "ACC-1001": {"holder": "Victim Origin A", "bank": "SBI", "tier": "origin"},
    "ACC-1008": {"holder": "Victim Origin B", "bank": "PNB", "tier": "origin"},
    "ACC-1002": {"holder": "R. Verma Enterprises", "bank": "ICICI", "tier": "mule_1"},
    "ACC-1009": {"holder": "Apex Digital Hub", "bank": "Yes Bank", "tier": "mule_1"},
    "ACC-1004": {"holder": "K. Nair Traders", "bank": "HDFC", "tier": "mule_2"},
    "ACC-1011": {"holder": "S. Kulkarni Infra", "bank": "IndusInd", "tier": "mule_2"},
    "ACC-1006": {"holder": "V. Singh Logistics", "bank": "Axis", "tier": "mule_3"},
    "ACC-1007": {"holder": "M. Das Retail", "bank": "Kotak", "tier": "mule_3"},
    "ACC-1010": {"holder": "Offshore Exchange Exit", "bank": "VASP-IN", "tier": "sink"},
    "ACC-1012": {"holder": "Cross-Border Hawala Sink", "bank": "VASP-AE", "tier": "sink"},
}

SIMULATOR_FLOW_EDGES = [
    {"tx_id": "TX-9001", "source": "ACC-1001", "target": "ACC-1002", "capacity": 245000.0, "rail": "IMPS"},
    {"tx_id": "TX-9002", "source": "ACC-1002", "target": "ACC-1004", "capacity": 240000.0, "rail": "IMPS"},
    {"tx_id": "TX-9003", "source": "ACC-1004", "target": "ACC-1006", "capacity": 180000.0, "rail": "RTGS"},
    {"tx_id": "TX-9004", "source": "ACC-1004", "target": "ACC-1007", "capacity": 58000.0, "rail": "UPI"},
    {"tx_id": "TX-9005", "source": "ACC-1006", "target": "ACC-1010", "capacity": 175000.0, "rail": "CRYPTO_P2P"},
    {"tx_id": "TX-9006", "source": "ACC-1007", "target": "ACC-1010", "capacity": 55000.0, "rail": "ATM_CASHOUT"},
    {"tx_id": "TX-9007", "source": "ACC-1008", "target": "ACC-1009", "capacity": 490000.0, "rail": "IMPS"},
    {"tx_id": "TX-9008", "source": "ACC-1009", "target": "ACC-1011", "capacity": 485000.0, "rail": "NEFT"},
    {"tx_id": "TX-9009", "source": "ACC-1011", "target": "ACC-1010", "capacity": 310000.0, "rail": "CRYPTO_P2P"},
    {"tx_id": "TX-9010", "source": "ACC-1002", "target": "ACC-1009", "capacity": 65000.0, "rail": "UPI"},
    {"tx_id": "TX-9011", "source": "ACC-1011", "target": "ACC-1012", "capacity": 170000.0, "rail": "WIRE"},
    {"tx_id": "TX-9012", "source": "ACC-1007", "target": "ACC-1012", "capacity": 40000.0, "rail": "UPI"},
]


def _build_flow_network(excluded_nodes: set[str] | None = None) -> nx.DiGraph:
    blocked = excluded_nodes or set()
    graph = nx.DiGraph()
    for acc_id, meta in SIMULATOR_ACCOUNTS.items():
        if acc_id not in blocked:
            graph.add_node(acc_id, **meta)

    for edge in SIMULATOR_FLOW_EDGES:
        u, v = edge["source"], edge["target"]
        if u in graph and v in graph:
            graph.add_edge(
                u,
                v,
                tx_id=edge["tx_id"],
                capacity=float(edge["capacity"]),
                rail=edge["rail"],
            )
    return graph


def _evaluate_network_metrics(graph: nx.DiGraph, origins: list[str], sinks: list[str]) -> dict:
    active_origins = [o for o in origins if o in graph]
    active_sinks = [s for s in sinks if s in graph]

    exit_paths = []
    for src in active_origins:
        for dst in active_sinks:
            if nx.has_path(graph, src, dst):
                for path in nx.all_simple_paths(graph, source=src, target=dst, cutoff=6):
                    bottleneck = min(
                        graph.edges[u, v]["capacity"]
                        for u, v in zip(path[:-1], path[1:])
                    )
                    exit_paths.append(
                        {
                            "origin": src,
                            "sink": dst,
                            "nodes": path,
                            "hop_count": len(path) - 1,
                            "bottleneck_inr": round(bottleneck, 2),
                        }
                    )

    if not active_origins or not active_sinks or not exit_paths:
        return {
            "active_exit_paths": [],
            "active_path_count": 0,
            "max_cashout_flow_inr": 0.0,
            "min_cut_nodes": [],
        }

    flow_graph = graph.copy()
    super_src = "__SUPER_SRC__"
    super_snk = "__SUPER_SNK__"
    flow_graph.add_node(super_src)
    flow_graph.add_node(super_snk)

    for o in active_origins:
        out_cap = sum(d["capacity"] for _, _, d in graph.out_edges(o, data=True))
        flow_graph.add_edge(super_src, o, capacity=max(1.0, out_cap))

    for s in active_sinks:
        in_cap = sum(d["capacity"] for _, _, d in graph.in_edges(s, data=True))
        flow_graph.add_edge(s, super_snk, capacity=max(1.0, in_cap))

    max_flow_val, _ = nx.maximum_flow(
        flow_graph, super_src, super_snk, capacity="capacity"
    )

    cut_candidates = []
    for node_id, meta in graph.nodes(data=True):
        if meta.get("tier") in {"origin", "sink"}:
            continue
        test_graph = graph.copy()
        test_graph.remove_node(node_id)
        test_flow = test_graph.copy()
        test_flow.add_node(super_src)
        test_flow.add_node(super_snk)
        for o in active_origins:
            if o in test_graph:
                out_cap = sum(d["capacity"] for _, _, d in test_graph.out_edges(o, data=True))
                test_flow.add_edge(super_src, o, capacity=max(1.0, out_cap))
        for s in active_sinks:
            if s in test_graph:
                in_cap = sum(d["capacity"] for _, _, d in test_graph.in_edges(s, data=True))
                test_flow.add_edge(s, super_snk, capacity=max(1.0, in_cap))
        reduced_flow, _ = nx.maximum_flow(
            test_flow, super_src, super_snk, capacity="capacity"
        )
        impact = round(max_flow_val - reduced_flow, 2)
        if impact > 0:
            cut_candidates.append(
                {
                    "account_id": node_id,
                    "holder": meta.get("holder", node_id),
                    "bank": meta.get("bank", "Unknown"),
                    "flow_reduction_inr": impact,
                }
            )

    cut_candidates.sort(key=lambda c: c["flow_reduction_inr"], reverse=True)
    exit_paths.sort(key=lambda p: p["bottleneck_inr"], reverse=True)

    return {
        "active_exit_paths": exit_paths,
        "active_path_count": len(exit_paths),
        "max_cashout_flow_inr": round(float(max_flow_val), 2),
        "min_cut_nodes": cut_candidates[:4],
    }


def simulate_freeze_intervention(frozen_accounts: list[str] | None = None) -> dict:
    origins = [
        acc_id for acc_id, m in SIMULATOR_ACCOUNTS.items() if m["tier"] == "origin"
    ]
    sinks = [
        acc_id for acc_id, m in SIMULATOR_ACCOUNTS.items() if m["tier"] == "sink"
    ]

    valid_frozen = {
        acc.strip().upper()
        for acc in (frozen_accounts or [])
        if acc and acc.strip().upper() in SIMULATOR_ACCOUNTS
    }

    baseline_graph = _build_flow_network(set())
    baseline_metrics = _evaluate_network_metrics(baseline_graph, origins, sinks)

    post_freeze_graph = _build_flow_network(valid_frozen)
    post_metrics = _evaluate_network_metrics(post_freeze_graph, origins, sinks)

    baseline_flow = baseline_metrics["max_cashout_flow_inr"]
    remaining_flow = post_metrics["max_cashout_flow_inr"]
    blocked_inr = round(max(0.0, baseline_flow - remaining_flow), 2)
    disruption_pct = (
        round((blocked_inr / baseline_flow) * 100, 1) if baseline_flow > 0 else 0.0
    )

    nodes_status = []
    for acc_id, meta in SIMULATOR_ACCOUNTS.items():
        nodes_status.append(
            {
                "account_id": acc_id,
                "holder": meta["holder"],
                "bank": meta["bank"],
                "tier": meta["tier"],
                "is_frozen": acc_id in valid_frozen,
            }
        )

    edges_status = []
    for edge in SIMULATOR_FLOW_EDGES:
        is_severed = (
            edge["source"] in valid_frozen or edge["target"] in valid_frozen
        )
        edges_status.append(
            {
                **edge,
                "is_severed": is_severed,
            }
        )

    return {
        "frozen_accounts": sorted(valid_frozen),
        "baseline_cashout_flow_inr": baseline_flow,
        "remaining_cashout_flow_inr": remaining_flow,
        "blocked_volume_inr": blocked_inr,
        "disruption_pct": disruption_pct,
        "baseline_path_count": baseline_metrics["active_path_count"],
        "remaining_path_count": post_metrics["active_path_count"],
        "remaining_exit_paths": post_metrics["active_exit_paths"],
        "recommended_cut_targets": post_metrics["min_cut_nodes"],
        "nodes": nodes_status,
        "edges": edges_status,
    }