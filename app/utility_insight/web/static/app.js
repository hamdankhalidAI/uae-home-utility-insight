let raw = {};
const esc = (s) =>
  String(s ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const label = (s) => s.replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase());
function showChecks(checks) {
  let mismatch = checks.filter((c) => c.status === 'mismatch').length;
  let review = checks.filter((c) => c.status === 'needs review').length;
  el('reviewBadge').textContent = mismatch
    ? `${mismatch} MISMATCH${mismatch === 1 ? '' : 'ES'}`
    : review
      ? `${review} TO REVIEW`
      : 'CHECKS MATCH';
  document.querySelector('#checks').innerHTML = checks
    .map(
      (c) =>
        `<p><strong class="${esc(c.status)}">${esc(c.status.toUpperCase())}</strong> — ${esc(label(c.label))}<br><small>${esc(c.detail)}</small></p>`,
    )
    .join('');
}
document.querySelector('#upload').onclick = async () => {
  let f = document.querySelector('#pdf').files[0];
  if (!f) {
    document.querySelector('#message').textContent = 'Choose a PDF bill before continuing.';
    document.querySelector('#message').className = 'status error';
    return;
  }
  document.querySelector('#message').textContent = 'Reading your bill. This may take a moment…';
  document.querySelector('#message').className = 'status';
  el('upload').disabled = true;
  try {
    let r = await fetch('/extract', { method: 'POST', body: f });
    let d = await r.json();
    if (!r.ok) throw Error(d.error);
    raw = d.fields;
    readings = [];
    el('events').textContent = '';
    el('resultGraphLinks').textContent = '';
    el('analysis').textContent = '';
    el('weatherResult').textContent = '';
    el('readingResultHint').textContent =
      'Load meter readings or create a simulation to see usage patterns.';
    document.querySelector('#fields').innerHTML = Object.entries(raw)
      .map(
        ([k, v]) =>
          `<tr><td>${esc(label(k))}</td><td><input data-key="${esc(k)}" value="${esc(v.value)}" aria-label="${esc(label(k))}"></td><td><small>${esc(v.status)}${v.page ? ' · page ' + v.page : ''}\nOriginal: ${esc(v.value ?? '—')}\n${esc(v.evidence ?? 'No supporting text found.')}</small></td></tr>`,
      )
      .join('');
    document.querySelector('#results').hidden = false;
    document.querySelector('#message').textContent = d.text_found
      ? d.extraction_mode + ' extraction complete. ' + d.notice
      : 'No text layer found. This bill may require OCR or manual entry.';
    showChecks(d.checks);
    let uncertain = Object.values(raw).filter((v) =>
      ['missing', 'uncertain', 'unavailable'].includes(v.status),
    ).length;
    el('reviewNotice').textContent =
      (d.text_found ? d.notice : 'Some bill text could not be read.') +
      (uncertain
        ? ' ' +
          uncertain +
          ' fields are missing, uncertain or unavailable; check the evidence below.'
        : '');
    updateOverview();
    el('fields').addEventListener('input', updateOverview);
    el('place').value = billValue('location');
    el('locationConfirmed').checked = false;
    el('copyBill').click();
    el('adviceResult').textContent = '';
    el('adviceStatus').textContent = '';
    el('aiEmpty').hidden = false;
    setStep(2);
  } catch (e) {
    document.querySelector('#message').textContent = e.message;
    document.querySelector('#message').className = 'status error';
  } finally {
    el('upload').disabled = false;
  }
};
document.querySelector('#check').onclick = async () => {
  let data = {};
  document.querySelectorAll('[data-key]').forEach((e) => (data[e.dataset.key] = e.value));
  let r = await fetch('/reconcile', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  showChecks((await r.json()).checks);
};

let readings = [];
const el = (id) => document.getElementById(id);
function setStep(step) {
  document.querySelectorAll('[data-step]').forEach((panel) => {
    panel.hidden = Number(panel.dataset.step) !== step;
  });
  document.querySelectorAll('.step-nav [data-go]').forEach((button) => {
    if (Number(button.dataset.go) === step) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  });
  window.scrollTo({ top: 0, behavior: 'smooth' });
  let heading = el('title-' + step);
  heading.setAttribute('tabindex', '-1');
  heading.focus({ preventScroll: true });
}
document.querySelectorAll('[data-go]').forEach((button) =>
  button.addEventListener('click', () => {
    let next = Number(button.dataset.go);
    if (next === 3 && !el('step-2').hidden && Object.keys(raw).length) {
      el('copyBill').click();
      let reviewed = billValue('location');
      if (reviewed && reviewed !== el('place').value) {
        el('place').value = reviewed;
        el('locationConfirmed').checked = false;
      }
    }
    setStep(next);
  }),
);
for (const id of ['realChoice', 'simulationChoice'])
  el(id).addEventListener('toggle', () => {
    if (el(id).open) el(id === 'realChoice' ? 'simulationChoice' : 'realChoice').open = false;
  });
el('csvHelpLink').addEventListener('click', () => {
  el('csv-help').open = true;
});
async function post(path, data) {
  let r = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  let d = await r.json();
  if (!r.ok) throw Error(d.error);
  return d;
}
function status(msg) {
  el('readingStatus').textContent = msg;
}
function billValue(key) {
  return document.querySelector(`[data-key="${key}"]`)?.value || '';
}
function isoBillDate(s) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s + 'T00:00:00+04:00';
  let m = s.match(/^(\d{1,2})\s+([A-Za-z]{3})\s+(\d{2}|\d{4})$/);
  if (!m) return '';
  let months = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
  let month = months.indexOf(m[2].toLowerCase());
  if (month < 0) return '';
  let year = m[3].length === 2 ? '20' + m[3] : m[3];
  return `${year}-${String(month + 1).padStart(2, '0')}-${m[1].padStart(2, '0')}T00:00:00+04:00`;
}
function updateOverview() {
  let display = (key, unit) => {
    let v = billValue(key);
    return v ? `${esc(v)}${unit ? ` <small>${esc(unit)}</small>` : ''}` : '—';
  };
  el('statDays').innerHTML = display('days', 'days');
  el('statElectric').innerHTML = display('electricity_consumption', 'kWh');
  el('statWater').innerHTML = display('water_consumption', 'm³');
  el('statCharges').innerHTML = display('current_charges', 'AED');
  el('statPeriod').textContent =
    [billValue('period_start'), billValue('period_end')].filter(Boolean).join(' – ') ||
    'Review your bill details';
  el('overviewBadge').textContent =
    'Your bill summary is ready. Check any values that need review.';
}
el('copyBill').onclick = () => {
  el('simStart').value = isoBillDate(billValue('period_start'));
  el('simEnd').value = isoBillDate(billValue('period_end'));
  el('simElec').value = billValue('electricity_consumption').replaceAll(',', '');
  el('simWater').value = billValue('water_consumption').replaceAll(',', '');
  el('periodDays').value = billValue('days');
  let billEnd = el('simEnd').value.slice(0, 10);
  if (billEnd) {
    let end = new Date(billEnd + 'T00:00:00Z');
    let last = new Date(end.getTime() - 86400000);
    let first = new Date(end.getTime() - 7 * 86400000);
    el('weatherStart').value = first.toISOString().slice(0, 10);
    el('weatherEnd').value = last.toISOString().slice(0, 10);
  }
  status('Your bill values are ready. Choose real readings or create a simulation.');
};
function loaded(d, source) {
  readings = d.readings;
  let events = readings.filter((r) => r.event);
  status(`${source}: ${readings.length} hourly intervals. ${(d.issues || []).join(' ')}`);
  el('events').textContent = events.length
    ? 'SIMULATED injected events: ' +
      [...new Set(events.map((r) => r.event))]
        .map((e) => e + ' (' + events.filter((r) => r.event === e).length + ' intervals)')
        .join(', ') +
      '.'
    : '';
  el('analysis').textContent = '';
  el('weatherResult').textContent = '';
  el('resultGraphLinks').textContent = '';
  el('readingResultHint').textContent = 'Readings are ready to analyze.';
  el('adviceResult').textContent = '';
  el('adviceStatus').textContent = '';
  el('aiEmpty').hidden = false;
}
el('makePrototype').onclick = async () => {
  if (!el('locationConfirmed').checked) {
    status('Go back to Location & weather and confirm a location before creating a simulation.');
    return;
  }
  status('Creating your simulated week and fetching weather…');
  try {
    let d = await post('/readings/prototype', {
      end: el('simEnd').value,
      days: el('periodDays').value,
      electricity: el('simElec').value,
      water: el('simWater').value,
      scenario: el('scenario').value,
      latitude: el('lat').value,
      longitude: el('lon').value,
      timezone: el('tz').value,
      confirmed: el('locationConfirmed').checked,
      garden: el('garden').checked,
    });
    loaded(d, 'SIMULATED PROTOTYPE');
    status(
      'Created ' +
        d.files.join(', ') +
        ' in the project folder. Edit and upload the test CSV to use your changes. Weather: ' +
        d.weather_source,
    );
    let links = `<p><a target="_blank" rel="noopener" href="/charts/${encodeURIComponent(d.files[3].split('/').pop())}">View overview chart</a> · <a target="_blank" rel="noopener" href="/charts/${encodeURIComponent(d.files[4].split('/').pop())}">View detailed hourly grids</a> · <a target="_blank" rel="noopener" href="/charts/${encodeURIComponent(d.files[5].split('/').pop())}">Download 300 dpi report</a></p>`;
    el('events').innerHTML += links;
    el('resultGraphLinks').innerHTML = links;
  } catch (e) {
    status(e.message);
  }
};
let locationCandidates = [];
el('lookupLocation').onclick = async () => {
  try {
    let loc = el('place').value;
    if (!loc) throw Error('Enter your district or city, then select Find location.');
    let d = await post('/geocode', { location: loc });
    locationCandidates = d.options;
    el('locationOptions').innerHTML =
      '<option value="">Select a match</option>' +
      d.options
        .map((x, i) => `<option value="${i}">${esc(x.name)} — ${esc(x.precision)}</option>`)
        .join('');
    el('locationConfirmed').checked = false;
    el('locationResult').textContent = d.options.length
      ? 'Choose a match; results may be approximate and may conflict with the bill.'
      : 'No matches; edit the place or enter coordinates manually.';
  } catch (e) {
    el('locationResult').textContent = e.message;
  }
};
el('locationOptions').onchange = () => {
  let x = locationCandidates[Number(el('locationOptions').value)];
  if (el('locationOptions').value === '' || !x) return;
  el('lat').value = x.latitude;
  el('lon').value = x.longitude;
  el('tz').value = x.country_code === 'AE' ? 'Asia/Dubai' : '';
  el('locationConfirmed').checked = true;
  el('locationResult').textContent =
    `Selected ${x.source}: ${x.name} — ${x.precision}; ${x.latitude}, ${x.longitude}. Selecting this match confirms the approximate location; edit coordinates if needed.`;
};
for (const id of ['place', 'lat', 'lon', 'tz'])
  el(id).addEventListener('input', () => {
    el('locationConfirmed').checked = false;
  });
