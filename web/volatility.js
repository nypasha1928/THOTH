(() => {
"use strict";
const volatilityCache = new Map();
const volatilityQueue = new Set();
const volatilityEpisodes = new Map();
const volatilityKey = 'thoth.volatility.v1';
const newYorkReleaseTime = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', dateStyle: 'medium', timeStyle: 'short'
});
let volatilityLoading = false;
let fedReview = null;
let fedRequest = false;
let fedCalendarData = null;
let fedCalendarRequested = 0;
let fedCalendarLoading = false;
let volatilityPrefs = {alerts: [], notified: {}, release: '', position: false, reminder: false, recap: false};
try {
    const saved = JSON.parse(localStorage.getItem(volatilityKey) || '{}');
    for (const key of ['position', 'reminder', 'recap']) volatilityPrefs[key] = saved?.[key] === true;
    if (typeof saved?.release === 'string') volatilityPrefs.release = saved.release;
    if (saved?.notified && typeof saved.notified === 'object' && !Array.isArray(saved.notified)) volatilityPrefs.notified = saved.notified;
    if (Array.isArray(saved?.alerts)) volatilityPrefs.alerts = saved.alerts.filter(x => typeof x?.message === 'string').slice(0, 30);
} catch {}

function saveVolatilityPreferences() {
    try { localStorage.setItem(volatilityKey, JSON.stringify(volatilityPrefs)); } catch {}
}

function positionVolatilityCell(position) {
    const cell = document.createElement('td');
    cell.append(volatilityReadout(position.symbol));
    cell.onclick = event => event.stopPropagation();
    return cell;
}

function volatilityReadout(symbol) {
    const details = document.createElement('details');
    details.className = 'volatility-reading';
    details.dataset.volatilitySymbol = symbol;
    details.append(document.createElement('summary'), document.createElement('small'));
    const track = document.createElement('span');
    track.className = 'volatility-track';
    track.setAttribute('role', 'meter');
    track.setAttribute('aria-valuemin', '0');
    track.setAttribute('aria-valuemax', '3');
    track.innerHTML = '<span class="volatility-fill"></span>';
    details.firstChild.append(track);
    details.firstChild.textContent = 'Checking…';
    queueVolatility(symbol);
    paintVolatility(details);
    return details;
}

function paintVolatility(element) {
    const record = volatilityCache.get(element.dataset.volatilitySymbol)?.reading;
    if (!record) return;
    const available = ['low', 'normal', 'high'].includes(record.status) && Number.isFinite(record.atr_pct) && record.as_of > Date.now() / 1000 - 600;
    const summary = element.firstChild;
    summary.textContent = available ? record.status[0].toUpperCase() + record.status.slice(1) : 'Unavailable';
    summary.classList.toggle('volatility-available', available);
    if (available) {
        const track = document.createElement('span');
        const level = {low: 1, normal: 2, high: 3}[record.status];
        track.className = 'volatility-track';
        track.setAttribute('role', 'meter');
        track.setAttribute('aria-label', 'Volatility category');
        track.setAttribute('aria-valuemin', '0');
        track.setAttribute('aria-valuemax', '3');
        track.setAttribute('aria-valuenow', String(level));
        track.setAttribute('aria-valuetext', record.status);
        const fill = document.createElement('span');
        fill.className = 'volatility-fill';
        fill.style.width = (level / 3 * 100) + '%';
        track.append(fill); summary.append(track);
    }
    let explanation = available ? `ATR14 ${record.atr_pct.toFixed(3)}% · 5-minute candles` : 'Current public candle data unavailable.';
    if (available) explanation += ' · Low ≤0.75×, high ≥1.5× the preceding-day median ATR%.';
    if (record.as_of) explanation += ' · Updated ' + newYorkReleaseTime.format(record.as_of * 1000) + ' NY';
    element.lastChild.textContent = explanation;
}

function repaintVolatility() {
    document.querySelectorAll('[data-volatility-symbol]').forEach(paintVolatility);
}

function queueVolatility(symbol) {
    if (symbol && (!volatilityCache.has(symbol) || Date.now() - volatilityCache.get(symbol).checked > 60_000)) {
        volatilityQueue.add(symbol);
    }
}

async function drainVolatilityQueue() {
    if (volatilityLoading) return;
    volatilityLoading = true;
    try {
        for (const symbol of volatilityQueue) {
            let reading;
            try { reading = await api('public/volatility/' + encodeURIComponent(symbol)); }
            catch { reading = {status: 'unavailable', as_of: volatilityCache.get(symbol)?.reading.as_of}; }
            volatilityCache.set(symbol, {reading, checked: Date.now()});
            volatilityQueue.delete(symbol);
            repaintVolatility();
        }
    } finally { volatilityLoading = false; }
}

