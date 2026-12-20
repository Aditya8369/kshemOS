export const REGION_COORDS = {
    Pune: { state: "Maharashtra", lat: 18.5204, lng: 73.8567, officers_on_duty: 6 },
    Mumbai: { state: "Maharashtra", lat: 19.076, lng: 72.8777, officers_on_duty: 9 },
    Bengaluru: { state: "Karnataka", lat: 12.9716, lng: 77.5946, officers_on_duty: 7 },
    "Delhi NCR": { state: "Delhi", lat: 28.6139, lng: 77.209, officers_on_duty: 8 },
    Hyderabad: { state: "Telangana", lat: 17.385, lng: 78.4867, officers_on_duty: 5 },
    Jaipur: { state: "Rajasthan", lat: 26.9124, lng: 75.7873, officers_on_duty: 3 },
};

export const TYPOLOGY_LABELS = {
    digital_arrest: "Digital Arrest",
    customs_parcel: "Customs Parcel",
    upi_collect_lure: "UPI Collect Lure",
    kyc_sim_block: "KYC / SIM Block",
    investment_task: "Investment / Task",
};

export const SEED_HEATMAP_EVENTS = [
    { region: "Pune", typology: "digital_arrest", hours_ago: 0.4, loss_inr: 245000 },
    { region: "Pune", typology: "digital_arrest", hours_ago: 0.9, loss_inr: 180000 },
    { region: "Pune", typology: "digital_arrest", hours_ago: 1.3, loss_inr: 310000 },
    { region: "Pune", typology: "customs_parcel", hours_ago: 1.7, loss_inr: 95000 },
    { region: "Pune", typology: "digital_arrest", hours_ago: 2.2, loss_inr: 150000 },
    { region: "Pune", typology: "upi_collect_lure", hours_ago: 8.5, loss_inr: 24000 },
    { region: "Pune", typology: "digital_arrest", hours_ago: 14.0, loss_inr: 120000 },
    { region: "Mumbai", typology: "upi_collect_lure", hours_ago: 0.6, loss_inr: 65000 },
    { region: "Mumbai", typology: "digital_arrest", hours_ago: 1.4, loss_inr: 520000 },
    { region: "Mumbai", typology: "investment_task", hours_ago: 2.8, loss_inr: 190000 },
    { region: "Mumbai", typology: "kyc_sim_block", hours_ago: 7.0, loss_inr: 42000 },
    { region: "Mumbai", typology: "digital_arrest", hours_ago: 11.5, loss_inr: 280000 },
    { region: "Mumbai", typology: "customs_parcel", hours_ago: 18.0, loss_inr: 110000 },
    { region: "Bengaluru", typology: "customs_parcel", hours_ago: 0.3, loss_inr: 340000 },
    { region: "Bengaluru", typology: "customs_parcel", hours_ago: 0.8, loss_inr: 215000 },
    { region: "Bengaluru", typology: "customs_parcel", hours_ago: 1.5, loss_inr: 410000 },
    { region: "Bengaluru", typology: "digital_arrest", hours_ago: 2.1, loss_inr: 275000 },
    { region: "Bengaluru", typology: "investment_task", hours_ago: 3.2, loss_inr: 160000 },
    { region: "Bengaluru", typology: "customs_parcel", hours_ago: 12.0, loss_inr: 130000 },
    { region: "Delhi NCR", typology: "kyc_sim_block", hours_ago: 1.1, loss_inr: 88000 },
    { region: "Delhi NCR", typology: "digital_arrest", hours_ago: 2.6, loss_inr: 390000 },
    { region: "Delhi NCR", typology: "upi_collect_lure", hours_ago: 5.4, loss_inr: 31000 },
    { region: "Delhi NCR", typology: "investment_task", hours_ago: 9.8, loss_inr: 220000 },
    { region: "Hyderabad", typology: "investment_task", hours_ago: 0.7, loss_inr: 145000 },
    { region: "Hyderabad", typology: "digital_arrest", hours_ago: 3.5, loss_inr: 205000 },
    { region: "Hyderabad", typology: "upi_collect_lure", hours_ago: 15.0, loss_inr: 19500 },
    { region: "Jaipur", typology: "upi_collect_lure", hours_ago: 0.5, loss_inr: 48000 },
    { region: "Jaipur", typology: "upi_collect_lure", hours_ago: 1.2, loss_inr: 62000 },
    { region: "Jaipur", typology: "kyc_sim_block", hours_ago: 2.0, loss_inr: 39000 },
    { region: "Jaipur", typology: "upi_collect_lure", hours_ago: 16.5, loss_inr: 25000 },
];