el('loadCsv').onclick = async () => {
  try {
    let f = el('csv').files[0];
    if (!f) throw Error('Choose a CSV file.');
    {
      let d = await post('/readings/csv', { csv: await f.text() });
      loaded(d, d.readings[0].source === 'simulated' ? 'SIMULATED (edited CSV)' : 'USER-PROVIDED');
    }
  } catch (e) {
    status(e.message);
  }
};
el('analyze').onclick = async () => {
  if (!readings.length) {
    el('analysis').textContent =
      'Go back to Choose readings and load a CSV or create a simulation first.';
    return;
  }
  try {
    let bill = {};
    for (let k of [
      'days',
      'electricity_consumption',
      'electricity_total',
      'water_consumption',
      'water_total',
    ])
      bill[k] = billValue(k);
    let d = await post('/readings/analyze', { readings, bill });
    el('analysis').innerHTML =
      `<strong>${esc(d.source.toUpperCase())}</strong><p>${esc(d.notes.join(' '))}</p>` +
      Object.entries(d.utilities)
        .map(
          ([u, x]) =>
            `<h3>${esc(label(u))}</h3><p>${esc(x.intervals)} intervals; ${esc(x.total)} ${esc(x.unit)}${x.gaps ? ' — missing periods' : ''}</p><p>${esc(x.projection)}</p><p>${esc(x.night)}</p>`,
        )
        .join('');
  } catch (e) {
    el('analysis').textContent = e.message;
  }
};
el('weather').onclick = async () => {
  if (!el('locationConfirmed').checked) {
    el('weatherResult').textContent = 'Find and confirm your location above to view weather.';
    return;
  }
  el('weatherResult').textContent = 'Finding weather for your dates…';
  try {
    let d = await post('/readings/weather', {
      readings,
      latitude: el('lat').value,
      longitude: el('lon').value,
      timezone: el('tz').value,
      confirmed: el('locationConfirmed').checked,
      start_date: el('weatherStart').value,
      end_date: el('weatherEnd').value,
    });
    el('weatherResult').innerHTML = d.error
      ? esc(d.error)
      : `<p>${esc(d.has_readings ? readings[0].source.toUpperCase() : 'WEATHER ONLY')} — ${esc(d.source)}; ${esc(d.start)} to ${esc(d.end)}; ${d.missing_hours} missing matched hours${d.cached ? ' (local cache)' : ''}. ${esc(d.comparison)}</p><details class="mini-details"><summary>Hourly temperatures (${d.hourly.length} timestamps)</summary><table><thead><tr><th>Reading hour</th><th>Temperature °C</th></tr></thead><tbody>${d.hourly.map((x) => `<tr><td>${esc(x.timestamp)}</td><td>${esc(x.temperature_c ?? 'Unavailable')}</td></tr>`).join('')}</tbody></table></details>`;
  } catch (e) {
    el('weatherResult').textContent = e.message;
  }
};

