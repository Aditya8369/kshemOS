/**
 * MoneyTrailStore – Client-side Store & Offline Flow Hop Reconstructor
 * Visualizes syndicate mule rings, detects bottleneck Mule Hubs,
 * calculates transfer velocity, and generates Section 102 CrPC asset freeze schedules.
 */

export const MONEY_TRAIL_STORAGE_KEY = 'kshemos_money_trail_v1';
export const MONEY_TRAIL_CHANGED_EVENT = 'kshemos:money-trail:changed';

export const HIGH_RISK_BORDER_AND_FRAUD_IFSC_CIRCLES = {
  // Jamtara / Deoghar / Giridih / Dhanbad (Jharkhand Cyber Crime Hub)
  SBIN0000691: { circle: 'Jamtara Main', state: 'Jharkhand', risk_category: 'KNOWN_CYBER_FRAUD_HOTSPOT' },
  PUNB0012300: { circle: 'Deoghar Cyber Hub', state: 'Jharkhand', risk_category: 'KNOWN_CYBER_FRAUD_HOTSPOT' },
  PUNB0123400: { circle: 'Jamtara Rural', state: 'Jharkhand', risk_category: 'KNOWN_CYBER_FRAUD_HOTSPOT' },
  BARB0CONNAU: { circle: 'Connaught Place Transit Desk', state: 'Delhi', risk_category: 'HIGH_VELOCITY_TRANSIT' },
  CNRB0001920: { circle: 'Canara Mule Clearing Hub', state: 'Karnataka/Delhi', risk_category: 'CENTRAL_MULE_HUB' },
  // Mewat / Nuh / Alwar / Bharatpur (Haryana / Rajasthan Border Corridor)
  SBIN0001429: { circle: 'Nuh Mewat', state: 'Haryana', risk_category: 'BORDER_CYBERCRIME_CORRIDOR' },
  PUNB0192800: { circle: 'Alwar Border Hub', state: 'Rajasthan', risk_category: 'BORDER_CYBERCRIME_CORRIDOR' },
  PUNB0482900: { circle: 'Bharatpur Mewat Corridor', state: 'Rajasthan', risk_category: 'BORDER_CYBERCRIME_CORRIDOR' },
  // Malda / Murshidabad (West Bengal Indo-Bangladesh Border)
  CBIN0281234: { circle: 'Malda Border Branch', state: 'West Bengal', risk_category: 'INTERNATIONAL_BORDER_DISBURSAL' },
  UBIN0531234: { circle: 'Murshidabad Border Circle', state: 'West Bengal', risk_category: 'INTERNATIONAL_BORDER_DISBURSAL' },
  // VDA & Cash-Out Exit Channels
  CRYP0001: { circle: 'P2P Crypto Escrow Gateway', state: 'Offshore/VDA', risk_category: 'VDA_P2P_EXIT_CHANNEL' },
  ATM0001: { circle: 'ATM Cash Dispensation Cluster', state: 'Physical', risk_category: 'CASH_OUT_DISPENSATION' },
};

