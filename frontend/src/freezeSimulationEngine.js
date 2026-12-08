export const SIMULATOR_ACCOUNTS = {
    "ACC-1001": { holder: "Victim Origin A", bank: "SBI", tier: "origin" },
    "ACC-1008": { holder: "Victim Origin B", bank: "PNB", tier: "origin" },
    "ACC-1002": { holder: "R. Verma Enterprises", bank: "ICICI", tier: "mule_1" },
    "ACC-1009": { holder: "Apex Digital Hub", bank: "Yes Bank", tier: "mule_1" },
    "ACC-1004": { holder: "K. Nair Traders", bank: "HDFC", tier: "mule_2" },
    "ACC-1011": { holder: "S. Kulkarni Infra", bank: "IndusInd", tier: "mule_2" },
    "ACC-1006": { holder: "V. Singh Logistics", bank: "Axis", tier: "mule_3" },
    "ACC-1007": { holder: "M. Das Retail", bank: "Kotak", tier: "mule_3" },
    "ACC-1010": { holder: "Offshore Exchange Exit", bank: "VASP-IN", tier: "sink" },
    "ACC-1012": { holder: "Cross-Border Hawala Sink", bank: "VASP-AE", tier: "sink" },
};

export const SIMULATOR_FLOW_EDGES = [
    { tx_id: "TX-9001", source: "ACC-1001", target: "ACC-1002", capacity: 245000, rail: "IMPS" },
    { tx_id: "TX-9002", source: "ACC-1002", target: "ACC-1004", capacity: 240000, rail: "IMPS" },
    { tx_id: "TX-9003", source: "ACC-1004", target: "ACC-1006", capacity: 180000, rail: "RTGS" },
    { tx_id: "TX-9004", source: "ACC-1004", target: "ACC-1007", capacity: 58000, rail: "UPI" },
    { tx_id: "TX-9005", source: "ACC-1006", target: "ACC-1010", capacity: 175000, rail: "CRYPTO_P2P" },
    { tx_id: "TX-9006", source: "ACC-1007", target: "ACC-1010", capacity: 55000, rail: "ATM_CASHOUT" },
    { tx_id: "TX-9007", source: "ACC-1008", target: "ACC-1009", capacity: 490000, rail: "IMPS" },
    { tx_id: "TX-9008", source: "ACC-1009", target: "ACC-1011", capacity: 485000, rail: "NEFT" },
    { tx_id: "TX-9009", source: "ACC-1011", target: "ACC-1010", capacity: 310000, rail: "CRYPTO_P2P" },
    { tx_id: "TX-9010", source: "ACC-1002", target: "ACC-1009", capacity: 65000, rail: "UPI" },
    { tx_id: "TX-9011", source: "ACC-1011", target: "ACC-1012", capacity: 170000, rail: "WIRE" },
    { tx_id: "TX-9012", source: "ACC-1007", target: "ACC-1012", capacity: 40000, rail: "UPI" },
];

