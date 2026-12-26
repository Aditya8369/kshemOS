from datetime import datetime, timezone
from html import escape
from uuid import uuid4

TOP_5_RED_FLAGS = [
    {
        "number": 1,
        "title": "Fake 'Digital Arrest' Video Call",
        "rule": "Police, CBI, ED, or Customs NEVER interrogate or arrest citizens on phone/video calls.",
    },
    {
        "number": 2,
        "title": "Enter UPI PIN to 'Receive Money'",
        "rule": "A UPI PIN is ONLY for sending money out. Never scan a QR code for refunds or cashback.",
    },
    {
        "number": 3,
        "title": "Screen-Share / AnyDesk Requests",
        "rule": "Never install AnyDesk, QuickSupport, or RustDesk for any 'bank KYC' or 'refund' call.",
    },
    {
        "number": 4,
        "title": "Urgent Secrecy & Countdown Threats",
        "rule": "Anyone telling you 'do not tell your family or bank' is attempting to coerce you.",
    },
    {
        "number": 5,
        "title": "APK Links & Call-Forwarding Codes",
        "rule": "Never tap .apk files in SMS/WhatsApp or dial codes starting with *21*, **67*, or *401*.",
    },
]

OFFICIAL_HELPLINES = {
    "cyber_fraud": "1930",
    "cyber_portal": "cybercrime.gov.in",
    "sanchar_saathi": "sancharsaathi.gov.in (Chakshu)",
    "police_emergency": "112",
}


