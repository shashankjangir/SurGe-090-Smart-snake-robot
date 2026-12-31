'use strict';

// Requests of the old PyBullet simulation only.
const OldPybulletApi = (() => {
  async function send(path, body) {
    const response = await fetch(`/api/old/pybullet${path}`, body && {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'The request failed');
    return data;
  }
  return {status: () => send(''), start: settings => send('/start', settings), stop: () => send('/stop', {})};
})();