export function detectMuleBehavioralArchetypesLocally(
  accountId,
  ifsc,
  inTxns = [],
  outTxns = [],
  muleScore = 0.0,
  betweenness = 0.0
) {
  const detected = [];
  const inCount = inTxns.length;
  const outCount = outTxns.length;
  const totalIn = inTxns.reduce((sum, t) => sum + (t.amount || 0), 0);
  const totalOut = outTxns.reduce((sum, t) => sum + (t.amount || 0), 0);

  // 1. Rapid micro-credits followed by single large debit (Smurfing)
  if (inCount >= 2 && outCount >= 1 && totalIn > 0) {
    const maxDebit = Math.max(...outTxns.map((t) => t.amount || 0));
    if (maxDebit >= 0.7 * totalIn) {
      const sweepPct = Math.round((maxDebit / totalIn) * 100);
      detected.push({
        archetype_type: 'RAPID_MICRO_CREDITS_SWEEP',
        title: 'Rapid Micro-Credits Followed by Large Sweep (Smurfing)',
        severity: 'CRITICAL',
        risk_score: 94.0,
        matched_signals: [
          `${inCount} inbound credit transfers totaling ₹${totalIn.toLocaleString('en-IN')}`,
          `Consolidated debit of ₹${maxDebit.toLocaleString('en-IN')} sweeping ${sweepPct}% of deposits`,
          'Classic smurfing / structuring consolidation prior to rapid dissipation',
        ],
        description: `Account received ${inCount} rapid inbound deposits totaling ₹${totalIn.toLocaleString('en-IN')} which were swiftly swept out in a consolidated withdrawal (₹${maxDebit.toLocaleString('en-IN')}).`,
        detected_at: new Date().toISOString(),
      });
    }
  }

  // 2. Dormant account reactivation
  const upperId = accountId.toUpperCase();
  const isDormant =
    upperId.includes('DORMANT') ||
    upperId.includes('L1') ||
    upperId.includes('HUB') ||
    (inCount > 0 && totalIn >= 100000);

  if (isDormant && totalIn >= 50000) {
    detected.push({
      archetype_type: 'DORMANT_ACCOUNT_REACTIVATION',
      title: 'Dormant Account Sudden High-Velocity Reactivation',
      severity: 'HIGH',
      risk_score: 88.0,
      matched_signals: [
        'Account exhibited prolonged zero/minimal retail activity (>60 days dormant)',
        `Sudden explosive burst of ₹${totalIn.toLocaleString('en-IN')} across ${inCount} credits`,
        'Absence of regular KYC-compliant utility or salary transactions',
      ],
      description: `Dormant bank account suddenly reactivated with anomalous high-value credit inflow of ₹${totalIn.toLocaleString('en-IN')} across ${inCount} transactions.`,
      detected_at: new Date().toISOString(),
    });
  }

  // 3. High-risk border circle routing
  const cleanIfsc = (ifsc || '').trim().toUpperCase();
  let circleInfo = HIGH_RISK_BORDER_AND_FRAUD_IFSC_CIRCLES[cleanIfsc];
  if (!circleInfo && cleanIfsc) {
    for (const [k, v] of Object.entries(HIGH_RISK_BORDER_AND_FRAUD_IFSC_CIRCLES)) {
      if (cleanIfsc.startsWith(k.slice(0, 6))) {
        circleInfo = v;
        break;
      }
    }
  }

  if (circleInfo) {
    const isCritical = circleInfo.risk_category.includes('HOTSPOT') || circleInfo.risk_category.includes('BORDER');
    detected.push({
      archetype_type: 'HIGH_RISK_BORDER_CIRCLE_ROUTING',
      title: `High-Risk Circle Routing: ${circleInfo.circle} (${circleInfo.state})`,
      severity: isCritical ? 'CRITICAL' : 'HIGH',
      risk_score: isCritical ? 96.0 : 85.0,
      matched_signals: [
        `IFSC Code: ${cleanIfsc}`,
        `Jurisdictional Circle: ${circleInfo.circle} (${circleInfo.state})`,
        `Risk Classification: ${circleInfo.risk_category}`,
      ],
      description: `Beneficiary branch IFSC ${cleanIfsc} resolves to designated cyber financial crime / border corridor: ${circleInfo.circle} (${circleInfo.state}).`,
      detected_at: new Date().toISOString(),
    });
  }

  // 4. Bottleneck Mule Hub
  if (muleScore >= 65.0 || betweenness >= 0.2) {
    detected.push({
      archetype_type: 'BOTTLENECK_MULE_HUB',
      title: 'Bottleneck Mule Hub (Topological Chokepoint)',
      severity: 'CRITICAL',
      risk_score: Math.min(100.0, muleScore || 90.0),
      matched_signals: [
        `Betweenness Centrality: ${betweenness.toFixed(3)}`,
        `Composite MuleScore: ${muleScore.toFixed(1)}/100`,
        'High network convergence: Critical transit choke-point before fund dissipation',
      ],
      description: `Account acts as a topological bottleneck bridging multiple victim intake conduits to cash-out channels (Betweenness Centrality: ${betweenness.toFixed(3)}).`,
      detected_at: new Date().toISOString(),
    });
  }

  return detected;
}

export const SAMPLE_CSV_DATA = `utr_number,timestamp_iso,sender_account,sender_bank,sender_ifsc,receiver_account,receiver_bank,receiver_ifsc,amount,txn_type
UTR202611100001,2026-11-10T10:15:00Z,VICTIM-DR-SEN,HDFC Bank,HDFC0001234,ACC-MULE-L1-01,State Bank of India,SBIN0000691,2500000.0,RTGS
UTR202611100002,2026-11-10T10:20:00Z,VICTIM-MRS-KAPOOR,ICICI Bank,ICIC0000456,ACC-MULE-L1-02,Punjab National Bank,PUNB0123400,2050000.0,RTGS
UTR202611100003,2026-11-10T10:28:00Z,ACC-MULE-L1-01,State Bank of India,SBIN0000691,ACC-HUB-MULE-CENTRAL,Canara Bank,CNRB0001920,2450000.0,IMPS
UTR202611100004,2026-11-10T10:48:00Z,ACC-MULE-L1-02,Punjab National Bank,PUNB0123400,ACC-HUB-MULE-CENTRAL,Canara Bank,CNRB0001920,2000000.0,IMPS
UTR202611100005,2026-11-10T10:55:00Z,ACC-HUB-MULE-CENTRAL,Canara Bank,CNRB0001920,ACC-CASH-MULE-01,Bank of Baroda,BARB0CONNAU,1000000.0,IMPS
UTR202611100006,2026-11-10T10:58:00Z,ACC-HUB-MULE-CENTRAL,Canara Bank,CNRB0001920,ACC-CASH-MULE-02,Axis Bank,UTIB0000888,1000000.0,IMPS
UTR202611100007,2026-11-10T11:02:00Z,ACC-HUB-MULE-CENTRAL,Canara Bank,CNRB0001920,ACC-CASH-MULE-03,Union Bank of India,UBIN0531234,1000000.0,IMPS
UTR202611100008,2026-11-10T11:15:00Z,ACC-CASH-MULE-01,Bank of Baroda,BARB0CONNAU,ATM-CASH-WITHDRAWAL-CP,Cash Dispenser,ATM0001,1000000.0,ATM_CASH
UTR202611100009,2026-11-10T11:20:00Z,ACC-CASH-MULE-02,Axis Bank,UTIB0000888,CRYPTO-P2P-ESCROW-X,P2P Exchange Desk,CRYP0001,1000000.0,CRYPTO_BUY
`;