function volatilityChartPanel() {
    const panel = document.createElement('section');
    panel.className = 'card volatility-panel';
    panel.innerHTML = `<h2>Market volatility</h2><p class="hint">Public Bybit candles · display only. This meter never changes trading settings, entries, exits or stops.</p><div id="chartVolatility"></div>
      <h3>Fed rate decision</h3>
      <p id="fedCalendarStatus" class="note">Checking the official Fed calendar…</p>
      <p id="fedDecision" class="note"></p>
      <label for="fedRelease">Override the release time (UTC, optional)</label>
      <input id="fedRelease" type="datetime-local" step="300">
      <p class="note">Leave blank to follow the <a href="https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm" target="_blank" rel="noopener noreferrer">official FOMC calendar</a>. The reading uses the selected market.</p>
      <p id="fedCountdown"></p><ul id="fedVolatilityWindows"></ul>`;
    const field = panel.querySelector('#fedRelease');
    field.value = volatilityPrefs.release;
    field.onchange = () => {
        volatilityPrefs.release = field.value;
        fedReview = null;
        saveVolatilityPreferences();
        refreshVolatility();
    };
    return panel;
}

function volatilityAlertsPanel() {
    const panel = document.createElement('section');
    panel.className = 'card volatility-panel';
    panel.innerHTML = `<h2>Volatility and Fed alerts</h2>
      <p class="note">In-app alerts for this browser while THOTH is open.</p>
      <label><input type="checkbox" data-volatility-pref="position"> High public-market volatility for an open position</label>
      <label><input type="checkbox" data-volatility-pref="reminder"> Fed reminder within 30 minutes of release</label>
      <label><input type="checkbox" data-volatility-pref="recap"> Fed recap after 15 minutes</label>
      <ul id="volatilityAlertHistory"></ul>`;
    for (const control of panel.querySelectorAll('input')) {
        const key = control.dataset.volatilityPref;
        control.checked = volatilityPrefs[key];
        control.onchange = () => { volatilityPrefs[key] = control.checked; saveVolatilityPreferences(); };
    }
    return panel;
}

function renderVolatilityAlerts() {
    const history = $('volatilityAlertHistory');
    if (!history) return;
    history.replaceChildren(...volatilityPrefs.alerts.map(({message, warning}) => {
        const item = document.createElement('li');
        item.textContent = message;
        item.classList.toggle('volatility-warning', warning);
        return item;
    }));
}

function volatilityAlert(message, warning = false) {
    volatilityPrefs.alerts.unshift({message, warning});
    volatilityPrefs.alerts = volatilityPrefs.alerts.slice(0, 30);
    saveVolatilityPreferences();
    renderVolatilityAlerts();
    let notice = $('volatilityNotice');
    if (!notice) {
        notice = document.createElement('p');
        notice.id = 'volatilityNotice';
        notice.className = 'card volatility-notice';
        notice.setAttribute('role', 'status');
        document.querySelector('main').prepend(notice);
    }
    notice.textContent = message;
    notice.classList.toggle('volatility-warning', warning);
    notice.hidden = false;
    clearTimeout(volatilityAlert.dismiss);
    volatilityAlert.dismiss = setTimeout(() => { notice.hidden = true; }, 15000);
}

function selectedFedRelease(now) {
    if (volatilityPrefs.release) return Date.parse(volatilityPrefs.release + 'Z') / 1000;
    if (fedCalendarData?.status !== 'current') return NaN;
    const prior = fedCalendarData.last_release;
    return prior && now - prior <= 3600 ? prior : fedCalendarData.next_release ?? prior ?? NaN;
}

async function refreshFedCalendar() {
    const now = Date.now();
    if (fedCalendarLoading || now - fedCalendarRequested < 30000) return;
    fedCalendarRequested = now;
    fedCalendarLoading = true;
    try {
        fedCalendarData = await api('public/fed-calendar');
    } catch {
        fedCalendarData = {status: 'unavailable'};
    } finally { fedCalendarLoading = false; }
}

