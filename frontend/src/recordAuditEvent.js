async function rejectionMessage(res) {
    const { detail } = await res.json().catch(() => ({}));
    const reason = Array.isArray(detail)
        ? detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join("; ")
        : detail;
    return `Event not saved (${res.status})${reason ? `: ${reason}` : ""}`;
}

// The browser ledger is used only without a backend URL or when the server
// cannot be reached, never after the server has answered.
export async function recordAuditEvent({
    apiBase,
    incidentId,
    event,
    appendLocal,
    fetchImpl = fetch,
}) {
    if (apiBase) {
        const url = `${apiBase}/api/audit/${encodeURIComponent(incidentId)}`;
        let res;
        try {
            res = await fetchImpl(`${url}/events`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(event),
            });
        } catch {
            res = null;
        }

        if (res) {
            if (!res.ok) return { error: await rejectionMessage(res) };
            try {
                const refreshed = await fetchImpl(url);
                if (refreshed.ok) {
                    return { bundle: await refreshed.json(), engineMode: "backend" };
                }
            } catch {
                // Reported below
            }
            return {
                error: "Event saved, but the timeline could not be reloaded. Do not add it again.",
            };
        }
    }

    return { bundle: await appendLocal(incidentId, event), engineMode: "local" };
}
