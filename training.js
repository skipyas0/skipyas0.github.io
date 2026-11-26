// Training dashboard (/#training), drawn from workouts.json (built from the private vault by workouts.py).
// Session: {date: 'YYYY-MM-DD', type, min?, ex: [[name, [{w, r, rir, f, d, t}, ...]], ...]}  (f: failed last rep)
const Training = (() => {
    const DAY = 86400000;
    const el = id => document.getElementById(id);
    const esc = s => escapeHtml(String(s));
    const fmt = (n, d = 0) => n.toLocaleString('en-US', { maximumFractionDigits: d });
    const toDay = date => Math.round(Date.parse(date + 'T00:00:00Z') / DAY);
    const dayDate = day => new Date(day * DAY);
    const iso = day => dayDate(day).toISOString().slice(0, 10);
    const monday = day => day - ((dayDate(day).getUTCDay() + 6) % 7);
    const nice = day => dayDate(day).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
    const today = () => Math.floor((Date.now() - new Date().getTimezoneOffset() * 60000) / DAY);
    const sets = s => s.ex.reduce((n, [, xs]) => n + xs.length, 0);
    const tonnage = s => s.ex.reduce((t, [, xs]) => t + xs.reduce((a, x) => a + (x.w > 0 && x.r ? x.w * x.r : 0), 0), 0);
    // Epley on reps to failure (reps + reps in reserve), trusted up to 12
    const e1rm = x => {
        const reps = (x.r || 0) + (x.rir || 0);
        return x.w > 0 && x.r > 0 && reps <= 12 ? x.w * (1 + reps / 30) : 0;
    };
    const rirText = x => x.rir != null ? ` @${x.rir}${x.f ? '!' : ''}` : '';
    const setText = x => (x.w != null && x.r != null ? `${x.w}×${x.r}` :
        [['w', ''], ['r', ' reps'], ['d', ' m'], ['t', ' s']].filter(([k]) => x[k] != null).map(([k, u]) => x[k] + u).join(' ')) + rirText(x);

    let sessions = [], loaded = null, shownSessions = 8;

    // One tooltip for all charts. Hit targets carry their text in data-tip.
    function bindTips(root) {
        const tip = el('tr-tip');
        const move = e => {
            const t = e.target.closest('[data-tip]');
            if (!t || !root.contains(t)) return tip.hidden = true;
            tip.innerHTML = t.dataset.tip;
            tip.hidden = false;
            const box = el('training').getBoundingClientRect();
            const x = Math.min(e.clientX - box.left + 12, box.width - tip.offsetWidth - 4);
            tip.style.left = Math.max(4, x) + 'px';
            tip.style.top = (e.clientY - box.top - tip.offsetHeight - 10) + 'px';
        };
        root.addEventListener('pointermove', move);
        root.addEventListener('pointerdown', move);
        root.addEventListener('pointerleave', () => tip.hidden = true);
    }

    function renderStats() {
        const now = today(), thisWeek = monday(now);
        const weeks = new Set(sessions.map(s => monday(toDay(s.date))));
        let streak = 0;
        for (let w = weeks.has(thisWeek) ? thisWeek : thisWeek - 7; weeks.has(w); w -= 7) streak++;
        const recent = sessions.filter(s => toDay(s.date) > now - 84).length;
        const timed = sessions.filter(s => s.min);
        const stats = [
            [fmt(sessions.length), 'sessions'],
            [fmt(recent / 12, 1), 'per week, last 12 wk'],
            [streak + ' wk', 'current streak'],
            [timed.length ? fmt(timed.reduce((a, s) => a + s.min, 0) / timed.length) + ' min' : '–', 'avg session'],
            [fmt(sessions.reduce((a, s) => a + tonnage(s), 0) / 1000) + ' t', 'lifted in total'],
        ];
        el('tr-stats').innerHTML = stats.map(([v, l]) =>
            `<div class="stat"><div class="stat-value">${v}</div><div class="stat-label">${l}</div></div>`).join('');
        el('tr-since').textContent = `Logged in Obsidian since ${nice(toDay(sessions[0].date))}.`;
    }

    // Calendar heatmap: one column per week, Monday on top, shade = sets that day.
    function renderHeatmap() {
        const box = el('tr-heatmap'), width = box.clientWidth;
        const cell = 11, gap = 2, step = cell + gap, left = 26, top = 16;
        const weeks = Math.max(8, Math.min(53, Math.floor((width - left) / step)));
        const byDay = new Map();
        sessions.forEach(s => {
            const d = toDay(s.date), prev = byDay.get(d);
            byDay.set(d, prev ? { sets: prev.sets + sets(s), labels: [...prev.labels, s.type || 'Workout'] }
                : { sets: sets(s) || 1, labels: [s.type || 'Workout'] });
        });
        const first = monday(today()) - (weeks - 1) * 7;
        const level = n => n === 0 ? 0 : n < 9 ? 1 : n < 13 ? 2 : n < 17 ? 3 : 4;
        let svg = '', lastMonth = -1, lastLabel = -9;
        for (let w = 0; w < weeks; w++) {
            const weekStart = first + w * 7, m = dayDate(weekStart + 6).getUTCMonth();
            if (m !== lastMonth) {
                if (w - lastLabel >= 3 && w < weeks - 2) {
                    svg += `<text x="${left + w * step}" y="10" class="axis">${dayDate(weekStart + 6).toLocaleString('en', { month: 'short', timeZone: 'UTC' })}</text>`;
                    lastLabel = w;
                }
                lastMonth = m;
            }
            for (let d = 0; d < 7; d++) {
                const day = weekStart + d;
                if (day > today()) continue;
                const info = byDay.get(day);
                const tip = `<b>${nice(day)}</b><br>` + (info ? `${esc(info.labels.join(' + '))} · ${info.sets} sets` : 'Rest');
                svg += `<rect x="${left + w * step}" y="${top + d * step}" width="${cell}" height="${cell}" rx="2" class="lvl${level(info ? info.sets : 0)}" data-tip="${esc(tip)}"/>`;
            }
        }
        ['Mon', 'Wed', 'Fri'].forEach((t, i) => svg += `<text x="0" y="${top + i * 2 * step + 9}" class="axis">${t}</text>`);
        const legend = [0, 1, 2, 3, 4].map(l => `<span class="swatch lvl${l}"></span>`).join('');
        box.innerHTML = `<svg width="${left + weeks * step}" height="${top + 7 * step}" role="img" aria-label="Workouts per day, last ${weeks} weeks">${svg}</svg>
            <div class="legend">Fewer ${legend} more sets</div>`;
    }

    // Sets per week as bars, with a recessive grid.
    function renderWeekly() {
        const box = el('tr-weekly'), width = box.clientWidth, height = 150;
        const pad = { l: 28, r: 4, t: 8, b: 20 };
        const weeks = width < 480 ? 16 : 26, first = monday(today()) - (weeks - 1) * 7;
        const data = Array.from({ length: weeks }, (_, i) => ({ start: first + i * 7, sets: 0, n: 0, kg: 0 }));
        sessions.forEach(s => {
            const i = (monday(toDay(s.date)) - first) / 7;
            if (i >= 0 && i < weeks) { data[i].sets += sets(s); data[i].n++; data[i].kg += tonnage(s); }
        });
        const max = Math.max(10, ...data.map(d => d.sets)), tick = max > 80 ? 40 : max > 40 ? 20 : 10;
        const top = Math.ceil(max / tick) * tick, ih = height - pad.t - pad.b, slot = (width - pad.l - pad.r) / weeks;
        const y = v => pad.t + ih - v / top * ih, bw = Math.max(3, Math.min(18, slot - 2));
        let svg = '';
        for (let v = 0; v <= top; v += tick)
            svg += `<line x1="${pad.l}" x2="${width - pad.r}" y1="${y(v)}" y2="${y(v)}" class="grid"/><text x="${pad.l - 6}" y="${y(v) + 4}" class="axis" text-anchor="end">${v}</text>`;
        data.forEach((d, i) => {
            const x = pad.l + i * slot + (slot - bw) / 2, h = ih - (y(d.sets) - pad.t);
            if (d.sets) svg += `<path d="M${x},${y(0)} v${-(h - 4)} q0,-4 4,-4 h${bw - 8} q4,0 4,4 v${h - 4} z" class="bar"/>`;
            if (i % (weeks > 16 ? 4 : 3) === 0 && x + bw / 2 + 24 < width)
                svg += `<text x="${x + bw / 2}" y="${height - 4}" class="axis" text-anchor="middle">${dayDate(d.start).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })}</text>`;
            const tip = `<b>Week of ${nice(d.start)}</b><br>${d.sets} sets · ${d.n} session${d.n === 1 ? '' : 's'}` + (d.kg ? `<br>${fmt(d.kg)} kg lifted` : '');
            svg += `<rect x="${pad.l + i * slot}" y="${pad.t}" width="${slot}" height="${ih}" class="hit" data-tip="${esc(tip)}"/>`;
        });
        box.innerHTML = `<svg width="${width}" height="${height}" role="img" aria-label="Sets per week">${svg}</svg>`;
    }

    // Per-exercise history: best estimated 1RM per session (or most reps if there's no weight).
    function exerciseHistory(name) {
        const points = [];
        sessions.forEach(s => s.ex.forEach(([n, xs]) => {
            if (n !== name) return;
            const best1rm = Math.max(0, ...xs.map(e1rm));
            const done = xs.filter(x => x.r !== 0);   // R 0 = a failed attempt
            const heaviest = done.reduce((b, x) => (x.w ?? -1) > (b.w ?? -1) ? x : b, done[0] || xs[0]);
            points.push({ day: toDay(s.date), e1rm: best1rm, reps: Math.max(0, ...xs.map(x => x.r || 0)), heaviest, xs });
        }));
        return points;
    }

    function exerciseOptions() {
        const count = new Map();
        sessions.forEach(s => s.ex.forEach(([n, xs]) => xs.some(x => x.r || x.w) && count.set(n, (count.get(n) || 0) + 1)));
        return [...count].filter(([, c]) => c >= 3).sort((a, b) => b[1] - a[1]);
    }

    function renderExercise(name) {
        const pts = exerciseHistory(name);
        const by1rm = pts.some(p => p.e1rm > 0);
        const value = p => by1rm ? p.e1rm : p.reps;
        const shown = pts.filter(p => value(p) > 0);
        const best = shown.reduce((b, p) => value(p) > value(b) ? p : b, shown[0]);
        const heaviest = pts.reduce((b, p) => (p.heaviest.w ?? -1) > (b.heaviest.w ?? -1) ? p : b, pts[0]);
        el('tr-ex-stats').innerHTML = [
            [pts.length, 'sessions'],
            by1rm ? [fmt(value(best), 1) + ' kg', 'best est. 1RM'] : [best ? best.reps : '–', 'most reps'],
            heaviest.heaviest.w != null ? [setText(heaviest.heaviest), `heaviest · ${nice(heaviest.day)}`] : null,
            [nice(pts[pts.length - 1].day), 'last done'],
        ].filter(Boolean).map(([v, l]) =>
            `<div class="stat"><div class="stat-value">${v}</div><div class="stat-label">${l}</div></div>`).join('');

        const box = el('tr-ex-chart'), width = box.clientWidth, height = 170;
        const pad = { l: 36, r: 10, t: 12, b: 20 };
        if (shown.length < 2) return box.innerHTML = '<p class="muted">Not enough data for a trend yet.</p>';
        const x0 = shown[0].day, x1 = Math.max(shown[shown.length - 1].day, x0 + 1);
        const vals = shown.map(value), lo = Math.min(...vals), hi = Math.max(...vals);
        const span = Math.max(hi - lo, by1rm ? 10 : 4), tick = [1, 2, 5, 10, 20, 25, 50].find(t => span / t <= 5) || 100;
        const ymin = Math.floor((lo - span * 0.1) / tick) * tick, ymax = Math.ceil((hi + span * 0.1) / tick) * tick;
        const iw = width - pad.l - pad.r, ih = height - pad.t - pad.b;
        const X = d => pad.l + (d - x0) / (x1 - x0) * iw, Y = v => pad.t + ih - (v - ymin) / (ymax - ymin) * ih;
        let svg = '';
        for (let v = ymin; v <= ymax + 1e-9; v += tick)
            svg += `<line x1="${pad.l}" x2="${width - pad.r}" y1="${Y(v)}" y2="${Y(v)}" class="grid"/><text x="${pad.l - 6}" y="${Y(v) + 4}" class="axis" text-anchor="end">${fmt(v)}</text>`;
        const months = Math.max(1, Math.round((x1 - x0) / 30 / Math.max(2, Math.floor(iw / 90))));
        for (let d = dayDate(x0), i = 0; d.getTime() / DAY <= x1; d = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + months, 1)), i++) {
            const day = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1) / DAY;
            if (day < x0 || X(day) > width - pad.r - 20) continue;
            svg += `<text x="${X(day)}" y="${height - 4}" class="axis" text-anchor="middle">${d.toLocaleDateString('en-GB', { month: 'short', year: '2-digit', timeZone: 'UTC' })}</text>`;
        }
        svg += `<path d="${shown.map((p, i) => (i ? 'L' : 'M') + X(p.day).toFixed(1) + ',' + Y(value(p)).toFixed(1)).join('')}" class="line"/>`;
        shown.forEach(p => {
            const tip = `<b>${nice(p.day)}</b><br>` + (by1rm ? `est. 1RM ${fmt(p.e1rm, 1)} kg<br>` : '') + esc(p.xs.map(setText).join(' · '));
            svg += `<circle cx="${X(p.day)}" cy="${Y(value(p))}" r="${p === best ? 5 : 3}" class="${p === best ? 'dot best' : 'dot'}"/>` +
                `<circle cx="${X(p.day)}" cy="${Y(value(p))}" r="12" class="hit" data-tip="${esc(tip)}"/>`;
        });
        box.innerHTML = `<svg width="${width}" height="${height}" role="img" aria-label="${esc(name)}: ${by1rm ? 'estimated 1RM' : 'most reps'} per session">${svg}</svg>`;
        el('tr-ex-caption').textContent = by1rm
            ? 'Best estimated one-rep max per session (Epley on reps + reps in reserve, up to 12). For bodyweight moves, W is the added weight. Sets read as weight×reps @RIR, ! = failure.'
            : 'Most reps in a set, per session.';
    }

    function renderSessions() {
        const list = sessions.slice().reverse().slice(0, shownSessions);
        el('tr-sessions').innerHTML = list.map(s => `
            <details class="session">
                <summary><span class="type">${esc(s.type || 'Workout')}</span> · ${nice(toDay(s.date))}
                    <span class="muted">· ${s.ex.length} exercises · ${sets(s)} sets${s.min ? ` · ${s.min} min` : ''}</span></summary>
                <ul>${s.ex.map(([n, xs]) => `<li><b>${esc(n)}</b> <span class="muted">${esc(xs.map(setText).join(' · '))}</span></li>`).join('')}</ul>
            </details>`).join('');
        el('tr-more').hidden = shownSessions >= sessions.length;
    }

    function renderAll() {
        if (!sessions.length || !el('tr-weekly').clientWidth) return;   // hidden section
        renderStats();
        renderHeatmap();
        renderWeekly();
        renderExercise(el('tr-exercise').value);
    }

    function init() {
        loaded = fetch('workouts.json').then(r => r.json()).then(data => {
            sessions = data.sessions;
            if (!sessions.length) return el('tr-stats').textContent = 'No workouts yet.';
            el('tr-exercise').innerHTML = exerciseOptions().map(([n, c]) =>
                `<option value="${esc(n)}">${esc(n)} (${c})</option>`).join('');
            el('tr-exercise').addEventListener('change', e => renderExercise(e.target.value));
            el('tr-more').addEventListener('click', () => { shownSessions += 10; renderSessions(); });
            bindTips(el('training'));
            renderSessions();
            renderAll();
            let pending;
            new ResizeObserver(() => { clearTimeout(pending); pending = setTimeout(renderAll, 100); }).observe(el('tr-weekly'));
        }).catch(() => el('tr-stats').textContent = 'Workout data is not available right now.');
    }

    // Charts measure their box, so draw once the section is visible.
    return { show: () => loaded ? renderAll() : init() };
})();