export function computeHeatmapLocally(windowHours = 6, extraEvents = []) {
    const boundedWindow = Math.max(1, Math.min(48, Number(windowHours) || 6));
    const events = [...SEED_HEATMAP_EVENTS, ...extraEvents];
    const typologies = Object.keys(TYPOLOGY_LABELS);

    const buckets = {};
    for (const [region, meta] of Object.entries(REGION_COORDS)) {
        const breakdown = {};
        for (const t of typologies) breakdown[t] = 0;
        buckets[region] = {
            region,
            state: meta.state,
            lat: meta.lat,
            lng: meta.lng,
            officers_on_duty: meta.officers_on_duty,
            active_count: 0,
            baseline_count: 0,
            total_loss_inr: 0,
            typology_counts: breakdown,
        };
    }

    for (const ev of events) {
        const bucket = buckets[ev.region];
        if (!bucket) continue;
        if (ev.hours_ago <= boundedWindow) {
            bucket.active_count += 1;
            bucket.total_loss_inr += Number(ev.loss_inr || 0);
            if (ev.typology in bucket.typology_counts) {
                bucket.typology_counts[ev.typology] += 1;
            }
        } else if (ev.hours_ago <= boundedWindow * 4) {
            bucket.baseline_count += 1;
        }
    }

    const clusters = [];
    const surgeAlerts = [];

    for (const data of Object.values(buckets)) {
        const active = data.active_count;
        const baselineAvg = Math.max(0.5, data.baseline_count / 3);
        const velocityPerHour = Number((active / boundedWindow).toFixed(2));
        const surgeMultiplier = Number((active / baselineAvg).toFixed(2));
        const loadPerOfficer = Number(
            (active / Math.max(1, data.officers_on_duty)).toFixed(2)
        );

        let dominantTypology = typologies[0];
        let topCount = -1;
        for (const [t, c] of Object.entries(data.typology_counts)) {
            if (c > topCount) {
                topCount = c;
                dominantTypology = t;
            }
        }

        const intensity = Math.min(
            100,
            Math.round(
                active * 14 +
                Math.max(0, (surgeMultiplier - 1) * 18) +
                loadPerOfficer * 15
            )
        );

        let alertLevel = "normal";
        if (surgeMultiplier >= 2.2 || intensity >= 75) {
            alertLevel = "critical_surge";
        } else if (surgeMultiplier >= 1.5 || intensity >= 48) {
            alertLevel = "elevated_spike";
        }

        clusters.push({
            region: data.region,
            state: data.state,
            lat: data.lat,
            lng: data.lng,
            officers_on_duty: data.officers_on_duty,
            active_incidents: active,
            velocity_per_hour: velocityPerHour,
            surge_multiplier: surgeMultiplier,
            load_per_officer: loadPerOfficer,
            total_loss_inr: Math.round(data.total_loss_inr),
            dominant_typology: dominantTypology,
            typology_breakdown: data.typology_counts,
            heat_intensity: intensity,
            alert_level: alertLevel,
        });

        if (alertLevel !== "normal") {
            surgeAlerts.push({
                alert_id: `SRG-${data.region.slice(0, 3).toUpperCase()}-${boundedWindow}H`,
                region: data.region,
                severity: alertLevel === "critical_surge" ? "critical" : "high",
                dominant_typology: dominantTypology,
                surge_multiplier: surgeMultiplier,
                velocity_per_hour: velocityPerHour,
                recommended_action: `Deploy +${Math.max(
                    1,
                    Math.round(loadPerOfficer)
                )} rapid-response officers in ${data.region} for ${(
                    TYPOLOGY_LABELS[dominantTypology] || dominantTypology
                ).toLowerCase()} triage.`,
            });
        }
    }

    clusters.sort((a, b) => b.heat_intensity - a.heat_intensity);
    surgeAlerts.sort((a, b) => b.surge_multiplier - a.surge_multiplier);

    return {
        generated_at: new Date().toISOString(),
        window_hours: boundedWindow,
        total_active_incidents: clusters.reduce(
            (sum, c) => sum + c.active_incidents,
            0
        ),
        total_window_loss_inr: clusters.reduce(
            (sum, c) => sum + c.total_loss_inr,
            0
        ),
        surge_alert_count: surgeAlerts.length,
        surge_alerts: surgeAlerts,
        clusters,
    };
}