def _render_poster_html(card: dict) -> str:
    red_flag_items = "".join(
        f"<div class='flag'>"
        f"<div class='flag-num'>{item['number']}</div>"
        f"<div><div class='flag-title'>{escape(item['title'])}</div>"
        f"<div class='flag-rule'>{escape(item['rule'])}</div></div>"
        f"</div>"
        for item in card["red_flags"]
    )

    contacts_html = "".join(
        f"<tr><td><strong>{escape(c['relation'])}</strong></td>"
        f"<td>{escape(c['name'])}</td>"
        f"<td class='phone'>{escape(c['phone'])}</td></tr>"
        for c in card["family_contacts"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Cyber Safety Emergency Poster — {escape(card['card_id'])}</title>
<style>
  @page {{ size: A4 portrait; margin: 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; margin: 0; padding: 20px; background: #ffffff; line-height: 1.4; }}
  .poster {{ max-width: 780px; margin: 0 auto; border: 6px solid #0f172a; border-radius: 14px; padding: 24px; }}
  .header {{ background: #b91c1c; color: #ffffff; padding: 18px 20px; border-radius: 10px; text-align: center; }}
  .header h1 {{ margin: 0; font-size: 30px; letter-spacing: 0.02em; }}
  .header p {{ margin: 6px 0 0; font-size: 16px; font-weight: 600; }}
  .helpline-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin: 18px 0; }}
  .helpline-box {{ border: 3px solid #0f172a; border-radius: 10px; padding: 12px; text-align: center; background: #f8fafc; }}
  .helpline-label {{ font-size: 12px; font-weight: 800; text-transform: uppercase; color: #475569; }}
  .helpline-val {{ font-size: 28px; font-weight: 900; color: #b91c1c; margin-top: 2px; font-family: ui-monospace, monospace; }}
  .helpline-sub {{ font-size: 13px; font-weight: 700; color: #0f172a; margin-top: 2px; }}
  h2 {{ font-size: 20px; margin: 18px 0 10px; border-bottom: 2px solid #0f172a; padding-bottom: 4px; text-transform: uppercase; }}
  .flag {{ display: flex; gap: 14px; align-items: flex-start; border: 2px solid #cbd5e1; border-radius: 10px; padding: 10px 14px; margin-bottom: 10px; background: #fffbeb; }}
  .flag-num {{ min-width: 34px; height: 34px; border-radius: 50%; background: #0f172a; color: #ffffff; font-size: 18px; font-weight: 900; display: flex; align-items: center; justify-content: center; }}
  .flag-title {{ font-size: 17px; font-weight: 800; color: #0f172a; }}
  .flag-rule {{ font-size: 14px; color: #1e293b; margin-top: 2px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 15px; }}
  th, td {{ border: 2px solid #0f172a; padding: 10px; text-align: left; }}
  th {{ background: #e2e8f0; }}
  .phone {{ font-family: ui-monospace, monospace; font-weight: 800; font-size: 16px; }}
  .footer {{ margin-top: 16px; font-size: 12px; text-align: center; color: #475569; }}
</style>
</head>
<body>
  <div class="poster">
    <div class="header">
      <h1>STOP! CHECK BEFORE YOU PAY</h1>
      <p>{escape(card['household_label'])} — Keep Near Phone, TV & Landline</p>
    </div>

    <div class="helpline-grid">
      <div class="helpline-box">
        <div class="helpline-label">National Cyber Fraud Helpline</div>
        <div class="helpline-val">{escape(card['helplines']['cyber_fraud'])}</div>
        <div class="helpline-sub">{escape(card['helplines']['cyber_portal'])}</div>
      </div>
      <div class="helpline-box">
        <div class="helpline-label">Report Fraud Calls / SMS</div>
        <div class="helpline-val" style="font-size: 19px; padding-top: 8px;">{escape(card['helplines']['sanchar_saathi'])}</div>
        <div class="helpline-sub">Emergency Police: {escape(card['helplines']['police_emergency'])}</div>
      </div>
    </div>

    <h2>Top 5 Red-Flag Checks</h2>
    {red_flag_items}

    <h2>Trusted Family Emergency Contacts (Call First!)</h2>
    <table>
      <thead><tr><th>Relation</th><th>Name</th><th>Phone Number</th></tr></thead>
      <tbody>{contacts_html}</tbody>
    </table>

    <div class="footer">
      Card ID: <code>{escape(card['card_id'])}</code> • Primary Bank: {escape(card['primary_bank_helpline'])} • Generated {escape(card['generated_at'][:10])}
    </div>
  </div>
</body>
</html>"""


def _render_wallet_card_html(card: dict) -> str:
    flags_mini = "".join(
        f"<li><strong>{escape(item['title'])}:</strong> {escape(item['rule'])}</li>"
        for item in card["red_flags"]
    )
    contacts_mini = "".join(
        f"<div><strong>{escape(c['name'])} ({escape(c['relation'])}):</strong> <code>{escape(c['phone'])}</code></div>"
        for c in card["family_contacts"][:3]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Pocket Wallet Safety Card — {escape(card['card_id'])}</title>
<style>
  @page {{ size: A4 portrait; margin: 15mm; }}
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; margin: 20px; background: #f1f5f9; }}
  .sheet {{ display: flex; flex-wrap: wrap; gap: 18px; justify-content: center; }}
  .wallet-card {{ width: 85.6mm; height: 53.98mm; background: #ffffff; border: 2px dashed #0f172a; border-radius: 6px; padding: 8px 10px; box-sizing: border-box; overflow: hidden; display: flex; flex-direction: column; justify-content: space-between; }}
  .front-head {{ background: #b91c1c; color: #fff; padding: 4px 6px; border-radius: 4px; text-align: center; font-weight: 900; font-size: 11px; }}
  .big-num {{ font-size: 20px; font-weight: 900; color: #b91c1c; text-align: center; font-family: ui-monospace, monospace; margin: 3px 0; }}
  .mini-meta {{ font-size: 8.5px; line-height: 1.3; color: #1e293b; }}
  .mini-list {{ margin: 3px 0 0; padding-left: 12px; font-size: 7.4px; line-height: 1.25; }}
  .mini-list li {{ margin-bottom: 2px; }}
  .note {{ text-align: center; font-size: 12px; color: #475569; margin-top: 14px; }}
</style>
</head>
<body>
  <div class="sheet">
    <div class="wallet-card">
      <div class="front-head">CYBER SAFETY WALLET CARD (FRONT)</div>
      <div>
        <div style="text-align:center; font-size:8px; font-weight:700; text-transform:uppercase;">National Cyber Fraud Helpline</div>
        <div class="big-num">DIAL {escape(card['helplines']['cyber_fraud'])}</div>
        <div class="mini-meta" style="text-align:center;">
          Portal: <strong>{escape(card['helplines']['cyber_portal'])}</strong><br/>
          Report Spam: <strong>{escape(card['helplines']['sanchar_saathi'])}</strong>
        </div>
      </div>
      <div class="mini-meta" style="border-top:1px solid #cbd5e1; padding-top:3px;">
        <div style="font-weight:800; font-size:8px; text-transform:uppercase; color:#b91c1c;">Call Family First:</div>
        {contacts_mini}
      </div>
    </div>

    <div class="wallet-card">
      <div class="front-head" style="background:#0f172a;">TOP 5 RED-FLAG CHECKS (BACK)</div>
      <ol class="mini-list">{flags_mini}</ol>
      <div class="mini-meta" style="border-top:1px solid #cbd5e1; padding-top:3px; text-align:center;">
        Bank Help: <strong>{escape(card['primary_bank_helpline'])}</strong> • Police: <strong>{escape(card['helplines']['police_emergency'])}</strong>
      </div>
    </div>
  </div>
  <p class="note">Print at 100% scale, cut along the dashed border (85.6mm × 54mm standard CR80 wallet size), and laminate or fold.</p>
</body>
</html>"""


def generate_safety_card_bundle(
    household_label: str = "Family Emergency Safety Sheet",
    primary_bank_helpline: str = "1800-1234 / Official Card Back",
    family_contacts: list[dict] | None = None,
    layout: str = "poster",
) -> dict:
    clean_contacts = []
    for item in (family_contacts or []):
        name = (item.get("name") or "").strip()
        phone = (item.get("phone") or "").strip()
        if name or phone:
            clean_contacts.append(
                {
                    "name": name or "Family Member",
                    "relation": (item.get("relation") or "Trusted Contact").strip(),
                    "phone": phone or "Add Phone",
                }
            )

    if not clean_contacts:
        clean_contacts = [
            {"name": "Trusted Family Member 1", "relation": "Son / Daughter", "phone": "+91-98XXXXXXXX"},
            {"name": "Trusted Family Member 2", "relation": "Spouse / Relative", "phone": "+91-98XXXXXXXX"},
        ]

    now = datetime.now(timezone.utc)
    card_id = f"CARD-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
    selected_layout = "wallet" if (layout or "").strip().lower() == "wallet" else "poster"

    card = {
        "card_id": card_id,
        "layout": selected_layout,
        "generated_at": now.isoformat(),
        "household_label": (household_label or "Family Emergency Safety Sheet").strip(),
        "primary_bank_helpline": (primary_bank_helpline or "See Back of Bank Card").strip(),
        "helplines": OFFICIAL_HELPLINES,
        "red_flags": TOP_5_RED_FLAGS,
        "family_contacts": clean_contacts[:5],
    }

    return {
        "card": card,
        "poster_html": _render_poster_html(card),
        "wallet_html": _render_wallet_card_html(card),
    }