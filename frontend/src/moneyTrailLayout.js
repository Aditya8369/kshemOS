export const SEED_TRAIL_ACCOUNTS = {
    "ACC-1001": { holder: "Victim Origin A", bank: "SBI", role: "victim_source" },
    "ACC-1002": { holder: "R. Verma Enterprises", bank: "ICICI", role: "mule_layer_1" },
    "ACC-1004": { holder: "K. Nair Traders", bank: "HDFC", role: "mule_layer_2" },
    "ACC-1006": { holder: "V. Singh Logistics", bank: "Axis", role: "mule_layer_3" },
    "ACC-1007": { holder: "M. Das Retail", bank: "Kotak", role: "mule_layer_3" },
    "ACC-1008": { holder: "Victim Origin B", bank: "PNB", role: "victim_source" },
    "ACC-1009": { holder: "Apex Digital Hub", bank: "Yes Bank", role: "mule_layer_1" },
    "ACC-1011": { holder: "S. Kulkarni Infra", bank: "IndusInd", role: "mule_layer_2" },
    "ACC-1010": { holder: "Offshore Exchange Exit", bank: "VASP-IN", role: "cashout_sink" },
};

export const SEED_TRAIL_EDGES = [
    { tx_id: "TX-9001", source: "ACC-1001", target: "ACC-1002", amount: 245000, latency_seconds: 140, channel: "IMPS" },
    { tx_id: "TX-9002", source: "ACC-1002", target: "ACC-1004", amount: 240000, latency_seconds: 95, channel: "IMPS" },
    { tx_id: "TX-9003", source: "ACC-1004", target: "ACC-1006", amount: 180000, latency_seconds: 180, channel: "RTGS" },
    { tx_id: "TX-9004", source: "ACC-1004", target: "ACC-1007", amount: 58000, latency_seconds: 210, channel: "UPI" },
    { tx_id: "TX-9005", source: "ACC-1006", target: "ACC-1010", amount: 175000, latency_seconds: 320, channel: "CRYPTO_P2P" },
    { tx_id: "TX-9006", source: "ACC-1007", target: "ACC-1010", amount: 55000, latency_seconds: 410, channel: "ATM_CASHOUT" },
    { tx_id: "TX-9007", source: "ACC-1008", target: "ACC-1009", amount: 490000, latency_seconds: 75, channel: "IMPS" },
    { tx_id: "TX-9008", source: "ACC-1009", target: "ACC-1011", amount: 485000, latency_seconds: 110, channel: "NEFT" },
    { tx_id: "TX-9009", source: "ACC-1011", target: "ACC-1010", amount: 470000, latency_seconds: 260, channel: "CRYPTO_P2P" },
    { tx_id: "TX-9010", source: "ACC-1002", target: "ACC-1009", amount: 4500, latency_seconds: 600, channel: "UPI" },
];

