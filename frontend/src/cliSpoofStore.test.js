import { describe, it } from 'node:test';
import assert from 'node:assert';
import {
  verifyTelephonyRouteLocally,
  verifyCliRouteApi,
  MANDATORY_WARNING_BANNER,
  DEMO_CALL_PRESETS,
} from './cliSpoofStore.js';

describe('SIM Box & Spoofed Calling Line Identification (CLI) Detection Engine Store', () => {
  it('flags international call masquerading as Mumbai Police Commissionerate with mandatory warning banner', () => {
    const preset = DEMO_CALL_PRESETS.find((p) => p.key === 'mumbai-police-cambodia-spoof');
    assert.ok(preset, 'Preset should exist');

    const result = verifyTelephonyRouteLocally(preset.data);

    assert.ok(result.verification_id.startsWith('CLI-VERIF-'));
    assert.strictEqual(result.claimed_cli, '+91 22 2262 0111');
    assert.strictEqual(result.is_spoofed, true);
    assert.strictEqual(result.threat_tier, 'CRITICAL');
    assert.ok(result.carrier_legitimacy_score <= 35);

    // Verify Mandatory Warning Banner
    assert.strictEqual(result.warning_banner, MANDATORY_WARNING_BANNER);
    assert.ok(result.warning_banner.includes('Warning: Official law enforcement agencies never place summons'));

    // Check TRAI Circle
    assert.strictEqual(result.trai_circle_info.circle_code, 'MH');
    assert.strictEqual(result.trai_circle_info.is_known_government_police_number, true);
    assert.ok(result.trai_circle_info.verified_department.includes('Mumbai Police'));

    // Verify Anomaly Flags
    const flagTypes = result.anomaly_flags.map((f) => f.flag_type);
    assert.ok(flagTypes.includes('OFFSHORE_VOIP_INGRESS'));
    assert.ok(flagTypes.includes('SIMBOX_USER_AGENT_SIGNATURE'));
    assert.ok(flagTypes.includes('HIGH_LATENCY_GREY_ROUTE'));

    // Verify Forwarded to Officer Telecom Triage
    assert.strictEqual(result.forwarded_to_telecom_triage, true);
    assert.ok(result.ingress_point_id);
  });

  it('detects Mewat SIM Box gateway spoofing CBI New Delhi', () => {
    const preset = DEMO_CALL_PRESETS.find((p) => p.key === 'cbi-mewat-simbox-spoof');
    const result = verifyTelephonyRouteLocally(preset.data);

    assert.strictEqual(result.is_spoofed, true);
    assert.strictEqual(result.threat_tier, 'CRITICAL');
    assert.strictEqual(result.route_telemetry.is_simbox_gateway, true);
    assert.ok(result.route_telemetry.gateway_model.includes('DINSTAR'));

    // TRAI Delhi Circle
    assert.strictEqual(result.trai_circle_info.circle_code, 'DL');
    assert.strictEqual(result.trai_circle_info.is_known_government_police_number, true);
  });

  it('flags WhatsApp VoIP call claiming to be Supreme Court or Police', () => {
    const preset = DEMO_CALL_PRESETS.find((p) => p.key === 'whatsapp-supreme-court-voip');
    const result = verifyTelephonyRouteLocally(preset.data);

    assert.strictEqual(result.is_spoofed, true);
    assert.strictEqual(result.threat_tier, 'CRITICAL');
    const flagTypes = result.anomaly_flags.map((f) => f.flag_type);
    assert.ok(flagTypes.includes('UNOFFICIAL_VOIP_PROTOCOL'));
  });

  it('verifies legitimate domestic PSTN fixed-line call with high carrier legitimacy', () => {
    const preset = DEMO_CALL_PRESETS.find((p) => p.key === 'legitimate-domestic-call');
    const result = verifyTelephonyRouteLocally(preset.data);

    assert.strictEqual(result.is_spoofed, false);
    assert.strictEqual(result.threat_tier, 'VERIFIED_LEGITIMATE');
    assert.ok(result.carrier_legitimacy_score >= 85);
    assert.strictEqual(result.forwarded_to_telecom_triage, false);
    assert.strictEqual(result.anomaly_flags.length, 0);
  });

  it('sends backend-shaped payload and maps the backend response for the view', async () => {
    const backendResponse = {
      verification_id: 'CLI-VERIF-TEST',
      call_id: 'CALL-1',
      claimed_cli: '+91 22 2262 0111',
      normalized_cli: '912222620111',
      claimed_entity: 'Mumbai Police Commissionerate HQ',
      is_spoofed: true,
      spoof_confidence: 0.92,
      threat_tier: 'CRITICAL',
      carrier_legitimacy_score: 22.5,
      trai_circle_info: {
        circle_code: '022',
        circle_name: 'Mumbai',
        operator: 'BSNL',
        number_type: 'Official Landline / STD Fixed',
        is_known_government_police_number: true,
        verified_department: 'Mumbai Police Commissionerate HQ',
      },
      route_telemetry: {
        detected_ingress_country: 'Cambodia',
        is_international_ingress: true,
        is_simbox_gateway: false,
        gateway_model: null,
        audio_latency_ms: 310,
        packet_jitter_ms: 55,
        packet_loss_pct: 1.2,
        latency_assessment: 'Excessive (Overseas Relay)',
        jitter_assessment: 'Elevated (SIM Box Jitter)',
      },
      anomaly_flags: [
        {
          flag_type: 'OFFSHORE_ROUTING',
          severity: 'CRITICAL',
          description: 'Offshore ingress',
          statutory_reference: 'TRAI Reg 14',
        },
      ],
      warning_banner: 'CRITICAL ALERT',
      recommended_action: 'DO NOT COMPLY',
      forwarded_to_telecom_triage: true,
      ingress_point_id: 'TELCO-TRG-TEST',
      verified_at: '2026-12-12T00:00:00Z',
    };

    const originalFetch = globalThis.fetch;
    let sentBody;
    globalThis.fetch = async (url, options) => {
      sentBody = JSON.parse(options.body);
      return { ok: true, json: async () => backendResponse };
    };

    try {
      const result = await verifyCliRouteApi({
        caller_cli: '+91 22 2262 0111',
        ingress_ip: '185.220.101.45',
        originating_country: 'IN',
        signaling_protocol: 'SIP',
        sip_from_header: 'x',
        sip_p_asserted_identity: 'y',
        sip_user_agent: 'Dinstar',
        latency_ms: 310,
        jitter_ms: 55,
        packet_loss_pct: 1.2,
        audio_codec: 'G711',
        stated_agency: 'Mumbai Police Commissionerate HQ',
        stated_arrest_threat: 'yes',
      });

      // Request translated to backend model field names
      assert.equal(sentBody.claimed_cli, '+91 22 2262 0111');
      assert.equal(sentBody.claimed_entity, 'Mumbai Police Commissionerate HQ');
      assert.equal(sentBody.carrier_ingress_ip, '185.220.101.45');
      assert.equal(sentBody.audio_latency_ms, 310);
      assert.equal(sentBody.packet_jitter_ms, 55);
      assert.equal(sentBody.sip_headers.from_header, 'x');
      assert.equal(sentBody.sip_headers.p_asserted_identity, 'y');
      assert.equal(sentBody.sip_headers.user_agent, 'Dinstar');

      // Response mapped to the view's superset shape
      assert.equal(result.summary_verdict, 'CRITICAL ALERT');
      assert.equal(result.confidence_score, 0.92);
      assert.equal(result.latency_ms, 310);
      assert.equal(result.jitter_ms, 55);
      assert.equal(result.trai_circle_detected.circle_name, 'Mumbai');
      assert.equal(result.trai_circle_detected.std_code, '022');
      assert.equal(result.anomalies.length, 1);
      assert.equal(result.anomalies[0].statutory_citation, 'TRAI Reg 14');
      assert.equal(result.impersonated_agency.official_name, 'Mumbai Police Commissionerate HQ');
      assert.equal(result.ingress_classification, 'OFFSHORE_VOIP_TRUNK');
      assert.deepEqual(result.investigative_recommendations, ['DO NOT COMPLY']);
      // Backend fields preserved
      assert.equal(result.is_spoofed, true);
      assert.equal(result.threat_tier, 'CRITICAL');
    } finally {
      globalThis.fetch = originalFetch;
    }
  });
});

