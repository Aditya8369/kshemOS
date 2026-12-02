import networkx as nx

SEED_TRANSACTIONS = [
    {
        "tx_id": "TX-9001",
        "source": "ACC-1001",
        "target": "ACC-1002",
        "amount": 245000.0,
        "latency_seconds": 140,
        "channel": "IMPS",
    },
    {
        "tx_id": "TX-9002",
        "source": "ACC-1002",
        "target": "ACC-1004",
        "amount": 240000.0,
        "latency_seconds": 95,
        "channel": "IMPS",
    },
    {
        "tx_id": "TX-9003",
        "source": "ACC-1004",
        "target": "ACC-1006",
        "amount": 180000.0,
        "latency_seconds": 180,
        "channel": "RTGS",
    },
    {
        "tx_id": "TX-9004",
        "source": "ACC-1004",
        "target": "ACC-1007",
        "amount": 58000.0,
        "latency_seconds": 210,
        "channel": "UPI",
    },
    {
        "tx_id": "TX-9005",
        "source": "ACC-1006",
        "target": "ACC-1010",
        "amount": 175000.0,
        "latency_seconds": 320,
        "channel": "CRYPTO_P2P",
    },
    {
        "tx_id": "TX-9006",
        "source": "ACC-1007",
        "target": "ACC-1010",
        "amount": 55000.0,
        "latency_seconds": 410,
        "channel": "ATM_CASHOUT",
    },
    {
        "tx_id": "TX-9007",
        "source": "ACC-1008",
        "target": "ACC-1009",
        "amount": 490000.0,
        "latency_seconds": 75,
        "channel": "IMPS",
    },
    {
        "tx_id": "TX-9008",
        "source": "ACC-1009",
        "target": "ACC-1011",
        "amount": 485000.0,
        "latency_seconds": 110,
        "channel": "NEFT",
    },
    {
        "tx_id": "TX-9009",
        "source": "ACC-1011",
        "target": "ACC-1010",
        "amount": 470000.0,
        "latency_seconds": 260,
        "channel": "CRYPTO_P2P",
    },
    {
        "tx_id": "TX-9010",
        "source": "ACC-1002",
        "target": "ACC-1009",
        "amount": 4500.0,
        "latency_seconds": 600,
        "channel": "UPI",
    },
]

ACCOUNT_PROFILES = {
    "ACC-1001": {"holder": "Victim Origin A", "bank": "SBI", "role": "victim_source"},
    "ACC-1002": {"holder": "R. Verma Enterprises", "bank": "ICICI", "role": "mule_layer_1"},
    "ACC-1004": {"holder": "K. Nair Traders", "bank": "HDFC", "role": "mule_layer_2"},
    "ACC-1006": {"holder": "V. Singh Logistics", "bank": "Axis", "role": "mule_layer_3"},
    "ACC-1007": {"holder": "M. Das Retail", "bank": "Kotak", "role": "mule_layer_3"},
    "ACC-1008": {"holder": "Victim Origin B", "bank": "PNB", "role": "victim_source"},
    "ACC-1009": {"holder": "Apex Digital Hub", "bank": "Yes Bank", "role": "mule_layer_1"},
    "ACC-1011": {"holder": "S. Kulkarni Infra", "bank": "IndusInd", "role": "mule_layer_2"},
    "ACC-1010": {"holder": "Offshore Exchange Exit", "bank": "VASP-IN", "role": "cashout_sink"},
}


def build_transaction_graph() -> nx.DiGraph:
    graph = nx.DiGraph()
    for acc_id, meta in ACCOUNT_PROFILES.items():
        graph.add_node(acc_id, **meta)

    for tx in SEED_TRANSACTIONS:
        graph.add_edge(
            tx["source"],
            tx["target"],
            tx_id=tx["tx_id"],
            amount=tx["amount"],
            latency_seconds=tx["latency_seconds"],
            channel=tx["channel"],
            weight=max(1.0, float(tx["latency_seconds"])),
        )
    return graph


