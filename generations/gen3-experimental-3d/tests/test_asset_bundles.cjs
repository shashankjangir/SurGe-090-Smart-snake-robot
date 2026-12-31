const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const web = path.resolve(__dirname, '../backend/web_dashboard');

const shared = fs.readFileSync(path.join(web, 'templates/components/dashboard-scripts.html'), 'utf8');
for (const name of ['gen3.html', 'phone.html']) {
  const html = fs.readFileSync(path.join(web, 'templates/pages', name), 'utf8')
    .replace("{% include 'components/dashboard-scripts.html' %}", shared);
  const assets = [...html.matchAll(/(?:src|href)="\/static\/([^"?]+\.(?:js|css))(?:\?[^\"]*)?"/g)].map(m => m[1]);
  assert.equal(new Set(assets).size, assets.length, `${name} loads each asset once`);
  for (const asset of assets) assert(fs.existsSync(path.join(web, 'static', asset)), `${name}: missing ${asset}`);
  const scripts = [...html.matchAll(/<script src="\/static\/([^"?]+)\?[^\"]*"([^>]*)><\/script>/g)];
  for (const [, asset] of scripts) {
    if (!asset.startsWith('vendor/')) new vm.Script(fs.readFileSync(path.join(web, 'static', asset), 'utf8'), {filename: asset});
  }
  function before(dependency, consumer) {
    assert(assets.includes(dependency) && assets.includes(consumer) &&
      assets.indexOf(dependency) < assets.indexOf(consumer), `${name}: ${dependency} must load before ${consumer}`);
  }
  if (name === 'phone.html') {
    before('data/browser-preferences.js', 'pages/phone.js');
    assert(scripts.every(m => m[2].includes('defer')));
    continue;
  }
  assert(scripts.every(m => m[2].includes('defer')), 'Dashboard scripts run after parsing, in order');
  before('data/browser-preferences.js', 'components/announcement-ticker.js');
  if (name === 'gen3.html') {
    before('gen3.css', 'components.css');
    before('data/gen3-api.js', 'data/gen3-records.js');
    before('data/gen3-records.js', 'pages/gen3-calibration.js');
    before('pages/gen3.js', 'pages/gen3-gait-settings.js');
    before('pages/gen3-ports.js', 'pages/gen3-status.js');
    before('pages/gen3-joints.js', 'pages/gen3-status.js');
    before('pages/gen3-gait-presets.js', 'pages/gen3-status.js');
    before('pages/gen3-run-journal.js', 'pages/gen3-status.js');
    before('components/controller-input.js', 'pages/gen3-gamepad.js');
    before('vendor/three-r128.min.js', 'pages/gen3-sim.js');
  }
}
console.log('Dashboard scripts parse and templates load each asset once in dependency order');