async function refreshFedVolatility(symbol, visible) {
    const status = $('fedCountdown');
    if (!status) return;
    if (!visible && !volatilityPrefs.reminder && !volatilityPrefs.recap) return;
    await refreshFedCalendar();
    const now = Date.now() / 1000;
    const release = selectedFedRelease(now);
    const data = fedCalendarData;
    $('fedCalendarStatus').textContent = data?.status === 'current'
        ? 'Official meeting calendar · expected decision time 2:00 p.m. New York'
        : data?.status === 'stale' ? 'Official calendar is stale. Manual entry is available.'
        : 'Official calendar unavailable. Manual entry is available.';
    const decision = $('fedDecision');
    decision.replaceChildren();
    const verifiedRelease = data?.decision?.release ?? data?.last_release;
    if (data?.decision && verifiedRelease) {
        const link = document.createElement('a');
        link.href = data.decision.url;
        link.textContent = 'Official statement';
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        decision.append(`Latest verified decision · ${newYorkReleaseTime.format(verifiedRelease * 1000)} NY · ${data.decision.target_range} · `, link);
        if (data.last_release > verifiedRelease) decision.append(' · Newer statement pending verification.');
    } else if (data?.last_release) {
        decision.textContent = 'Latest decision · awaiting a verified official target range.';
    }
    if (!Number.isFinite(release) || release % 300 || Math.abs(now - release) > 366 * 86400) {
        status.textContent = 'Enter a decision release time to compare market windows.';
        $('fedVolatilityWindows').replaceChildren();
        return;
    }
    const remaining = release - now;
    const label = newYorkReleaseTime.format(release * 1000) + ' New York time';
    status.textContent = (volatilityPrefs.release ? 'Manual release · ' : 'Expected release · ') + label + (remaining > 0 ? ` · in ${Math.ceil(remaining / 60)} min` : ' · release time passed');
    const reminder = release + ':reminder';
    if (volatilityPrefs.reminder && remaining > 0 && remaining <= 1800 && !volatilityPrefs.notified[reminder]) {
        volatilityPrefs.notified[reminder] = true;
        volatilityAlert('Fed rate decision · ' + label);
    }
    const recap = release + ':recap';
    const notifyRecap = volatilityPrefs.recap && remaining <= -900 && remaining >= -3600 && !volatilityPrefs.notified[recap];
    if ((!visible && !notifyRecap) || fedRequest || !symbol) return;
    const key = symbol + ':' + release;
    if (fedReview?.key !== key || now - fedReview.checked >= 60) {
        fedRequest = true;
        try {
            const result = await api('public/volatility/' + encodeURIComponent(symbol) + '?release=' + release);
            fedReview = {key, checked: now, windows: result.windows};
        } catch { fedReview = {key, checked: now, windows: []}; }
        finally { fedRequest = false; }
    }
    if (selectedFedRelease(Date.now() / 1000) !== release || $('symbol').value !== symbol) return;
    const labels = {pre60: '60 minutes before', post15: 'First 15 minutes after', post60: 'First 60 minutes after'};
    const windows = fedReview.windows;
    const lines = windows.map(item => {
        const row = document.createElement('li');
        row.textContent = labels[item.name] + ' · ' + item.status.replace('_', ' ');
        if (item.range_pct != null) row.textContent += ` · Range ${item.range_pct.toFixed(2)}% · Move ${item.change_pct.toFixed(2)}% · Realized ${item.realized_pct.toFixed(2)}%`;
        return row;
    });
    if (!lines.length) {
        const row = document.createElement('li');
        row.textContent = 'Public market data unavailable.';
        lines.push(row);
    }
    $('fedVolatilityWindows').replaceChildren(...lines);
    const first = windows.find(item => item.name === 'post15' && item.status === 'complete');
    if (notifyRecap && first) {
        volatilityPrefs.notified[recap] = true;
        volatilityAlert(`Fed rate decision · ${symbol} moved ${first.change_pct.toFixed(2)}% in the first 15 minutes.`);
    }
}

function refreshVolatility() {
    repaintVolatility();
    const view = location.hash.slice(1) || 'chart';
    const symbol = $('symbol').value;
    if (view === 'chart' && $('chartVolatility') && symbol) {
        const existing = $('chartVolatility').firstChild;
        if (existing?.dataset.volatilitySymbol !== symbol) $('chartVolatility').replaceChildren(volatilityReadout(symbol));
        queueVolatility(symbol);
    }
    if ((view === 'positions' || volatilityPrefs.position) && lv) {
        const account = lv;
        const positions = account.positions || [];
        const monitoringCurrent = account.management && account.last_monitor &&
            account.server_time - account.last_monitor <= 15 && !account.monitor_error;
        for (const tracked of volatilityEpisodes.keys()) {
            if (!positions.some(p => p.symbol === tracked)) volatilityEpisodes.delete(tracked);
        }
        for (const p of positions) {
            queueVolatility(p.symbol);
            const reading = volatilityCache.get(p.symbol)?.reading;
            if (!volatilityPrefs.position || !monitoringCurrent || !reading?.as_of || Date.now() / 1000 - reading.as_of >= 600) continue;
            const episode = 'position:' + p.symbol + ':' + p.opened_at;
            if (reading.status === 'high' && reading.previous_status === 'high' && !volatilityPrefs.notified[episode]) {
                volatilityEpisodes.set(p.symbol, true);
                volatilityPrefs.notified[episode] = true;
                volatilityAlert(`Position volatility · ${p.symbol} is high on two completed 5-minute candles.`, true);
            } else if (['low', 'normal'].includes(reading.status)) {
                volatilityEpisodes.delete(p.symbol);
                if (volatilityPrefs.notified[episode]) { delete volatilityPrefs.notified[episode]; saveVolatilityPreferences(); }
            }
        }
    }
    if (view === 'alerts') renderVolatilityAlerts();
    drainVolatilityQueue();
    refreshFedVolatility(symbol, view === 'chart');
}

function initializeVolatility() {
    const header = document.createElement('th');
    header.textContent = 'Volatility · 5m';
    const headings = $('positions').closest('table').querySelector('thead tr');
    headings.insertBefore(header, headings.children[2]);
    const panels = volatilityChartPanel();
    $('chartCard').after(panels);
    $('page-alerts').append(volatilityAlertsPanel());
    const refresh = () => {
        refreshVolatility();
    };
    window.addEventListener('hashchange', refresh);
    $('symbol').addEventListener('change', refresh);
    setInterval(refresh, 15000);
    refresh();
}

window.THOTHVolatility = {positionCell: positionVolatilityCell, refresh: refreshVolatility};
initializeVolatility();

})();
