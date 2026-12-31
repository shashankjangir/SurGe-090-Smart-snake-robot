const {readAsset} = require('./asset-source.cjs');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const read = name => readAsset('generations/gen3-experimental-3d/backend/web_dashboard/' + name, 'utf8');
const panels = Array.from({length: 7}, () => ({classList: {add() {}, remove() {}}}));
let focused = null;
const tabs = panels.map((panel, index) => ({
  tabIndex: index === 0 ? 0 : -1,
  attributes: {'aria-controls': 'panel-' + index, 'aria-selected': String(index === 0)},
  classList: {add() {}, remove() {}},
  setAttribute(key, value) {this.attributes[key] = value;},
  getAttribute(key) {return this.attributes[key];},
  addEventListener(type, callback) {this[type] = callback;},
  focus() {focused = index;}, click() {focused = null; this.onclick();}
}));
const source = read('static/pages/gen3.js');
vm.runInNewContext(source.slice(source.indexOf('const consoleTabs'), source.indexOf('function syncHashTab()')), {
  document: {querySelectorAll: selector => selector === '.tab-btn' ? tabs : panels},
  $: id => panels[Number(id.split('-')[1])], window: {location: {}}, tabNavAnimated: null
});
function key(index, name, expected) {
  const event = {key: name, preventDefault() {this.prevented = true;}};
  tabs[index].keydown(event);
  assert.equal(focused, expected);
  assert.equal(event.prevented, true);
  tabs.forEach((tab, i) => {
    assert.equal(tab.tabIndex, i === expected ? 0 : -1);
    assert.equal(tab.attributes['aria-selected'], String(i === expected));
  });
}
key(0, 'ArrowLeft', 6);
key(6, 'ArrowRight', 0);
key(0, 'End', 6);
key(6, 'Home', 0);
tabs[2].click();
assert.equal(tabs[2].tabIndex, 0);
assert.equal(tabs[0].tabIndex, -1);
const html = read('templates/pages/gen3.html');
assert(html.includes('<section class="canvas-container" id="sim-canvas-hub" aria-label="Simulation viewport">'));
assert.equal((html.match(/<main[\s>]/g) || []).length, 1);
assert.equal((html.match(/role="tab" tabindex="0"/g) || []).length, 1);
assert.equal((html.match(/role="tab" tabindex="-1"/g) || []).length, panels.length - 1);
for (const template of ['gen3']) {
  const markup = read('templates/pages/' + template + '.html');
  assert(!markup.includes('id="login-password"'));
}
console.log('Keyboard navigation: tab wrap/Home/End/click, editable/modifier guards, collapsed focus and one main landmark passed');