function computeMaxFlowAndPaths(excludedSet) {
    const origins = Object.entries(SIMULATOR_ACCOUNTS)
        .filter(([id, meta]) => meta.tier === "origin" && !excludedSet.has(id))
        .map(([id]) => id);
    const sinks = Object.entries(SIMULATOR_ACCOUNTS)
        .filter(([id, meta]) => meta.tier === "sink" && !excludedSet.has(id))
        .map(([id]) => id);

    const activeEdges = SIMULATOR_FLOW_EDGES.filter(
        (e) => !excludedSet.has(e.source) && !excludedSet.has(e.target)
    );

    const adj = new Map();
    for (const e of activeEdges) {
        if (!adj.has(e.source)) adj.set(e.source, []);
        adj.get(e.source).push(e);
    }

    const sinkSet = new Set(sinks);
    const exitPaths = [];

    function dfs(curr, originId, visited, pathNodes, minCap) {
        if (pathNodes.length > 7) return;
        if (sinkSet.has(curr) && pathNodes.length > 1) {
            exitPaths.push({
                origin: originId,
                sink: curr,
                nodes: [...pathNodes],
                hop_count: pathNodes.length - 1,
                bottleneck_inr: minCap,
            });
            return;
        }
        for (const edge of adj.get(curr) || []) {
            if (!visited.has(edge.target)) {
                visited.add(edge.target);
                pathNodes.push(edge.target);
                dfs(
                    edge.target,
                    originId,
                    visited,
                    pathNodes,
                    Math.min(minCap, edge.capacity)
                );
                pathNodes.pop();
                visited.delete(edge.target);
            }
        }
    }

    for (const o of origins) {
        dfs(o, o, new Set([o]), [o], Infinity);
    }

    exitPaths.sort((a, b) => b.bottleneck_inr - a.bottleneck_inr);

    if (origins.length === 0 || sinks.length === 0 || exitPaths.length === 0) {
        return { activeExitPaths: [], maxCashoutFlow: 0 };
    }

    const SUPER_SRC = "__SUPER_SRC__";
    const SUPER_SNK = "__SUPER_SNK__";
    const residual = new Map();

    const addCap = (u, v, cap) => {
        if (!residual.has(u)) residual.set(u, new Map());
        if (!residual.has(v)) residual.set(v, new Map());
        residual.get(u).set(v, (residual.get(u).get(v) || 0) + cap);
        if (!residual.get(v).has(u)) residual.get(v).set(u, 0);
    };

    for (const o of origins) {
        const outCap = activeEdges
            .filter((e) => e.source === o)
            .reduce((s, e) => s + e.capacity, 0);
        addCap(SUPER_SRC, o, Math.max(1, outCap));
    }
    for (const s of sinks) {
        const inCap = activeEdges
            .filter((e) => e.target === s)
            .reduce((sum, e) => sum + e.capacity, 0);
        addCap(s, SUPER_SNK, Math.max(1, inCap));
    }
    for (const e of activeEdges) {
        addCap(e.source, e.target, e.capacity);
    }

    let totalFlow = 0;
    while (true) {
        const parent = new Map();
        const queue = [SUPER_SRC];
        parent.set(SUPER_SRC, null);

        while (queue.length > 0 && !parent.has(SUPER_SNK)) {
            const u = queue.shift();
            const neighbors = residual.get(u) || new Map();
            for (const [v, cap] of neighbors.entries()) {
                if (!parent.has(v) && cap > 0) {
                    parent.set(v, u);
                    queue.push(v);
                }
            }
        }

        if (!parent.has(SUPER_SNK)) break;

        let pathFlow = Infinity;
        let curr = SUPER_SNK;
        while (curr !== SUPER_SRC) {
            const prev = parent.get(curr);
            pathFlow = Math.min(pathFlow, residual.get(prev).get(curr));
            curr = prev;
        }

        curr = SUPER_SNK;
        while (curr !== SUPER_SRC) {
            const prev = parent.get(curr);
            residual.get(prev).set(curr, residual.get(prev).get(curr) - pathFlow);
            residual.get(curr).set(prev, residual.get(curr).get(prev) + pathFlow);
            curr = prev;
        }
        totalFlow += pathFlow;
    }

    return {
        activeExitPaths: exitPaths,
        maxCashoutFlow: Math.round(totalFlow),
    };
}

export function simulateFreezeLocally(frozenAccounts = []) {
    const validFrozen = new Set(
        (frozenAccounts || [])
            .map((a) => String(a || "").trim().toUpperCase())
            .filter((a) => a in SIMULATOR_ACCOUNTS)
    );

    const baseline = computeMaxFlowAndPaths(new Set());
    const post = computeMaxFlowAndPaths(validFrozen);

    const blockedVolume = Math.max(
        0,
        baseline.maxCashoutFlow - post.maxCashoutFlow
    );
    const disruptionPct =
        baseline.maxCashoutFlow > 0
            ? Number(((blockedVolume / baseline.maxCashoutFlow) * 100).toFixed(1))
            : 0;

    const cutCandidates = [];
    for (const [accId, meta] of Object.entries(SIMULATOR_ACCOUNTS)) {
        if (validFrozen.has(accId) || meta.tier === "origin" || meta.tier === "sink") {
            continue;
        }
        const nextSet = new Set(validFrozen);
        nextSet.add(accId);
        const hypothetical = computeMaxFlowAndPaths(nextSet);
        const reduction = Math.max(
            0,
            post.maxCashoutFlow - hypothetical.maxCashoutFlow
        );
        if (reduction > 0) {
            cutCandidates.push({
                account_id: accId,
                holder: meta.holder,
                bank: meta.bank,
                flow_reduction_inr: reduction,
            });
        }
    }
    cutCandidates.sort((a, b) => b.flow_reduction_inr - a.flow_reduction_inr);

    const nodes = Object.entries(SIMULATOR_ACCOUNTS).map(([accId, meta]) => ({
        account_id: accId,
        holder: meta.holder,
        bank: meta.bank,
        tier: meta.tier,
        is_frozen: validFrozen.has(accId),
    }));

    const edges = SIMULATOR_FLOW_EDGES.map((edge) => ({
        ...edge,
        is_severed: validFrozen.has(edge.source) || validFrozen.has(edge.target),
    }));

    return {
        frozen_accounts: [...validFrozen].sort(),
        baseline_cashout_flow_inr: baseline.maxCashoutFlow,
        remaining_cashout_flow_inr: post.maxCashoutFlow,
        blocked_volume_inr: blockedVolume,
        disruption_pct: disruptionPct,
        baseline_path_count: baseline.activeExitPaths.length,
        remaining_path_count: post.activeExitPaths.length,
        remaining_exit_paths: post.activeExitPaths,
        recommended_cut_targets: cutCandidates.slice(0, 4),
        nodes,
        edges,
    };
}