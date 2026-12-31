'use strict';

function gen3RequestId() {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  // getRandomValues also works when the local network dashboard is served over HTTP.
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('');
}
async function api(path, body, method = 'POST', signal) {
  if (method === 'POST' && (path === 'start' || path === 'center')) {
    body = { ...body, request_id: body?.request_id || gen3RequestId() };
  }
  if (path === 'start' && body?.execution === 'hardware' && !body.port) throw new Error('Select the transmitter port before starting hardware.');
  const headers = {};
  const options = { method, headers, signal };
  if (body !== undefined && method !== 'GET') {
    headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  const request = fetch('/api/gen3/' + path, options);
  const res = await (method !== 'GET' && globalThis.SurgeBusy ? globalThis.SurgeBusy.track(request) : request);
  const data = await res.json().catch(error => {
    if (signal?.aborted || res.ok && path === 'status') throw error;
    return {};
  });
  if (!res.ok) throw new Error(data.error || 'Request failed');
  return data;
}
