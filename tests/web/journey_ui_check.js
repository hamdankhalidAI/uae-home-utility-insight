// Exercise navigation and the upload state without sending bill data or starting a browser.
const fs = require('fs'),
  vm = require('vm'),
  assert = require('assert');
const html = fs.readFileSync(`${process.argv[2]}/index.html`, 'utf8');
class Element {
  constructor(id = '') {
    this.id = id;
    this.dataset = {};
    this.hidden = false;
    this.checked = false;
    this.value = '';
    this.files = [];
    this.events = {};
    this.attrs = {};
    this._html = '';
    this.textContent = '';
    this.open = false;
  }
  addEventListener(type, fn) {
    (this.events[type] ??= []).push(fn);
  }
  setAttribute(name, value) {
    this.attrs[name] = value;
  }
  removeAttribute(name) {
    delete this.attrs[name];
  }
  focus() {}
  click() {
    if (this.onclick) this.onclick();
    for (const fn of this.events.click || []) fn();
  }
  set innerHTML(value) {
    this._html = value;
    if (this.id === 'fields') {
      fields = {};
      for (const m of value.matchAll(/<input data-key="([^"]+)" value="([^"]*)"/g)) {
        let e = new Element();
        e.dataset.key = m[1];
        e.value = m[2];
        fields[m[1]] = e;
      }
    }
  }
  get innerHTML() {
    return this._html;
  }
}
const ids = {};
for (const m of html.matchAll(/\bid="([^"]+)"/g)) ids[m[1]] = new Element(m[1]);
const panels = [];
for (let n = 1; n <= 5; n++) {
  let e = ids['step-' + n];
  e.dataset.step = String(n);
  e.hidden = n !== 1;
  panels.push(e);
}
const nav = [];
for (let n = 1; n <= 5; n++) {
  let e = new Element();
  e.dataset.go = String(n);
  nav.push(e);
}
const extra = [];
for (const m of html.matchAll(/<button[^>]*data-go="([1-5])"[^>]*>/g)) {
  let e = new Element();
  e.dataset.go = m[1];
  extra.push(e);
}
let fields = {};
global.document = {
  getElementById: (id) => ids[id],
  querySelector: (sel) => {
    if (sel.startsWith('#')) return ids[sel.slice(1)];
    let m = sel.match(/\[data-key="([^"]+)"\]/);
    return m ? fields[m[1]] : null;
  },
  querySelectorAll: (sel) =>
    sel === '[data-step]'
      ? panels
      : sel === '.step-nav [data-go]'
        ? nav
        : sel === '[data-go]'
          ? [...nav, ...extra]
          : sel === '[data-key]'
            ? Object.values(fields)
            : [],
};
global.window = { scrollTo() {} };
const mockFields = {
  days: { value: '30', status: 'extracted' },
  electricity_consumption: { value: '1200', status: 'extracted' },
  water_consumption: { value: '60', status: 'uncertain' },
  current_charges: { value: '300', status: 'extracted' },
  period_start: { value: '01 JAN 2025', status: 'extracted' },
  period_end: { value: '31 JAN 2025', status: 'extracted' },
  location: { value: 'Example City, UAE', status: 'uncertain' },
};
global.fetch = async (path) => ({
  ok: true,
  json: async () =>
    path === '/extract'
      ? {
          fields: mockFields,
          checks: [{ label: 'total', status: 'match', detail: 'ok' }],
          text_found: true,
          extraction_mode: 'local',
          notice: 'Review the bill.',
        }
      : { checks: [] },
});
vm.runInThisContext(fs.readFileSync(`${process.argv[2]}/static/app.js`, 'utf8'));
(async () => {
  await ids.upload.onclick();
  assert.match(ids.message.textContent, /Choose a PDF/);
  ids.pdf.files = [{}];
  await ids.upload.onclick();
  assert.equal(ids['step-2'].hidden, false);
  assert.equal(ids['step-1'].hidden, true);
  assert.match(ids.statElectric.innerHTML, /1200/);
  assert.match(ids.reviewNotice.textContent, /uncertain/);
  nav[2].click();
  assert.equal(ids['step-3'].hidden, false);
  assert.equal(nav[2].attrs['aria-current'], 'step');
  await ids.weather.onclick();
  assert.match(ids.weatherResult.textContent, /confirm your location/i);
  nav[3].click();
  assert.equal(ids['step-4'].hidden, false);
  await ids.makePrototype.onclick();
  assert.match(ids.readingStatus.textContent, /confirm a location/i);
  nav[4].click();
  await ids.analyze.onclick();
  assert.match(ids.analysis.textContent, /load a CSV or create a simulation/i);
  console.log('Journey navigation and upload states passed');
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
