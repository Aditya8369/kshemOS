// Fictional training scenarios only; caller IDs must remain non-dialable test tokens.\nexport const SIMULATOR_SCENARIOS = {
    cbi_customs_parcel: {
        scenario_id: "cbi_customs_parcel",
        title: "FedEx / Mumbai Customs & Fake CBI Digital Arrest",
        difficulty: "High",
        caller_persona: "Inspector Vikram Rathore (Spoofed Mumbai Crime Branch)",
        caller_number: "TEST-PHONE-SCENARIO-001",
        briefing:
            "You receive an automated IVR call claiming a parcel linked to your ID was intercepted at Mumbai Airport with illegal items, followed by a transfer to an alleged officer.",
        start_node_id: "node_1",
        nodes: {
            node_1: {
                node_id: "node_1",
                stage: "Initial Hook & Authority Shock",
                scammer_prompt:
                    "This is Inspector Vikram Rathore from Mumbai Cyber Crime. A FedEx parcel booked under your identity to Taiwan was seized with 5 passports and MDMA. Stay on this call and confirm your full name and ID number immediately, or a non-bailable warrant executes in 30 minutes.",
                red_flags: [
                    "Government agencies (CBI/Police/Customs) never initiate arrest proceedings or demand ID verification over phone/video calls.",
                    "Artificial 30-minute countdown designed to induce panic and bypass critical thinking.",
                ],
                choices: [
                    {
                        choice_id: "c1_comply",
                        label: "Give my full name and 12-digit ID number to clear the confusion.",
                        next_node_id: "node_2_escalate",
                        risk_delta: 40,
                        pii_exposed: ["Full Name", "National ID Number"],
                        missed_red_flags: [
                            "Confirmed identity details to an unverified cold caller.",
                            "Accepted fake courier-to-CBI escalation premise.",
                        ],
                        feedback:
                            "Sharing identity numbers validates the scammer's script and lets them fabricate a matching fake arrest warrant.",
                        recommended_response:
                            "Never confirm or read out personal ID numbers over an incoming call.",
                    },
                    {
                        choice_id: "c1_question",
                        label:
                            "Ask for the official FIR number, police station landline, and hang up to verify independently.",
                        next_node_id: "node_safe_exit",
                        risk_delta: -20,
                        pii_exposed: [],
                        missed_red_flags: [],
                        feedback:
                            "Strong counter-move. Requesting verifiable station details and disconnecting breaks the scammer's isolation loop.",
                        recommended_response:
                            "Disconnect immediately and dial 1930 or your local police station directly.",
                    },
                    {
                        choice_id: "c1_argue",
                        label:
                            "Tell them I never sent any parcel and ask how to prove my innocence.",
                        next_node_id: "node_2_escalate",
                        risk_delta: 20,
                        pii_exposed: [],
                        missed_red_flags: [
                            "Engaging on the scammer's terms invites the 'video verification' trap.",
                        ],
                        feedback:
                            "Arguing keeps you on the line; scammers pivot directly to Skype/WhatsApp video isolation.",
                        recommended_response:
                            "Do not argue or try to prove innocence on the call—hang up first.",
                    },
                ],
            },
            node_2_escalate: {
                node_id: "node_2_escalate",
                stage: "Isolation & Digital Arrest Coercion",
                scammer_prompt:
                    "Because this is a National Security money-laundering case, you are now under Digital Arrest. Switch to WhatsApp video, lock your room door, and do not inform family members. Read out your primary bank balance so RBI can audit your funds.",
                red_flags: [
                    "'Digital Arrest' does not exist under Indian law (BNSS / CrPC).",
                    "Demanding room isolation and secrecy from family is a textbook social-engineering control tactic.",
                    "RBI never audits citizen bank balances over WhatsApp or phone calls.",
                ],
                choices: [
                    {
                        choice_id: "c2_share_bank",
                        label: "Switch to video call and share my bank name and account balance.",
                        next_node_id: "node_3_extortion",
                        risk_delta: 45,
                        pii_exposed: ["Bank Name", "Account Balance", "Live Video Face Capture"],
                        missed_red_flags: [
                            "Complied with unlawful 'Digital Arrest' isolation demand.",
                            "Disclosed financial liquidity used to size the extortion demand.",
                        ],
                        feedback:
                            "Disclosing your balance tells the fraudster the exact amount they will demand you transfer to a 'safe RBI escrow account'.",
                        recommended_response:
                            "End the call immediately; Indian law has no concept of remote digital arrest.",
                    },
                    {
                        choice_id: "c2_hangup",
                        label:
                            "Refuse video isolation, disconnect the call, and alert a family member / 1930.",
                        next_node_id: "node_safe_exit",
                        risk_delta: -25,
                        pii_exposed: [],
                        missed_red_flags: [],
                        feedback:
                            "Excellent recovery. Breaking isolation and involving a trusted contact stops the scam cold.",
                        recommended_response:
                            "Report the caller number on the Chakshu portal and cybercrime.gov.in.",
                    },
                ],
            },
            node_3_extortion: {
                node_id: "node_3_extortion",
                stage: "Financial Liquidation Trap",
                scammer_prompt:
                    "To avoid immediate physical arrest, transfer 80% of your balance via RTGS to the 'Supreme Court Verification Escrow Account' within 15 minutes. It will be refunded automatically once cleared.",
                red_flags: [
                    "Courts and law enforcement never ask citizens to transfer money for verification or bail via RTGS/UPI.",
                    "Promises of 'automatic refund after clearance' are 100% fraudulent.",
                ],
                choices: [
                    {
                        choice_id: "c3_transfer",
                        label: "Initiate the RTGS transfer to clear my name quickly.",
                        next_node_id: "node_compromised",
                        risk_delta: 50,
                        pii_exposed: ["Bank Account Credentials", "Transferred Funds"],
                        missed_red_flags: [
                            "Transferred funds to a mule account disguised as a court escrow.",
                        ],
                        feedback:
                            "Critical loss. Funds transferred to mule accounts are layered across multiple banks within minutes.",
                        recommended_response:
                            "Call 1930 immediately to freeze the beneficiary UTR before cash-out.",
                    },
                    {
                        choice_id: "c3_abort",
                        label:
                            "Stop immediately, hang up, and call 1930 to report the mule account details.",
                        next_node_id: "node_safe_exit",
                        risk_delta: -30,
                        pii_exposed: [],
                        missed_red_flags: [],
                        feedback:
                            "Saved your funds at the final hurdle. Reporting the mule beneficiary account helps freeze the ring.",
                        recommended_response:
                            "Preserve call logs and screenshots of the fake warrant for 1930 reporting.",
                    },
                ],
            },
            node_safe_exit: {
                node_id: "node_safe_exit",
                stage: "Simulation Complete — Threat Neutralized",
                scammer_prompt:
                    "[Call Disconnected] You successfully broke the scammer's coercion loop before any money moved.",
                red_flags: [],
                choices: [],
                is_terminal: true,
                outcome: "protected",
            },
            node_compromised: {
                node_id: "node_compromised",
                stage: "Simulation Complete — Financial Compromise",
                scammer_prompt:
                    "[Funds Transferred] In a real scenario, scammers would immediately demand additional 'tax clearance' fees while draining the mule account.",
                red_flags: [],
                choices: [],
                is_terminal: true,
                outcome: "compromised",
            },
        },
    },
    trai_sim_block: {
        scenario_id: "trai_sim_block",
        title: "TRAI Mobile Disconnection & Fake Telecom Vigilance",
        difficulty: "Medium",
        caller_persona: "Automated IVR → Officer Deshmukh (Fake TRAI Vigilance)",
        caller_number: "+91-140-882-9104",
        briefing:
            "An IVR warns that all your mobile numbers will be deactivated in 2 hours due to illegal harassment complaints, prompting you to press 1.",
        start_node_id: "t_node_1",
        nodes: {
            t_node_1: {
                node_id: "t_node_1",
                stage: "Automated Robocall Lure",
                scammer_prompt:
                    "Welcome to TRAI Telecom Vigilance. Your mobile number is flagged for sending illegal bulk messages and will be disconnected in 2 hours. Press 1 to speak with a vigilance officer or give your alternate phone number and OTP to stop disconnection.",
                red_flags: [
                    "TRAI never calls individual subscribers to disconnect mobile numbers or ask for OTPs.",
                    "Press-1 IVR routing is a standard call-center scam funnel.",
                ],
                choices: [
                    {
                        choice_id: "t1_otp",
                        label:
                            "Share my alternate number and read the SMS verification OTP to keep my SIM active.",
                        next_node_id: "t_node_compromised",
                        risk_delta: 65,
                        pii_exposed: ["Alternate Mobile Number", "SMS OTP / SIM Swap Token"],
                        missed_red_flags: [
                            "Shared an OTP with an inbound caller, enabling WhatsApp/SIM or banking takeover.",
                        ],
                        feedback:
                            "Never share an OTP—fraudsters use it to hijack messaging or banking sessions.",
                        recommended_response:
                            "Hang up immediately; telecom providers never verify via inbound caller OTPs.",
                    },
                    {
                        choice_id: "t1_hangup",
                        label:
                            "Hang up without pressing any key and check my SIM status via my official carrier app.",
                        next_node_id: "t_node_safe",
                        risk_delta: -20,
                        pii_exposed: [],
                        missed_red_flags: [],
                        feedback:
                            "Textbook safe response. Checking directly through your telecom provider's official app eliminates spoofing risk.",
                        recommended_response:
                            "Report unsolicited +140 / spoofed telecom calls on the Sanchar Saathi (Chakshu) portal.",
                    },
                ],
            },
            t_node_safe: {
                node_id: "t_node_safe",
                stage: "Simulation Complete — Threat Neutralized",
                scammer_prompt:
                    "[Call Disconnected] No keys pressed and zero credentials exposed.",
                red_flags: [],
                choices: [],
                is_terminal: true,
                outcome: "protected",
            },
            t_node_compromised: {
                node_id: "t_node_compromised",
                stage: "Simulation Complete — Account Hijack Risk",
                scammer_prompt:
                    "[OTP Exposed] Attackers can now register your messaging account on another device and impersonate you to contacts.",
                red_flags: [],
                choices: [],
                is_terminal: true,
                outcome: "compromised",
            },
        },
    },
};

export function evaluateSimulatorStepLocally({
    scenarioId,
    nodeId,
    choiceId,
    currentRiskScore = 30,
}) {
    const scenario = SIMULATOR_SCENARIOS[scenarioId];
    if (!scenario) throw new Error("Scenario not found");

    const node = scenario.nodes[nodeId];
    if (!node) throw new Error("Scenario node not found");

    const choice = (node.choices || []).find((c) => c.choice_id === choiceId);
    if (!choice) throw new Error("Invalid choice for current node");

    const updatedRiskScore = Math.max(
        0,
        Math.min(100, Number(currentRiskScore) + choice.risk_delta)
    );
    const nextNode = scenario.nodes[choice.next_node_id] || null;

    return {
        scenario_id: scenarioId,
        evaluated_node_id: nodeId,
        choice_id: choice.choice_id,
        updated_risk_score: updatedRiskScore,
        pii_exposed: choice.pii_exposed,
        missed_red_flags: choice.missed_red_flags,
        node_red_flags: node.red_flags || [],
        feedback: choice.feedback,
        recommended_response: choice.recommended_response,
        next_node: nextNode,
    };
}