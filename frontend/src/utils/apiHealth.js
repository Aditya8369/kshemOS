export async function checkApiHealth(baseUrl, fetchImpl = globalThis.fetch) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);

  try {
    const response = await fetchImpl(
      `${baseUrl.replace(/\/+$/, '')}/`,
      { signal: controller.signal }
    );

    if (!response.ok) return false;

    const payload = await response.json();
    return payload.status === 'ok';
  } catch {
    return false;
  } finally {
    clearTimeout(timeout);
  }
}