def _evaluate_passthrough_nodes(graph: nx.DiGraph, sub_nodes: set[str]) -> list[dict]:
    flagged = []
    for node in sorted(sub_nodes):
        in_edges = list(graph.in_edges(node, data=True))
        out_edges = list(graph.out_edges(node, data=True))
        if not in_edges or not out_edges:
            continue

        total_in = sum(e[2]["amount"] for e in in_edges)
        total_out = sum(e[2]["amount"] for e in out_edges)
        retention_ratio = round(total_out / total_in, 3) if total_in > 0 else 0.0
        avg_exit_latency = round(
            sum(e[2]["latency_seconds"] for e in out_edges) / len(out_edges), 1
        )

        is_rapid_passthrough = retention_ratio >= 0.85 and avg_exit_latency <= 360
        velocity_score = min(
            100,
            int((retention_ratio * 55) + max(0, (600 - avg_exit_latency) / 600 * 45)),
        )

        meta = graph.nodes[node]
        flagged.append(
            {
                "account_id": node,
                "holder": meta.get("holder", node),
                "bank": meta.get("bank", "Unknown"),
                "role": meta.get("role", "intermediate"),
                "total_inflow": total_in,
                "total_outflow": total_out,
                "pass_through_ratio": retention_ratio,
                "avg_exit_latency_sec": avg_exit_latency,
                "velocity_score": velocity_score,
                "rapid_passthrough": is_rapid_passthrough,
            }
        )
    flagged.sort(key=lambda item: item["velocity_score"], reverse=True)
    return flagged


def trace_money_trail(
    source_account: str,
    target_account: str | None = None,
    max_hops: int = 5,
) -> dict:
    graph = build_transaction_graph()
    src = (source_account or "").strip().upper()
    if src not in graph:
        raise ValueError(f"Unknown source account: {src}")

    bounded_hops = max(1, min(8, int(max_hops)))
    raw_paths: list[list[str]] = []

    if target_account and target_account.strip():
        dst = target_account.strip().upper()
        if dst not in graph:
            raise ValueError(f"Unknown target account: {dst}")
        if not nx.has_path(graph, src, dst):
            raise ValueError(f"No directed fund trail from {src} to {dst}")

        fastest_path = nx.shortest_path(graph, source=src, target=dst, weight="weight")
        all_paths = list(
            nx.all_simple_paths(graph, source=src, target=dst, cutoff=bounded_hops)
        )
        raw_paths = [fastest_path] + [p for p in all_paths if p != fastest_path]
    else:
        descendants = nx.descendants(graph, src)
        sink_nodes = [
            n
            for n in descendants
            if graph.out_degree(n) == 0
            or graph.nodes[n].get("role") == "cashout_sink"
        ]
        if not sink_nodes:
            sink_nodes = list(descendants)

        for sink in sink_nodes:
            for path in nx.all_simple_paths(
                graph, source=src, target=sink, cutoff=bounded_hops
            ):
                raw_paths.append(path)

    traced_paths = []
    sub_nodes: set[str] = {src}
    sub_edges_map: dict[str, dict] = {}

    for idx, nodes_seq in enumerate(raw_paths[:12], start=1):
        hops = []
        total_latency = 0
        min_amount = float("inf")

        for u, v in zip(nodes_seq[:-1], nodes_seq[1:]):
            edge_data = graph.edges[u, v]
            sub_nodes.add(u)
            sub_nodes.add(v)
            sub_edges_map[edge_data["tx_id"]] = {
                "tx_id": edge_data["tx_id"],
                "source": u,
                "target": v,
                "amount": edge_data["amount"],
                "latency_seconds": edge_data["latency_seconds"],
                "channel": edge_data["channel"],
            }
            total_latency += int(edge_data["latency_seconds"])
            min_amount = min(min_amount, float(edge_data["amount"]))
            hops.append(
                {
                    "tx_id": edge_data["tx_id"],
                    "from_account": u,
                    "to_account": v,
                    "amount": edge_data["amount"],
                    "latency_seconds": edge_data["latency_seconds"],
                    "channel": edge_data["channel"],
                }
            )

        traced_paths.append(
            {
                "path_id": f"PATH-{idx:02d}",
                "nodes": nodes_seq,
                "hop_count": len(hops),
                "total_latency_seconds": total_latency,
                "bottleneck_amount": 0.0 if min_amount == float("inf") else min_amount,
                "is_fastest_chain": idx == 1,
                "hops": hops,
            }
        )

    traced_paths.sort(key=lambda p: p["total_latency_seconds"])
    if traced_paths:
        for i, p in enumerate(traced_paths):
            p["is_fastest_chain"] = i == 0

    nodes_payload = []
    for node_id in sorted(sub_nodes):
        meta = graph.nodes[node_id]
        nodes_payload.append(
            {
                "account_id": node_id,
                "holder": meta.get("holder", node_id),
                "bank": meta.get("bank", "Unknown"),
                "role": meta.get("role", "intermediate"),
            }
        )

    passthrough_nodes = _evaluate_passthrough_nodes(graph, sub_nodes)

    return {
        "source_account": src,
        "target_account": target_account.strip().upper()
        if target_account and target_account.strip()
        else None,
        "max_hops": bounded_hops,
        "path_count": len(traced_paths),
        "paths": traced_paths,
        "passthrough_nodes": passthrough_nodes,
        "graph_nodes": nodes_payload,
        "graph_edges": list(sub_edges_map.values()),
    }