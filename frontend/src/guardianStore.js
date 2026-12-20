const CONTACTS_KEY = 'kshemos.guardian-demo.contacts';
const ALERTS_KEY = 'kshemos.guardian-demo.alerts';
const TOKEN_KEY = 'kshemos.citizen-api-token';
const API_BASE = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

function readDemo(key) {
    try {
        return JSON.parse(localStorage.getItem(key) || '[]');
    } catch {
        return [];
    }
}

export function getGuardianToken() {
    return sessionStorage.getItem(TOKEN_KEY) || '';
}

export function setGuardianToken(token) {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    else sessionStorage.removeItem(TOKEN_KEY);
}

async function request(path, method = 'GET', payload) {
    const token = getGuardianToken();
    const response = await fetch(`${API_BASE}/api/guardian${path}`, {
        method,
        headers: {
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            'Content-Type': 'application/json',
        },
        body: payload === undefined ? undefined : JSON.stringify(payload),
    });
    if (!response.ok) {
        const err = await response.json().catch(() => ({}));
        throw new Error(err.detail || `Guardian service request failed (${response.status}).`);
    }
    return response.json();
}

/*
 * Exchange a presented credential (supervisor/officer bearer or pasted
 * citizen token) for a short-lived citizen JWT via POST /api/auth/token.
 * The guardian gate requires role "citizen"; raw officer tokens get 403.
 * On success the JWT replaces the stored guardian token.
 */
export async function exchangeCitizenToken(credential) {
    const presented = String(credential || '').trim();
    if (!presented) throw new Error('A credential is required to obtain a citizen token.');
    const response = await fetch(`${API_BASE}/api/auth/token`, {
        method: 'POST',
        headers: {
            Authorization: `Bearer ${presented}`,
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({ subject: 'citizen-guardian', role: 'citizen' }),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok || !body.access_token) {
        throw new Error(body.detail || `Citizen token exchange failed (${response.status}).`);
    }
    setGuardianToken(body.access_token);
    return body.access_token;
}

export async function fetchGuardians() {
    return getGuardianToken()
        ? { guardians: await request('/contacts'), mode: 'backend' }
        : { guardians: readDemo(CONTACTS_KEY), mode: 'local' };
}

export async function addGuardianContact({ name, relation, phone, channel }) {
    const payload = { name: name.trim(), relation: relation.trim(), phone: phone.trim(), channel };
    if (!payload.name || !payload.phone) throw new Error('Guardian name and phone number are required.');
    if (getGuardianToken()) {
        return { guardian: await request('/contacts', 'POST', payload), mode: 'backend' };
    }
    const guardian = { ...payload, guardian_id: crypto.randomUUID() };
    localStorage.setItem(CONTACTS_KEY, JSON.stringify([...readDemo(CONTACTS_KEY), guardian]));
    return { guardian, mode: 'local' };
}

export async function deleteGuardianContact(id) {
    if (getGuardianToken()) {
        await request(`/contacts/${encodeURIComponent(id)}`, 'DELETE');
    } else {
        localStorage.setItem(CONTACTS_KEY, JSON.stringify(readDemo(CONTACTS_KEY)
            .filter((guardian) => guardian.guardian_id !== id)));
    }
}

export async function dispatchSilentSosAlert({ scamScore, callerClaims, callerNumber, region, notes }) {
    const payload = {
        scam_score: Math.round(Math.max(0, Math.min(100, Number(scamScore) || 0))),
        caller_claims: callerClaims.trim() || 'Unspecified authority impersonation',
        caller_number: callerNumber.trim() || null,
        region: region.trim() || 'National',
        notes: notes.trim() || null,
    };
    if (getGuardianToken()) {
        return { alert: await request('/sos', 'POST', payload), mode: 'backend' };
    }
    const alert = {
        alert_id: crypto.randomUUID(),
        timestamp: new Date().toISOString(),
        mode: 'simulation',
        guardians_notified: readDemo(CONTACTS_KEY).map(({ guardian_id, name, channel }) => ({
            guardian_id, name, channel, delivery_status: 'simulation',
        })),
    };
    localStorage.setItem(ALERTS_KEY, JSON.stringify([alert, ...readDemo(ALERTS_KEY)].slice(0, 25)));
    return { alert, mode: 'local' };
}

export async function fetchSosHistory() {
    return getGuardianToken() ? (await request('/alerts')).alerts : readDemo(ALERTS_KEY);
}

export async function refreshSosAlert(id, retry = false) {
    if (!getGuardianToken()) {
        throw new Error('Connect a guardian token first, then retry.');
    }
    return request(`/alerts/${encodeURIComponent(id)}${retry ? '/retry' : ''}`, retry ? 'POST' : 'GET');
}