el('getAdvice').onclick = async () => {
  el('adviceStatus').textContent = 'Preparing your summary and asking OpenAI…';
  el('adviceResult').textContent = '';
  try {
    let bill = {};
    for (let k of [
      'days',
      'period_start',
      'period_end',
      'electricity_consumption',
      'water_consumption',
      'electricity_total',
      'water_total',
      'current_charges',
      'electricity_green_quantity',
      'electricity_red_quantity',
      'water_green_quantity',
      'water_red_quantity',
      'electricity_green_rate',
      'electricity_red_rate',
      'water_green_rate',
      'water_red_rate',
      'electricity_before_vat',
      'electricity_vat',
      'water_before_vat',
      'water_vat',
      'electricity_yoy',
      'water_yoy',
    ])
      bill[k] = billValue(k);
    let d = await post('/readings/advice', {
      bill,
      readings,
      latitude: el('lat').value,
      longitude: el('lon').value,
      timezone: el('tz').value,
      location_confirmed: el('locationConfirmed').checked,
    });
    el('adviceStatus').textContent =
      (d.simulated ? 'SIMULATED TEST DATA — not household findings. ' : '') +
      'Source: ' +
      d.data_source +
      '. Weather ' +
      (d.weather_used ? 'included.' : 'not available or not requested.');
    let labels = {
      what_is_happening: 'What’s happening',
      possible_explanations: 'What might explain it',
      practical_action: 'Try this',
    };
    el('aiEmpty').hidden = true;
    el('adviceResult').innerHTML =
      Object.entries(labels)
        .map(([k, v]) => `<h3>${esc(v)}</h3><p>${esc(d.advice[k])}</p>`)
        .join('') +
      `<details class="mini-details"><summary>History &amp; context</summary><div><h3>Compared with past use</h3><p>${esc(d.advice.comparison_to_history)}</p><h3>Keep in mind</h3><p>${esc(d.advice.limitations)}</p></div></details>`;
  } catch (e) {
    el('adviceStatus').textContent = e.message;
  }
};