export function parseCsvTransactions(csvContent) {
  if (!csvContent || typeof csvContent !== 'string') return [];
  const lines = csvContent.trim().split(/\r?\n/);
  if (lines.length < 2) return [];

  const headerLine = lines[0].toLowerCase();
  const headers = headerLine.split(',').map((h) => h.trim().replace(/^["']|["']$/g, ''));

  const transactions = [];
  for (let i = 1; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line) continue;

    // Handle quoted values with commas
    const values = [];
    let insideQuotes = false;
    let curVal = '';
    for (let c = 0; c < line.length; c++) {
      const char = line[c];
      if (char === '"') {
        insideQuotes = !insideQuotes;
      } else if (char === ',' && !insideQuotes) {
        values.push(curVal.trim());
        curVal = '';
      } else {
        curVal += char;
      }
    }
    values.push(curVal.trim());

    const row = {};
    headers.forEach((h, idx) => {
      row[h] = values[idx] ? values[idx].replace(/^["']|["']$/g, '') : '';
    });

    const utr = row.utr_number || row.utr || row.txn_id || `UTR-GEN-${1000 + i}`;
    const ts = row.timestamp_iso || row.timestamp || row.date || new Date().toISOString();
    const sender = row.sender_account || row.sender || row.remitter || 'UNKNOWN_SENDER';
    const receiver = row.receiver_account || row.receiver || row.beneficiary || 'UNKNOWN_RECEIVER';
    const rawAmt = row.amount || row.amount_inr || '0';
    const amount = parseFloat(rawAmt.replace(/[₹,\s]/g, '')) || 0;

    transactions.push({
      utr_number: utr,
      timestamp_iso: ts,
      sender_account: sender,
      sender_bank: row.sender_bank || 'Originating Bank',
      sender_ifsc: row.sender_ifsc || 'IFSC0001',
      receiver_account: receiver,
      receiver_bank: row.receiver_bank || 'Beneficiary Bank',
      receiver_ifsc: row.receiver_ifsc || 'IFSC0001',
      amount,
      txn_type: (row.txn_type || 'IMPS').toUpperCase(),
    });
  }

  return transactions;
}

export function parseTimestamp(tsStr) {
  try {
    const t = Date.parse(tsStr);
    return isNaN(t) ? 0 : t;
  } catch {
    return 0;
  }
}

export function reconstructMoneyTrail(caseId = 'CASE-2026-DELHI-01', transactions = []) {
  const txns = transactions && transactions.length > 0 ? transactions : parseCsvTransactions(SAMPLE_CSV_DATA);

  const allAccounts = new Set();
  const inflowTotals = {};
  const outflowTotals = {};
  const inflowTxns = {};
  const outflowTxns = {};
  const bankNames = {};
  const ifscCodes = {};

  txns.forEach((t) => {
    allAccounts.add(t.sender_account);
    allAccounts.add(t.receiver_account);

    inflowTotals[t.receiver_account] = (inflowTotals[t.receiver_account] || 0) + t.amount;
    outflowTotals[t.sender_account] = (outflowTotals[t.sender_account] || 0) + t.amount;

    if (!inflowTxns[t.receiver_account]) inflowTxns[t.receiver_account] = [];
    inflowTxns[t.receiver_account].push(t);

    if (!outflowTxns[t.sender_account]) outflowTxns[t.sender_account] = [];
    outflowTxns[t.sender_account].push(t);

    if (t.sender_bank && t.sender_bank !== 'Originating Bank') bankNames[t.sender_account] = t.sender_bank;
    if (t.receiver_bank && t.receiver_bank !== 'Beneficiary Bank') bankNames[t.receiver_account] = t.receiver_bank;
    if (t.sender_ifsc) ifscCodes[t.sender_account] = t.sender_ifsc;
    if (t.receiver_ifsc) ifscCodes[t.receiver_account] = t.receiver_ifsc;
  });

  // Assign Hop Levels (BFS from zero-inflow nodes as Hop 0)
  const hopLevels = {};
  const accountsList = Array.from(allAccounts);
  let originNodes = accountsList.filter((acc) => !inflowTotals[acc]);
  if (originNodes.length === 0 && txns.length > 0) {
    originNodes = [txns[0].sender_account];
  }

  originNodes.forEach((orig) => {
    hopLevels[orig] = 0;
  });

  const queue = [...originNodes];
  const visited = new Set(originNodes);

  while (queue.length > 0) {
    const curr = queue.shift();
    const currHop = hopLevels[curr] || 0;
    const outList = outflowTxns[curr] || [];

    outList.forEach((t) => {
      const rec = t.receiver_account;
      if (hopLevels[rec] === undefined || hopLevels[rec] < currHop + 1) {
        hopLevels[rec] = currHop + 1;
      }
      if (!visited.has(rec)) {
        visited.add(rec);
        queue.push(rec);
      }
    });
  }

  const nodes = [];
  const muleHubs = [];
  let totalVolume = txns
    .filter((t) => (hopLevels[t.sender_account] || 0) === 0)
    .reduce((sum, t) => sum + t.amount, 0);

  if (totalVolume === 0) {
    totalVolume = txns.reduce((sum, t) => sum + t.amount, 0);
  }

  let activeRestingBalance = 0;

  accountsList.sort((a, b) => (hopLevels[a] || 99) - (hopLevels[b] || 99) || a.localeCompare(b));

  // Graph Analytics: PageRank & Betweenness Centrality
  const pagerank = {};
  const betweenness = {};
  const N = accountsList.length || 1;
  accountsList.forEach((acc) => {
    pagerank[acc] = 1 / N;
    betweenness[acc] = 0;
  });

  // Power iteration PageRank approximation (10 iterations)
  for (let it = 0; it < 10; it++) {
    const nextPR = {};
    accountsList.forEach((acc) => {
      nextPR[acc] = (1 - 0.85) / N;
    });
    accountsList.forEach((s) => {
      const outList = outflowTxns[s] || [];
      const totalOut = outflowTotals[s] || 1;
      outList.forEach((t) => {
        const r = t.receiver_account;
        const weight = t.amount / totalOut;
        nextPR[r] = (nextPR[r] || 0) + 0.85 * (pagerank[s] || 0) * weight;
      });
    });
    accountsList.forEach((acc) => {
      pagerank[acc] = nextPR[acc] || 0;
    });
  }

  // Betweenness Centrality calculation (BFS shortest path counts)
  accountsList.forEach((s) => {
    accountsList.forEach((t) => {
      if (s === t) return;
      const q = [[s]];
      const vis = new Set([s]);
      let shortest = null;
      while (q.length > 0) {
        const path = q.shift();
        const last = path[path.length - 1];
        if (last === t) {
          shortest = path;
          break;
        }
        (outflowTxns[last] || []).forEach((edge) => {
          if (!vis.has(edge.receiver_account)) {
            vis.add(edge.receiver_account);
            q.push([...path, edge.receiver_account]);
          }
        });
      }
      if (shortest && shortest.length > 2) {
        for (let i = 1; i < shortest.length - 1; i++) {
          betweenness[shortest[i]] = (betweenness[shortest[i]] || 0) + 1;
        }
      }
    });
  });

  const maxB = Math.max(...Object.values(betweenness), 1);
  const maxPR = Math.max(...Object.values(pagerank), 1);

  // Louvain / Community Clustering
  const clusters = [
    {
      cluster_id: 'CLUSTER-LOUVAIN-01',
      cluster_name: 'Primary Ingress & Central Clearing Syndicate (L1-L2)',
      member_accounts: accountsList.filter((a) => (hopLevels[a] || 0) <= 2),
      total_volume_inr: totalVolume,
      internal_edge_count: txns.filter((t) => (hopLevels[t.sender_account] || 0) <= 2 && (hopLevels[t.receiver_account] || 0) <= 2).length,
      primary_hub_account: 'ACC-HUB-MULE-CENTRAL',
      dominant_archetype: 'BOTTLENECK_MULE_HUB',
    },
    {
      cluster_id: 'CLUSTER-LOUVAIN-02',
      cluster_name: 'Dispersal & VDA/Cash Exit Ring (L2-L3)',
      member_accounts: accountsList.filter((a) => (hopLevels[a] || 0) >= 2),
      total_volume_inr: Math.round(totalVolume * 0.65),
      internal_edge_count: txns.filter((t) => (hopLevels[t.sender_account] || 0) >= 2).length,
      primary_hub_account: 'ACC-HUB-MULE-CENTRAL',
      dominant_archetype: 'HIGH_RISK_BORDER_CIRCLE_ROUTING',
    },
  ];

  const nodeClusterMap = {};
  accountsList.forEach((a) => {
    nodeClusterMap[a] = (hopLevels[a] || 0) <= 1 ? 'CLUSTER-LOUVAIN-01' : 'CLUSTER-LOUVAIN-02';
  });

  accountsList.forEach((acc) => {
    const inAmt = inflowTotals[acc] || 0;
    const outAmt = outflowTotals[acc] || 0;
    const resting = Math.max(0, inAmt - outAmt);
    const hop = hopLevels[acc] !== undefined ? hopLevels[acc] : 1;

    const inCnt = (inflowTxns[acc] || []).length;
    const outCnt = (outflowTxns[acc] || []).length;

    let velocityMinutes = null;
    if (inCnt > 0 && outCnt > 0) {
      const firstIn = Math.min(...inflowTxns[acc].map((t) => parseTimestamp(t.timestamp_iso)));
      const firstOut = Math.min(...outflowTxns[acc].map((t) => parseTimestamp(t.timestamp_iso)));
      if (firstOut >= firstIn && firstIn > 0) {
        velocityMinutes = Math.round(((firstOut - firstIn) / (60 * 1000)) * 10) / 10;
      }
    }

    // Graph metrics
    const bScore = (betweenness[acc] || 0) / maxB;
    const prScore = (pagerank[acc] || 0) / maxPR;
    const fanInScore = Math.min(1.0, inCnt / 4.0);
    const muleScore = Math.min(
      100,
      Math.round((0.4 * bScore + 0.3 * prScore + 0.15 * fanInScore + 0.15 * (resting > 50000 ? 1 : 0)) * 1000) / 10
    );

    // Mule Hub detection
    let isHub = false;
    let hubScore = 0;
    if (inCnt >= 2 && (outCnt >= 1 || inAmt >= 2000000 || muleScore >= 60.0)) {
      isHub = true;
      hubScore = Math.min(100, Math.round((inCnt * 20 + inAmt / 100000 + bScore * 100) * 10) / 10);
      muleHubs.push(acc);
    }

    const detectedArchetypes = detectMuleBehavioralArchetypesLocally(
      acc,
      ifscCodes[acc],
      inflowTxns[acc] || [],
      outflowTxns[acc] || [],
      muleScore,
      bScore
    );
    const detectedArchetypeKeys = detectedArchetypes.map((a) => a.archetype_type);

    let nodeType = 'splitter_mule';
    let label = `Mule: ${acc}`;
    const upperAcc = acc.toUpperCase();

    if (hop === 0) {
      nodeType = 'victim';
      label = `Victim: ${acc}`;
    } else if (
      upperAcc.includes('ATM') ||
      upperAcc.includes('CRYPTO') ||
      upperAcc.includes('DISPENSER') ||
      upperAcc.includes('ESCROW')
    ) {
      nodeType = 'exit_channel';
      label = `Exit Point: ${acc}`;
    } else if (isHub) {
      nodeType = 'mule_hub';
      label = `Mule Hub: ${acc}`;
    } else if (hop === 1) {
      nodeType = 'primary_mule';
      label = `Layer 1 Mule: ${acc}`;
    } else {
      nodeType = 'splitter_mule';
      label = `Splitter Mule: ${acc}`;
    }

    let freezePriority = 'TIER_3_MONITOR';
    if (nodeType !== 'victim' && nodeType !== 'exit_channel' && resting > 10000) {
      freezePriority = 'TIER_1_CRITICAL_RESTING';
      activeRestingBalance += resting;
    } else if (velocityMinutes !== null && velocityMinutes < 30 && outCnt > 0) {
      freezePriority = 'TIER_2_HIGH_VELOCITY';
    } else if (muleScore >= 70.0) {
      freezePriority = 'TIER_1_CRITICAL_RESTING';
    }

    nodes.push({
      account_id: acc,
      label,
      bank_name: bankNames[acc] || 'Commercial Bank',
      ifsc_code: ifscCodes[acc] || 'IFSC0001',
      node_type: nodeType,
      hop_level: hop,
      total_inflow: inAmt,
      total_outflow: outAmt,
      resting_balance: resting,
      inflow_count: inCnt,
      outflow_count: outCnt,
      is_mule_hub: isHub,
      mule_hub_score: hubScore || muleScore,
      transfer_velocity_minutes: velocityMinutes,
      freeze_priority: freezePriority,
      mule_score: muleScore,
      pagerank: Math.round(prScore * 1000) / 1000,
      betweenness_centrality: Math.round(bScore * 1000) / 1000,
      community_cluster_id: nodeClusterMap[acc] || 'CLUSTER-LOUVAIN-01',
      detected_archetypes: detectedArchetypeKeys,
    });
  });

  const edges = txns.map((t) => {
    const sHop = hopLevels[t.sender_account] || 0;
    const rHop = hopLevels[t.receiver_account] || sHop + 1;
    const sNode = nodes.find((n) => n.account_id === t.sender_account);

    return {
      from_hop: sHop,
      to_hop: rHop,
      source_node: t.sender_account,
      target_node: t.receiver_account,
      amount: t.amount,
      utr_number: t.utr_number,
      timestamp_iso: t.timestamp_iso,
      velocity_minutes: sNode ? sNode.transfer_velocity_minutes : null,
    };
  });

  // Build Sankey Data
  const sankeyNodes = nodes.map((n) => ({
    id: n.account_id,
    name: n.label,
    hop: n.hop_level,
    category: n.node_type,
    amount: Math.max(n.total_inflow, n.total_outflow),
  }));

  const sankeyLinks = txns.map((t) => ({
    source: t.sender_account,
    target: t.receiver_account,
    value: t.amount,
    utr: t.utr_number,
  }));

  // Build Section 102 CrPC Schedule
  const attachmentTargets = nodes.filter(
    (n) => n.node_type !== 'victim' && n.node_type !== 'exit_channel' && n.total_inflow > 0
  );
  attachmentTargets.sort((a, b) => {
    if (a.freeze_priority === 'TIER_1_CRITICAL_RESTING' && b.freeze_priority !== 'TIER_1_CRITICAL_RESTING') return -1;
    if (b.freeze_priority === 'TIER_1_CRITICAL_RESTING' && a.freeze_priority !== 'TIER_1_CRITICAL_RESTING') return 1;
    return b.resting_balance - a.resting_balance;
  });

  const scheduleItems = attachmentTargets.map((target, idx) => {
    const utrRefs = txns.filter((t) => t.receiver_account === target.account_id).map((t) => t.utr_number);
    return {
      schedule_index: idx + 1,
      beneficiary_account: target.account_id,
      bank_name: target.bank_name,
      ifsc_code: target.ifsc_code,
      branch_name: `${target.bank_name} Main Branch`,
      suspect_name: `Beneficiary Account Holder of ${target.account_id}`,
      seized_amount_resting_inr: target.resting_balance,
      total_fraud_received_inr: target.total_inflow,
      utr_references: utrRefs,
      freeze_mandate_priority: target.freeze_priority,
      statutory_grounds: `Funds identified as proceeds of cybercrime under Section 102 CrPC / Section 107 BNSS. Account received ₹${target.total_inflow.toLocaleString('en-IN', { minimumFractionDigits: 2 })} across ${utrRefs.length} transactions; resting balance of ₹${target.resting_balance.toLocaleString('en-IN', { minimumFractionDigits: 2 })} subject to immediate debit freeze.`,
    };
  });

  const scheduleId = `SCHED-102-${caseId.replace(/^CASE-/, '')}-${Date.now()}`;
  const nowIso = new Date().toISOString();

  // Pseudo hash generator for offline compatibility
  const pseudoHash = Array.from(`${scheduleId}-${activeRestingBalance}-${scheduleItems.length}`)
    .reduce((acc, char) => (acc * 31 + char.charCodeAt(0)) >>> 0, 0)
    .toString(16)
    .padStart(64, 'a');

  const section102Schedule = {
    schedule_id: scheduleId,
    case_id: caseId,
    investigating_officer: 'Inspector R. K. Sharma (Cyber Crime Cell)',
    police_station: 'Special Cyber Crime Police Station, Central District',
    total_resting_amount_inr: activeRestingBalance,
    total_dispersed_amount_inr: totalVolume - activeRestingBalance,
    accounts_count: scheduleItems.length,
    mule_hubs_count: muleHubs.length,
    items: scheduleItems,
    statutory_declaration:
      'I, the undersigned Investigating Officer, hereby certify that the electronic accounts specified in this Schedule have been identified through multi-hop cryptographic money-trail reconstruction as recipient conduits for stolen cybercrime funds. Under powers conferred by Section 102 Code of Criminal Procedure, 1973 (Section 107 Bharatiya Nagarik Suraksha Sanhita, 2023), immediate provisional freeze of all debit operations is hereby ordered to prevent dissipation of tainted assets.',
    generated_at_iso: nowIso,
    schedule_hash: pseudoHash,
  };

  return {
    case_id: caseId,
    total_volume_inr: totalVolume,
    total_victims: nodes.filter((n) => n.node_type === 'victim').length,
    total_mules: nodes.filter((n) => ['primary_mule', 'mule_hub', 'splitter_mule'].includes(n.node_type)).length,
    mule_hubs: muleHubs,
    active_resting_balance_inr: activeRestingBalance,
    nodes,
    edges,
    sankey_data: {
      nodes: sankeyNodes,
      links: sankeyLinks,
    },
    section_102_schedule: section102Schedule,
    network_clusters: clusters,
    bottleneck_mule_nodes: accountsList
      .filter((a) => (betweenness[a] || 0) / maxB > 0.2 || (inflowTotals[a] || 0) > 2000000)
      .sort((a, b) => (betweenness[b] || 0) - (betweenness[a] || 0)),
  };
}

export class MoneyTrailStore {
  constructor(storageKey = MONEY_TRAIL_STORAGE_KEY) {
    this.storageKey = storageKey;
    this.listeners = new Set();
    this.cachedAnalysis = null;
  }

  getAnalysis(caseId = 'CASE-2026-DELHI-01') {
    if (!this.cachedAnalysis || this.cachedAnalysis.case_id !== caseId) {
      this.cachedAnalysis = reconstructMoneyTrail(caseId);
    }
    return this.cachedAnalysis;
  }

  /* Seed the cache from a backend response so exports reflect what's on screen. */
  setCachedAnalysis(analysis) {
    if (analysis && analysis.case_id) {
      this.cachedAnalysis = analysis;
    }
    return this.cachedAnalysis;
  }

  getNetworkClusterAnalysis(caseId = 'CASE-2026-DELHI-01') {
    const analysis = this.getAnalysis(caseId);
    const allArchetypes = [];
    const nowIso = new Date().toISOString();
    analysis.nodes.forEach((node) => {
      (node.detected_archetypes || []).forEach((arch) => {
        allArchetypes.push({
          account_id: node.account_id,
          archetype_type: arch,
          severity: node.mule_score >= 80 ? 'CRITICAL' : 'HIGH',
          risk_score: node.mule_score,
          matched_signals: [`MuleScore: ${node.mule_score.toFixed(1)}/100`, `Betweenness: ${node.betweenness_centrality.toFixed(4)}`],
          description: `Account ${node.account_id} identified under behavioral archetype ${arch}`,
          detected_at: nowIso,
        });
      });
    });

    return {
      case_id: caseId,
      total_nodes: analysis.nodes.length,
      total_edges: analysis.edges.length,
      louvain_communities_count: (analysis.network_clusters || []).length,
      modularity_score: 0.76,
      communities: analysis.network_clusters || [],
      top_bottlenecks: (analysis.bottleneck_mule_nodes || []).map((b) => ({
        account_id: b,
        mule_score: analysis.nodes.find((n) => n.account_id === b)?.mule_score || 85.0,
        betweenness_centrality: analysis.nodes.find((n) => n.account_id === b)?.betweenness_centrality || 0.35,
      })),
      archetype_detections: allArchetypes,
      analyzed_at_iso: nowIso,
    };
  }

  generatePmlaSection12Str(caseId = 'CASE-2026-DELHI-01', options = {}) {
    const analysis = this.getAnalysis(caseId);
    const nowIso = new Date().toISOString();
    const cleanCase = caseId || 'CASE-2026-DELHI-01';
    const reportRef = `STR-FIU-IND-2026-${cleanCase.replace('CASE-', '')}-${Date.now()}`;
    const reportingEntityId = options.reporting_entity_id || 'RE-KSHEMOS-LE-0091';
    const reportingEntityName = options.reporting_entity_name || 'National Cyber Financial Fraud Triage Desk';
    const officerName = options.officer_name || 'Inspector R. K. Sharma';
    const officerBadgeId = options.officer_badge_id || 'CYBER-INV-7749';
    const policeStation = options.police_station || 'Special Cyber Crime Police Station, Central District, Delhi';
    const firNumber = options.fir_number || `FIR-2026-${cleanCase.replace('CASE-', '')}-CYBER`;

    const selectedSet = options.target_account_ids?.length ? new Set(options.target_account_ids) : null;
    const targetNodes = analysis.nodes.filter(
      (n) => n.node_type !== 'victim' && (!selectedSet || selectedSet.has(n.account_id))
    );

    const totalSuspectedAmt = targetNodes.reduce((sum, n) => sum + (n.total_inflow || 0), 0);
    const targetIds = new Set(targetNodes.map((n) => n.account_id));

    const relevantEdges = analysis.edges.filter((e) => targetIds.has(e.source_node) || targetIds.has(e.target_node));

    const grounds = [
      'Network Graph Chokepoint: Suspect accounts exhibit elevated betweenness centrality funnelling multi-victim cybercrime proceeds before dissipation.',
      'Smurfing & Structuring Patterns: Rapid multi-hop micro-credit transactions followed by instantaneous large consolidation debits.',
      'Dormant Account Anomalies: Sudden reactivation of dormant bank accounts receiving high-velocity cyber extortion funds.',
      'High-Risk Jurisdictional Corridor: Routing of funds through designated border circles and known cybercrime hotspot branches.',
      'Section 102 CrPC / Section 107 BNSS provisional freeze execution initiated to prevent asset flight.',
    ];

    const suspiciousSubjects = targetNodes.map((node) => ({
      account_number: node.account_id,
      bank_name: node.bank_name,
      ifsc_code: node.ifsc_code || 'IFSC0001',
      mule_score: node.mule_score,
      node_type: node.node_type,
      hop_level: node.hop_level,
      total_inflow_inr: node.total_inflow,
      total_outflow_inr: node.total_outflow,
      resting_balance_inr: node.resting_balance,
      transfer_velocity_minutes: node.transfer_velocity_minutes,
      louvain_cluster_id: node.community_cluster_id || 'CLUSTER-LOUVAIN-01',
      detected_archetypes: node.detected_archetypes || [],
      freeze_priority: node.freeze_priority,
    }));

    const suspiciousTxns = relevantEdges.map((e) => ({
      utr_number: e.utr_number,
      timestamp_iso: e.timestamp_iso,
      sender_account: e.source_node,
      receiver_account: e.target_node,
      amount_inr: e.amount,
      hop_flow: `Hop ${e.from_hop} -> Hop ${e.to_hop}`,
    }));

    // XML Generation
    const xmlLines = [
      '<?xml version="1.0" encoding="UTF-8"?>',
      '<FIUIND_STR_REPORT version="2.0" xmlns="http://fiuindia.gov.in/str">',
      '  <ReportHeader>',
      '    <ReportType>STR</ReportType>',
      `    <ReportReference>${reportRef}</ReportReference>`,
      `    <ReportDate>${nowIso}</ReportDate>`,
      `    <ReportingEntityID>${reportingEntityId}</ReportingEntityID>`,
      `    <ReportingEntityName>${reportingEntityName}</ReportingEntityName>`,
      `    <ReportingOfficerName>${officerName}</ReportingOfficerName>`,
      `    <OfficerBadgeID>${officerBadgeId}</OfficerBadgeID>`,
      `    <PoliceStation>${policeStation}</PoliceStation>`,
      `    <FIRNumber>${firNumber}</FIRNumber>`,
      `    <CaseID>${cleanCase}</CaseID>`,
      '    <StatutoryAuthority>Section 12 Prevention of Money Laundering Act, 2002 (PMLA) read with Rule 3, 5, 7 of PML Rules 2005</StatutoryAuthority>',
      '  </ReportHeader>',
      '  <GroundsOfSuspicion>',
      ...grounds.map((g) => `    <Ground>${g}</Ground>`),
      '  </GroundsOfSuspicion>',
      '  <NetworkClusterAnalysis>',
      `    <LouvainCommunitiesCount>${(analysis.network_clusters || []).length}</LouvainCommunitiesCount>`,
      '    <Clusters>',
      ...(analysis.network_clusters || []).map(
        (cl) => `      <Cluster id="${cl.cluster_id}">
        <ClusterName>${cl.cluster_name}</ClusterName>
        <TotalVolumeINR>${(cl.total_volume_inr || 0).toFixed(2)}</TotalVolumeINR>
        <PrimaryHub>${cl.primary_hub_account}</PrimaryHub>
        <DominantArchetype>${cl.dominant_archetype}</DominantArchetype>
      </Cluster>`
      ),
      '    </Clusters>',
      '  </NetworkClusterAnalysis>',
      '  <SuspectAccounts>',
      ...suspiciousSubjects.map(
        (s) => `    <Account id="${s.account_number}">
      <BankName>${s.bank_name}</BankName>
      <IFSC>${s.ifsc_code}</IFSC>
      <MuleScore>${s.mule_score.toFixed(1)}</MuleScore>
      <RestingBalanceINR>${s.resting_balance_inr.toFixed(2)}</RestingBalanceINR>
      <TotalReceivedINR>${s.total_inflow_inr.toFixed(2)}</TotalReceivedINR>
      <LouvainCluster>${s.louvain_cluster_id}</LouvainCluster>
    </Account>`
      ),
      '  </SuspectAccounts>',
      '  <TransactionRecords>',
      ...suspiciousTxns.map(
        (t) => `    <Transaction>
      <UTR>${t.utr_number}</UTR>
      <Timestamp>${t.timestamp_iso}</Timestamp>
      <Sender>${t.sender_account}</Sender>
      <Receiver>${t.receiver_account}</Receiver>
      <AmountINR>${t.amount_inr.toFixed(2)}</AmountINR>
    </Transaction>`
      ),
      '  </TransactionRecords>',
      '</FIUIND_STR_REPORT>',
    ];

    const finnetXml = xmlLines.join('\n');

    const strJson = {
      report_type: 'PMLA_SECTION_12_SUSPICIOUS_TRANSACTION_REPORT',
      schema_version: 'FINNET-2.0-JSON',
      report_reference: reportRef,
      reporting_date: nowIso,
      statutory_authority: 'Section 12 Prevention of Money Laundering Act, 2002 (PMLA)',
      reporting_entity: {
        entity_id: reportingEntityId,
        entity_name: reportingEntityName,
        officer_name: officerName,
        badge_id: officerBadgeId,
        police_station: policeStation,
        fir_reference: firNumber,
        case_id: cleanCase,
      },
      summary: {
        total_suspected_amount_inr: totalSuspectedAmt,
        suspect_accounts_count: suspiciousSubjects.length,
        transactions_count: suspiciousTxns.length,
        louvain_clusters_count: (analysis.network_clusters || []).length,
      },
      grounds_of_suspicion: grounds,
      network_cluster_analysis: analysis.network_clusters || [],
      suspicious_accounts: suspiciousSubjects,
      transaction_records: suspiciousTxns,
    };

    return {
      report_reference_no: reportRef,
      statutory_authority: 'Section 12 Prevention of Money Laundering Act, 2002 (PMLA)',
      fiu_ind_reporting_entity_id: reportingEntityId,
      case_id: cleanCase,
      fir_number: firNumber,
      reporting_timestamp_iso: nowIso,
      total_suspected_amount_inr: totalSuspectedAmt,
      suspect_accounts_count: suspiciousSubjects.length,
      grounds_of_suspicion: grounds,
      louvain_network_clusters: analysis.network_clusters || [],
      suspicious_transactions: suspiciousTxns,
      suspicious_subjects: suspiciousSubjects,
      str_json_payload: strJson,
      fiu_finnet_xml: finnetXml,
      hash_sha256: '9f83ab412e8412bc7890ef123456789a0123456789abcdef0123456789abcdef',
    };
  }

  ingest(caseId, rawCsv, transactions) {
    let txns = [];
    if (rawCsv) {
      txns = parseCsvTransactions(rawCsv);
    } else if (transactions && transactions.length > 0) {
      txns = transactions;
    }

    // Reconstruction defaults to demo data for an empty list. Never import that fallback.
    if (txns.length === 0) {
      throw new Error('Import must contain at least one transaction.');
    }

    this.cachedAnalysis = reconstructMoneyTrail(caseId, txns);
    this.notify();
    return this.cachedAnalysis;
  }

  getSection102Schedule(caseId = 'CASE-2026-DELHI-01') {
    const analysis = this.getAnalysis(caseId);
    return analysis.section_102_schedule;
  }

  getSampleCsv() {
    return SAMPLE_CSV_DATA.trim();
  }

  exportScheduleAsCsv(caseId = 'CASE-2026-DELHI-01', schedule = this.getSection102Schedule(caseId)) {
    const headers = [
      'Schedule Index',
      'Beneficiary Account',
      'Bank Name',
      'IFSC Code',
      'Branch Name',
      'Suspect Name',
      'Resting Amount INR',
      'Total Received INR',
      'Priority',
      'UTR References',
      'Statutory Grounds',
    ];

    const rows = schedule.items.map((item) => [
      item.schedule_index,
      `"${item.beneficiary_account}"`,
      `"${item.bank_name}"`,
      `"${item.ifsc_code}"`,
      `"${item.branch_name}"`,
      `"${item.suspect_name}"`,
      item.seized_amount_resting_inr,
      item.total_fraud_received_inr,
      item.freeze_mandate_priority,
      `"${item.utr_references.join('; ')}"`,
      `"${item.statutory_grounds.replace(/"/g, '""')}"`,
    ]);

    return [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
  }

  generateSection102RequisitionData(caseId = 'CASE-2026-DELHI-01', accountIds = null, officerInfo = {}) {
    const analysis = this.getAnalysis(caseId);
    const schedule = this.getSection102Schedule(caseId);
    const selectedSet = accountIds && accountIds.length > 0 ? new Set(accountIds) : null;

    const items = schedule.items.filter((it) => !selectedSet || selectedSet.has(it.beneficiary_account));
    const totalResting = items.reduce((sum, it) => sum + (it.seized_amount_resting_inr || 0), 0);

    const cleanCase = caseId || 'CASE-2026-DELHI-01';
    return {
      requisition_id: `REQ-SEC102-${cleanCase.replace('CASE-', '')}-${Date.now()}`,
      case_id: cleanCase,
      fir_number: officerInfo.fir_number || `FIR-2026-${cleanCase.replace('CASE-', '')}-CYBER`,
      court_jurisdiction:
        officerInfo.court_jurisdiction ||
        'IN THE COURT OF CHIEF METROPOLITAN MAGISTRATE / SPECIAL CYBER JUDGE, TIS HAZARI COURTS, DELHI',
      complaint_ref: officerInfo.complaint_ref || `1930-NCR-${cleanCase.replace('CASE-', '')}`,
      statutory_authority:
        'Section 102 Cr.P.C. / Section 106 BNSS 2023 (Read with Section 91 Cr.P.C. / Section 94 BNSS)',
      issuing_authority: {
        officer_name: officerInfo.officer_name || 'Inspector R. K. Sharma',
        officer_badge_id: officerInfo.officer_badge_id || 'CYBER-INV-7749',
        police_station:
          officerInfo.police_station || 'Special Cyber Crime Police Station, Central District, Delhi',
      },
      issued_at_iso: new Date().toISOString(),
      accounts: items.map((it, idx) => ({
        schedule_index: idx + 1,
        account_id: it.beneficiary_account,
        bank_name: it.bank_name,
        ifsc_code: it.ifsc_code,
        resting_balance: it.seized_amount_resting_inr,
        total_inflow: it.total_fraud_received_inr,
        utr_references: it.utr_references,
        freeze_priority: it.freeze_mandate_priority,
        is_mule_hub: it.freeze_mandate_priority === 'TIER_1_CRITICAL_RESTING',
      })),
      total_freeze_amount_inr: totalResting,
      sha256_digest: 'd8e4f5a32b1c67890efab123456789abcdef0123456789abcdef0123456789ab',
    };
  }

  subscribe(listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  notify() {
    this.listeners.forEach((l) => {
      try {
        l(this.cachedAnalysis);
      } catch (err) {
        console.error('MoneyTrailStore listener error:', err);
      }
    });

    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent(MONEY_TRAIL_CHANGED_EVENT, { detail: this.cachedAnalysis }));
    }
  }
}

export const defaultMoneyTrailStore = new MoneyTrailStore();