export function traceMoneyTrailLocally(sourceAccount, targetAccount = "", maxHops = 5) {
    const src = String(sourceAccount || "").trim().toUpperCase();
    const dst = String(targetAccount || "").trim().toUpperCase();

    if (!SEED_TRAIL_ACCOUNTS[src]) {
        throw new Error(`Unknown source account: ${src}`);
    }
    if (dst && !SEED_TRAIL_ACCOUNTS[dst]) {
        throw new Error(`Unknown target account: ${dst}`);
    }

    const adj = new Map();
    for (const edge of SEED_TRAIL_EDGES) {
        if (!adj.has(edge.source)) adj.set(edge.source, []);
        adj.get(edge.source).push(edge);
    }

    const foundChains = [];

    function dfs(currentNode, visited, edgeChain) {
        if (edgeChain.length > maxHops) return;

        const outgoing = adj.get(currentNode) || [];
        const isTargetMatch = dst && currentNode === dst && edgeChain.length > 0;
        const isNaturalSink = !dst && outgoing.length === 0 && edgeChain.length > 0;

        if (isTargetMatch || isNaturalSink) {
            foundChains.push([...edgeChain]);
            if (isTargetMatch) return;
        }

        for (const edge of outgoing) {
            if (!visited.has(edge.target)) {
                visited.add(edge.target);
                edgeChain.push(edge);
                dfs(edge.target, visited, edgeChain);
                edgeChain.pop();
                visited.delete(edge.target);
            }
        }
    }

    dfs(src, new Set([src]), []);

    if (dst && foundChains.length === 0) {
        throw new Error(`No directed fund trail from ${src} to ${dst}`);
    }

    const subNodeIds = new Set([src]);
    const subEdgesMap = new Map();

    const tracedPaths = foundChains.slice(0, 12).map((chain) => {
        const nodes = [chain[0].source, ...chain.map((e) => e.target)];
        let totalLatency = 0;
        let minAmount = Infinity;

        const hops = chain.map((e) => {
            subNodeIds.add(e.source);
            subNodeIds.add(e.target);
            subEdgesMap.set(e.tx_id, e);
            totalLatency += e.latency_seconds;
            minAmount = Math.min(minAmount, e.amount);
            return {
                tx_id: e.tx_id,
                from_account: e.source,
                to_account: e.target,
                amount: e.amount,
                latency_seconds: e.latency_seconds,
                channel: e.channel,
            };
        });

        return {
            nodes,
            hop_count: hops.length,
            total_latency_seconds: totalLatency,
            bottleneck_amount: Number.isFinite(minAmount) ? minAmount : 0,
            hops,
        };
    });

    tracedPaths.sort((a, b) => a.total_latency_seconds - b.total_latency_seconds);
    const formattedPaths = tracedPaths.map((p, idx) => ({
        path_id: `PATH-${String(idx + 1).padStart(2, "0")}`,
        is_fastest_chain: idx === 0,
        ...p,
    }));

    const passthroughNodes = [];
    for (const nodeId of [...subNodeIds].sort()) {
        const inEdges = SEED_TRAIL_EDGES.filter((e) => e.target === nodeId);
        const outEdges = SEED_TRAIL_EDGES.filter((e) => e.source === nodeId);
        if (inEdges.length === 0 || outEdges.length === 0) continue;

        const totalIn = inEdges.reduce((sum, e) => sum + e.amount, 0);
        const totalOut = outEdges.reduce((sum, e) => sum + e.amount, 0);
        const ratio = totalIn > 0 ? Number((totalOut / totalIn).toFixed(3)) : 0;
        const avgLatency = Number(
            (
                outEdges.reduce((sum, e) => sum + e.latency_seconds, 0) /
                outEdges.length
            ).toFixed(1)
        );
        const velocityScore = Math.min(
            100,
            Math.round(ratio * 55 + Math.max(0, ((600 - avgLatency) / 600) * 45))
        );

        const meta = SEED_TRAIL_ACCOUNTS[nodeId];
        passthroughNodes.push({
            account_id: nodeId,
            holder: meta.holder,
            bank: meta.bank,
            role: meta.role,
            total_inflow: totalIn,
            total_outflow: totalOut,
            pass_through_ratio: ratio,
            avg_exit_latency_sec: avgLatency,
            velocity_score: velocityScore,
            rapid_passthrough: ratio >= 0.85 && avgLatency <= 360,
        });
    }

    passthroughNodes.sort((a, b) => b.velocity_score - a.velocity_score);

    const graphNodes = [...subNodeIds].sort().map((id) => ({
        account_id: id,
        ...SEED_TRAIL_ACCOUNTS[id],
    }));

    return {
        source_account: src,
        target_account: dst || null,
        max_hops: maxHops,
        path_count: formattedPaths.length,
        paths: formattedPaths,
        passthrough_nodes: passthroughNodes,
        graph_nodes: graphNodes,
        graph_edges: [...subEdgesMap.values()],
    };
}

export function computeLayeredGraphLayout(graphNodes, graphEdges, sourceAccount) {
    const depthMap = new Map();
    depthMap.set(sourceAccount, 0);

    for (let i = 0; i < graphNodes.length; i += 1) {
        for (const edge of graphEdges) {
            if (depthMap.has(edge.source)) {
                const nextDepth = depthMap.get(edge.source) + 1;
                const currentDepth = depthMap.get(edge.target);
                if (currentDepth === undefined || nextDepth < currentDepth) {
                    depthMap.set(edge.target, nextDepth);
                }
            }
        }
    }

    const columns = new Map();
    for (const node of graphNodes) {
        const col = depthMap.get(node.account_id) ?? 0;
        if (!columns.has(col)) columns.set(col, []);
        columns.get(col).push(node);
    }

    const colSpacing = 220;
    const rowSpacing = 120;
    const positionedNodes = [];

    for (const [colIndex, nodesInCol] of [...columns.entries()].sort(
        (a, b) => a[0] - b[0]
    )) {
        nodesInCol.forEach((node, rowIndex) => {
            positionedNodes.push({
                ...node,
                x: 90 + colIndex * colSpacing,
                y: 80 + rowIndex * rowSpacing,
                layer: colIndex,
            });
        });
    }

    const maxLayer = Math.max(0, ...positionedNodes.map((n) => n.layer));
    const maxRows = Math.max(
        1,
        ...[...columns.values()].map((list) => list.length)
    );

    return {
        nodes: positionedNodes,
        width: Math.max(760, (maxLayer + 1) * colSpacing + 140),
        height: Math.max(300, maxRows * rowSpacing + 100),
    };
}