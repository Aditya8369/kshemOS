export const DRILL_SCENARIOS = [
    {
        scenario_id: "drill_digital_arrest",
        title: "Fake CBI / Customs 'Digital Arrest' Video Call",
        category: "digital_arrest",
        severity: "critical",
        panic_timer_seconds: 35,
        opening_prompt:
            "A WhatsApp video call from a +92 number shows a man in a police uniform. He claims a parcel in your name contained narcotics and says you are under 'Digital Arrest' for the next 2 hours. He warns you not to tell your family or bank.",
        steps: [
            {
                step_id: "da_1",
                prompt:
                    "He orders you to stay on camera and transfer ₹85,000 to an 'RBI Verification Escrow Account' within 5 minutes. What do you do?",
                options: [
                    {
                        option_id: "a",
                        label: "Transfer ₹85,000 immediately to prove innocence.",
                        score_delta: 0,
                        is_safe: false,
                        feedback:
                            "Trap! Indian law enforcement and RBI NEVER demand money into escrow accounts to prove innocence.",
                        next_step_id: "da_2_recover",
                    },
                    {
                        option_id: "b",
                        label:
                            "Hang up immediately, do NOT pay, and call 1930 / verify with local police station.",
                        score_delta: 50,
                        is_safe: true,
                        feedback:
                            "Correct. 'Digital Arrest' is not a legal concept in India. Disconnecting breaks the coercion loop.",
                        next_step_id: "da_2_verify",
                    },
                    {
                        option_id: "c",
                        label: "Send a photo of your PAN and Aadhaar to clear your name.",
                        score_delta: 5,
                        is_safe: false,
                        feedback:
                            "Unsafe. Sharing ID documents enables identity theft and secondary loan/SIM fraud.",
                        next_step_id: "da_2_recover",
                    },
                ],
            },
            {
                step_id: "da_2_verify",
                prompt:
                    "The caller immediately calls back from a different number threatening an arrest warrant in 10 minutes. Next step?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Block the numbers, screenshot the call log/handle, and report on Sanchar Saathi (Chakshu) & 1930.",
                        score_delta: 50,
                        is_safe: true,
                        feedback:
                            "Perfect! Preserving logs and reporting to Chakshu/1930 helps telecom operators block the scam gateway.",
                        next_step_id: null,
                    },
                    {
                        option_id: "b",
                        label: "Answer on speaker to argue with them about the law.",
                        score_delta: 15,
                        is_safe: false,
                        feedback:
                            "Risky. Prolonged engagement lets scammers record your voice and escalate psychological pressure.",
                        next_step_id: null,
                    },
                ],
            },
            {
                step_id: "da_2_recover",
                prompt:
                    "You realize something feels wrong and they are pushing for another transfer. What is your safest move right now?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Stop immediately, inform a trusted family member, call 1930, and notify your bank to freeze/lien the transfer.",
                        score_delta: 40,
                        is_safe: true,
                        feedback:
                            "Good recovery! Acting within the golden hour on 1930 maximizes chances of placing a lien.",
                        next_step_id: null,
                    },
                    {
                        option_id: "b",
                        label:
                            "Pay the second 'clearance fee' so they release your first transfer.",
                        score_delta: 0,
                        is_safe: false,
                        feedback:
                            "Never pay a second fee. Sunk-cost extortion demands will only escalate.",
                        next_step_id: null,
                    },
                ],
            },
        ],
    },
    {
        scenario_id: "drill_rto_apk",
        title: "Fake RTO e-Challan APK Sideload Text",
        category: "apk_sideload",
        severity: "high",
        panic_timer_seconds: 30,
        opening_prompt:
            "You receive an SMS from a personal 10-digit mobile number: 'URGENT: Pending traffic challan ₹1,500 on your vehicle. Pay today or licence suspended. Install RTO_Challan_v4.apk from http://parivahan-fine-pay.xyz'.",
        steps: [
            {
                step_id: "rto_1",
                prompt: "What is your first check or action?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Download the .apk file and grant SMS permissions to check the challan.",
                        score_delta: 0,
                        is_safe: false,
                        feedback:
                            "Critical mistake. Granting SMS permissions lets malicious APKs silently steal bank OTPs.",
                        next_step_id: "rto_2_infected",
                    },
                    {
                        option_id: "b",
                        label:
                            "Delete the SMS and check directly on the official echallan.parivahan.gov.in portal.",
                        score_delta: 50,
                        is_safe: true,
                        feedback:
                            "Correct! Official government portals use .gov.in and never distribute .apk files over SMS.",
                        next_step_id: "rto_2_report",
                    },
                ],
            },
            {
                step_id: "rto_2_report",
                prompt: "How do you help stop this smishing campaign from targeting others?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Report the sender number and link on Sanchar Saathi (Chakshu) without clicking the URL.",
                        score_delta: 50,
                        is_safe: true,
                        feedback:
                            "Spot on! Reporting the header/URL helps authorities blacklist the domain.",
                        next_step_id: null,
                    },
                    {
                        option_id: "b",
                        label: "Forward the link to friends to warn them.",
                        score_delta: 10,
                        is_safe: false,
                        feedback:
                            "Avoid forwarding clickable live phishing links. Send a screenshot or plain warning text instead.",
                        next_step_id: null,
                    },
                ],
            },
            {
                step_id: "rto_2_infected",
                prompt:
                    "The app already installed and your phone is heating up. What should you do IMMEDIATELY?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Turn ON Airplane Mode, disconnect Wi-Fi, uninstall the APK, and call your bank from another phone.",
                        score_delta: 45,
                        is_safe: true,
                        feedback:
                            "Right move! Cutting network access stops remote exfiltration and OTP forwarding immediately.",
                        next_step_id: null,
                    },
                    {
                        option_id: "b",
                        label: "Leave mobile data on and wait to see if an SMS arrives.",
                        score_delta: 0,
                        is_safe: false,
                        feedback:
                            "Dangerous. Every minute online allows attackers to drain accounts via intercepted OTPs.",
                        next_step_id: null,
                    },
                ],
            },
        ],
    },
    {
        scenario_id: "drill_upi_collect",
        title: "UPI Collect & Refund QR Lure",
        category: "upi_collect_lure",
        severity: "high",
        panic_timer_seconds: 25,
        opening_prompt:
            "You listed a sofa for ₹12,000 online. A buyer claiming to be an 'Army Officer' says he will pay instantly, sends a QR code marked '₹12,000 Receive Refund', and tells you to scan it and enter your UPI PIN to receive the money.",
        steps: [
            {
                step_id: "upi_1",
                prompt:
                    "He is rushing you on the phone saying his transfer will expire in 60 seconds. What do you do?",
                options: [
                    {
                        option_id: "a",
                        label: "Scan the QR code and enter your UPI PIN to 'accept' the ₹12,000.",
                        score_delta: 0,
                        is_safe: false,
                        feedback:
                            "Trap! Entering your UPI PIN ALWAYS sends money OUT of your bank account.",
                        next_step_id: "upi_2_lost",
                    },
                    {
                        option_id: "b",
                        label:
                            "Refuse to scan any QR or enter a PIN. Tell him you only accept normal incoming transfers.",
                        score_delta: 50,
                        is_safe: true,
                        feedback:
                            "Correct! You never need to scan a QR code or enter a PIN to receive money.",
                        next_step_id: "upi_2_close",
                    },
                ],
            },
            {
                step_id: "upi_2_close",
                prompt:
                    "He now sends a ₹12,000 UPI 'Collect Request' notification to your phone app. Your action?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Decline the collect request, block the buyer, and report the listing account.",
                        score_delta: 50,
                        is_safe: true,
                        feedback:
                            "Excellent! Declining and reporting prevents both your loss and repeat fraud.",
                        next_step_id: null,
                    },
                    {
                        option_id: "b",
                        label: "Approve it once to test if ₹12,000 gets credited.",
                        score_delta: 0,
                        is_safe: false,
                        feedback:
                            "Approving a collect request immediately debits ₹12,000 from your bank account.",
                        next_step_id: null,
                    },
                ],
            },
            {
                step_id: "upi_2_lost",
                prompt:
                    "₹12,000 was just debited instead of credited! What is the golden-hour step?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Call 1930 immediately with the UTR, screenshot the chat, and freeze the transaction via your bank.",
                        score_delta: 40,
                        is_safe: true,
                        feedback:
                            "Correct recovery step. Golden-hour reporting gives banks the best chance to hold the funds.",
                        next_step_id: null,
                    },
                    {
                        option_id: "b",
                        label:
                            "Scan his second QR code for ₹24,000 to get a 'double refund'.",
                        score_delta: 0,
                        is_safe: false,
                        feedback: "Never scan a second QR. That will drain another ₹24,000.",
                        next_step_id: null,
                    },
                ],
            },
        ],
    },
    {
        scenario_id: "drill_anydesk",
        title: "AnyDesk / QuickSupport KYC Coercion",
        category: "rat_coercion",
        severity: "critical",
        panic_timer_seconds: 30,
        opening_prompt:
            "A caller claiming to be from your bank's 'KYC Compliance Desk' says your account will be blocked in 15 minutes. They instruct you to install AnyDesk from the Play Store and read out the 9-digit connection code so they can 'update your KYC automatically'.",
        steps: [
            {
                step_id: "ad_1",
                prompt: "How do you respond to the AnyDesk installation request?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Install AnyDesk and share the 9-digit code while staying on the call.",
                        score_delta: 0,
                        is_safe: false,
                        feedback:
                            "Critical risk. Sharing the code gives the caller live view and control of your screen and OTPs.",
                        next_step_id: "ad_2_recover",
                    },
                    {
                        option_id: "b",
                        label:
                            "Hang up immediately. Call the official helpline on the back of your debit/credit card.",
                        score_delta: 50,
                        is_safe: true,
                        feedback:
                            "Correct! No bank or telecom provider ever asks for AnyDesk, QuickSupport, or RustDesk.",
                        next_step_id: "ad_2_hardening",
                    },
                ],
            },
            {
                step_id: "ad_2_hardening",
                prompt: "What is the best preventative step for your family's devices?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Enable Play Protect, remove unused remote-access apps, and remind family never to share OTPs.",
                        score_delta: 50,
                        is_safe: true,
                        feedback:
                            "Perfect! Proactive device hygiene closes the most common screen-share attack vector.",
                        next_step_id: null,
                    },
                    {
                        option_id: "b",
                        label:
                            "Install AnyDesk anyway just in case the bank really needs it later.",
                        score_delta: 0,
                        is_safe: false,
                        feedback:
                            "Unsafe. Leave remote-access tools uninstalled unless actively needed by a verified IT team.",
                        next_step_id: null,
                    },
                ],
            },
            {
                step_id: "ad_2_recover",
                prompt:
                    "You shared the code and see your banking app opening on its own! What do you do right now?",
                options: [
                    {
                        option_id: "a",
                        label:
                            "Kill Wi-Fi/Mobile Data immediately, force-close & uninstall AnyDesk, and call your bank + 1930.",
                        score_delta: 45,
                        is_safe: true,
                        feedback:
                            "Fast action! Cutting internet immediately breaks the attacker's remote session.",
                        next_step_id: null,
                    },
                    {
                        option_id: "b",
                        label:
                            "Ask the caller on the phone why they are opening your banking app.",
                        score_delta: 0,
                        is_safe: false,
                        feedback:
                            "Too slow—while you talk, they are initiating transfers and reading OTPs.",
                        next_step_id: null,
                    },
                ],
            },
        ],
    },
];

export function evaluateDrillChoiceLocally({
    scenario,
    stepId,
    optionId,
    timedOut = false,
}) {
    if (timedOut) {
        return {
            scenario_id: scenario.scenario_id,
            step_id: stepId,
            timed_out: true,
            is_safe: false,
            score_delta: 0,
            feedback:
                "Panic timer expired! Scammers rely on artificial countdowns to force rushed mistakes. When rushed, always hang up and verify independently.",
            next_step_id: null,
        };
    }

    const step = scenario.steps.find((st) => st.step_id === stepId);
    const option = step?.options.find((op) => op.option_id === optionId);
    if (!option) {
        throw new Error("Invalid drill option selected.");
    }

    return {
        scenario_id: scenario.scenario_id,
        step_id: stepId,
        option_id: optionId,
        timed_out: false,
        is_safe: option.is_safe,
        score_delta: option.score_delta,
        feedback: option.feedback,
        next_step_id: option.next_step_id,
    };
}