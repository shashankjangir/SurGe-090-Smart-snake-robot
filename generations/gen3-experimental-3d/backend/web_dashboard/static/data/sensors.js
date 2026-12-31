'use strict';

// Requests of the Sensors page.
const SensorsApi = (() => {
  async function send(path, body) {
    const response = await fetch(`/api/sensors${path}`, body && {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'The request failed');
    return data;
  }
  return {state: () => send(''), ports: () => send('/ports'), connect: port => send('/connect', {port}),
    disconnect: () => send('/disconnect', {}), straight: () => send('/straight', {}), record: on => send('/record', {on})};
})();
