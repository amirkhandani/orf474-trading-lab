/* Trading Lab replay viewer. mountReplay(element, data) draws one game. */
(function () {
  const $ = (s, el = document) => el.querySelector(s);
  const money = x => x == null ? '—' : (x < 0 ? '−$' : '$') + Math.abs(x).toFixed(2);
  const axisMoney = v => (v < 0 ? '−$' : '$') + Math.abs(v);
  const signed = x => x == null ? '—' : (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const KIND = { noise: 'Noise', momentum: 'Momentum', reversal: 'Reversal', market_maker: 'Market maker', informed: 'Informed', student: 'Your bot' };
  const COLOR = { noise: '#9A958C', momentum: '#7F5A3A', reversal: '#5B8A72', market_maker: '#1A1A1A', informed: '#3D6E9E', student: '#E77500' };
  const kindOf = id => id === 'student' ? 'student' : id.replace(/_\d+$/, '');
  let MANY = {};
  const name = (id, label) => {
    if (id === 'student') return label || 'Your bot';
    const kind = kindOf(id);
    return KIND[kind] + (MANY[kind] ? ' ' + id.match(/\d+$/)[0] : '');
  };
  const NS = 'http://www.w3.org/2000/svg';
  const cardText = c => c.slice(0, -1) + { C: '♣', D: '♦', H: '♥', S: '♠' }[c.slice(-1)];

  function svg(tag, attrs, parent) {
    const el = document.createElementNS(NS, tag);
    for (const k in attrs) el.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(el);
    return el;
  }

  /* A small line chart over rounds 1..51. series: [{values, cls, kind:'line'|'dots'|'step'|'bars', label}] */
  function chart(host, series, opts) {
    host.innerHTML = '';
    const VH = opts.volume ? 56 : 0, VG = opts.volume ? 18 : 0;     // optional volume panel under the plot
    const W = opts.width || 640, H = (opts.height || 170) + VH + VG, L = 46, Rt = 10, T = 10, B = 22, P = H - B - VH - VG;
    const s = svg('svg', { viewBox: `0 0 ${W} ${H}`, class: 'rp-chart', role: 'img', 'aria-label': opts.title }, host);
    const all = series.flatMap(x => x.values.filter(v => v != null && isFinite(v)));
    if (opts.zero) all.push(0);
    let lo = Math.min(...all), hi = Math.max(...all);
    if (!(hi > lo)) { lo -= 1; hi += 1; }
    const pad = (hi - lo) * 0.06; lo -= pad; hi += pad;
    const n = opts.rounds;
    const x = i => L + (W - L - Rt) * (i - 0.5) / n;
    const y = v => T + (P - T) * (hi - v) / (hi - lo);
    const ticks = niceTicks(lo, hi, 4);
    for (const v of ticks) {
      svg('line', { x1: L, x2: W - Rt, y1: y(v), y2: y(v), class: 'rp-grid' }, s);
      svg('text', { x: L - 6, y: y(v) + 4, class: 'rp-axis', 'text-anchor': 'end' }, s).textContent = opts.fmt ? opts.fmt(v) : v;
    }
    for (const band of opts.bands || [])        // shaded rounds, e.g. while a trader holds a packet
      band.on.forEach((on, i) => { if (on) svg('rect', { x: x(i + 0.5), width: x(i + 1.5) - x(i + 0.5), y: T, height: H - B - T, class: band.cls }, s); });
    for (const t of opts.targets || []) if (t <= n) svg('line', { x1: x(t), x2: x(t), y1: T, y2: H - B, class: 'rp-target' }, s);
    if (opts.volume) {
      const parts = opts.volume, top = P + VG, base = H - B;
      const vmax = Math.max(1, ...parts[0].values.map((_, i) => parts.reduce((a, p) => a + p.values[i], 0)));
      const vy = v => base - (base - top) * v / vmax, bw = Math.max(3, (W - L - Rt) / n - 3);
      svg('line', { x1: L, x2: W - Rt, y1: base, y2: base, class: 'rp-zero' }, s);
      svg('text', { x: L - 6, y: top + 9, class: 'rp-axis', 'text-anchor': 'end' }, s).textContent = vmax;
      svg('text', { x: L - 6, y: base, class: 'rp-axis-name', 'text-anchor': 'end' }, s).textContent = 'volume';
      parts[0].values.forEach((_, i) => {
        let acc = 0;
        for (const p of parts) {
          const v = p.values[i];
          if (v) svg('rect', { x: x(i + 1) - bw / 2, width: bw, y: vy(acc + v), height: vy(acc) - vy(acc + v), class: p.cls }, s);
          acc += v;
        }
      });
    }
    for (const r of [1, 10, 20, 30, 40, 51]) svg('text', { x: x(r), y: H - 6, class: 'rp-axis', 'text-anchor': 'middle' }, s).textContent = r;
    if (opts.zero && lo < 0 && hi > 0) svg('line', { x1: L, x2: W - Rt, y1: y(0), y2: y(0), class: 'rp-zero' }, s);
    for (const ser of series) {
      const v = ser.values;
      if (ser.kind === 'bars') {
        v.forEach((val, i) => { if (val) svg('rect', { x: x(i + 1) - 4, width: 8, y: Math.min(y(0), y(val)), height: Math.abs(y(0) - y(val)), class: ser.cls }, s); });
      } else if (ser.kind === 'dots') {
        v.forEach((val, i) => { if (val != null) svg('circle', { cx: x(i + 1), cy: y(val), r: 3, class: ser.cls }, s); });
      } else {
        let d = '', open = false;
        v.forEach((val, i) => {
          if (val == null) { open = false; return; }
          if (ser.kind === 'step') { d += (open ? `L${x(i + 0.5)},${y(val)}` : `M${x(i + 0.5)},${y(val)}`) + `L${x(i + 1.5)},${y(val)}`; }
          else d += (open ? 'L' : 'M') + x(i + 1) + ',' + y(val);
          open = true;
        });
        const path = svg('path', { d, class: ser.cls }, s);
        if (ser.color) path.style.stroke = ser.color;
        if (ser.width) path.style.strokeWidth = ser.width;
        if (ser.key) path.dataset.key = ser.key;
      }
    }
    const cursor = svg('line', { y1: T, y2: H - B, class: 'rp-cursor' }, s);
    const hit = svg('rect', { x: L, y: T, width: W - L - Rt, height: H - T - B, fill: 'transparent' }, s);   // covers the volume panel too
    const at = e => {
      const box = s.getBoundingClientRect();
      const px = (e.clientX - box.left) * W / box.width, py = (e.clientY - box.top) * H / box.height;
      return { r: Math.max(1, Math.min(n, Math.round((px - L) / (W - L - Rt) * n + 0.5))),
               v: py <= P ? hi - (py - T) / (P - T) * (hi - lo) : null, box };
    };
    hit.addEventListener('click', e => opts.onPick(at(e).r));
    if (opts.hover) {
      host.style.position = 'relative';
      const tip = document.createElement('div');
      tip.className = 'rp-tip';
      host.appendChild(tip);
      hit.addEventListener('mousemove', e => {
        const { r, v, box } = at(e), html = opts.hover(r, v);
        if (!html) { tip.style.display = 'none'; return; }
        tip.innerHTML = html;
        tip.style.display = 'block';
        const hostBox = host.getBoundingClientRect(), left = e.clientX - hostBox.left, top = e.clientY - hostBox.top;
        tip.style.left = (left > hostBox.width * 0.6 ? left - tip.offsetWidth - 14 : left + 14) + 'px';
        tip.style.top = Math.max(0, top - tip.offsetHeight - 10) + 'px';
      });
      hit.addEventListener('mouseleave', () => { tip.style.display = 'none'; if (opts.onLeave) opts.onLeave(); });
    }
    return r => { cursor.setAttribute('x1', x(r)); cursor.setAttribute('x2', x(r)); };
  }

  /* The deck: 52 cards, face up once revealed; target cards outlined; the current card highlighted. */
  function deckStrip(host, R, targets, narrow, onPick) {
    const per = narrow ? 13 : 26, cw = 29, ch = 40, gap = 4, rowH = ch + 15;
    const W = per * (cw + gap) - gap + 4, H = (52 / per) * rowH + 2;
    const s = svg('svg', { viewBox: `0 0 ${W} ${H}`, class: 'rp-deck-svg', role: 'img', 'aria-label': 'The deck: cards revealed so far' }, host);
    const cards = [];
    for (let i = 0; i < 52; i++) {
      const g = svg('g', { class: 'rp-dc' + (targets.has(i + 1) ? ' rp-dc-target' : ''),
        transform: `translate(${2 + (i % per) * (cw + gap)},${2 + Math.floor(i / per) * rowH})` }, s);
      svg('rect', { width: cw, height: ch, rx: 4 }, g);
      const label = svg('text', { x: cw / 2, y: ch / 2 + 5, 'text-anchor': 'middle' }, g);
      if (targets.has(i + 1)) svg('text', { x: cw / 2, y: ch + 11, 'text-anchor': 'middle', class: 'rp-dc-pays' }, g).textContent = 'pays';
      if (i < R.length) { g.style.cursor = 'pointer'; g.addEventListener('click', () => onPick(i + 1)); }
      cards.push({ g, label });
    }
    return t => cards.forEach(({ g, label }, i) => {
      const up = i < t, card = up ? R[i].card : '';
      g.classList.toggle('rp-dc-up', up);
      g.classList.toggle('rp-dc-now', i === t - 1);
      label.textContent = up ? cardText(card) : '';
      label.setAttribute('class', up && 'DH'.includes(card.slice(-1)) ? 'rp-dc-red' : '');
    });
  }

  function niceTicks(lo, hi, count) {
    const step0 = (hi - lo) / count, mag = Math.pow(10, Math.floor(Math.log10(step0)));
    const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= step0);
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(+v.toFixed(6));
    return out;
  }

  function legend(items) {
    return '<div class="rp-legend">' + items.map(([cls, label]) => `<span><i class="${cls}"></i>${label}</span>`).join('') + '</div>';
  }

  function orderText(a) {
    if (!a.active) return '<span class="rp-muted">inactive this round</span>';
    const parts = a.quotes.map(([side, p, q]) => `${side === 'buy' ? 'bid' : 'ask'} ${q} @ ${money(p)}`)
      .concat(a.market.map(([side, q, b]) => `market ${side} ${q}` + (b != null ? ` (worst ${money(b)})` : '')));
    return parts.length ? parts.join(', ') : '<span class="rp-muted">no order</span>';
  }

  function fillText(fills, phase) {
    const f = fills.filter(x => x[3] === phase);
    if (!f.length) return '';
    return f.map(([side, q, p]) => `${side === 'buy' ? 'bought' : 'sold'} ${q} @ ${money(p)}`).join(', ');
  }

  window.mountReplay = function (root, data) {
    const R = data.rounds, n = R.length, me = 'student';
    const hidden = data.hidden;
    const ids = Object.keys(R[0].agents).sort((a, b) => (a === me) - (b === me) || a.localeCompare(b));
    MANY = {};
    ids.forEach(id => { const k = kindOf(id); MANY[k] = (MANY[k] || 0) + 1; });
    Object.keys(MANY).forEach(k => { MANY[k] = MANY[k] > 1; });
    const traderLegend = '<div class="rp-legend rp-toggle">' + ids.map(id =>
      `<button type="button" data-key="${id}" aria-pressed="true"><i style="background:${COLOR[kindOf(id)]}"></i>${esc(name(id, data.bot))}</button>`).join('') + '</div>';
    root.classList.add('rp');
    const narrow = root.clientWidth < 600;     // phones in portrait: a narrower drawing, so the text stays readable
    if (!root.dataset.rpResize) {
      root.dataset.rpResize = '1';
      let wasNarrow = narrow;
      window.addEventListener('resize', () => {
        const now = root.clientWidth < 600;
        if (now !== wasNarrow) { wasNarrow = now; window.mountReplay(root, Object.assign({}, data, { start: +root.dataset.rpRound || data.start })); }
      });
    }
    root.innerHTML = `
      <div class="rp-head">
        <div><h2>${esc(data.bot)} · ${esc(data.market)} market · seed ${data.seed}</h2>
        <p>Payoff ${money(data.payoff)} · your final P&amp;L <b>${money(data.final[me].pnl)}</b>
        (cash ${money(data.final[me].cash)}, inventory ${data.final[me].inventory})</p>
        ${hidden ? '<p class="rp-note">Evaluation market: only what your bot could see is shown.</p>' : ''}</div>
      </div>
      <figure class="rp-deck"><figcaption class="rp-muted rp-sub">The deck: cards revealed so far. Outlined cards are the target cards; the current card is highlighted. Tap a card to jump to its round.</figcaption><div class="rp-deck-host"></div></figure>
      <figure class="rp-stack">
        <figcaption>${legend([['k-mean', 'public card value'], ['k-bid', 'others’ best bid (what your bot sees)'], ['k-ask', 'others’ best ask'], ['k-vwap', 'traded price'], ['k-crossv', 'volume: crossed in phase 1'], ['k-buyv', 'buy-initiated'], ['k-sellv', 'sell-initiated']].concat(hidden ? [] : [['k-band-inf', 'informed trader knows a target card']]).concat([['k-band-me', (hidden ? 'you hold' : esc(data.bot) + ' holds') + ' a packet']]))}
          ${traderLegend}<span class="rp-muted rp-sub">The three charts share one round axis. Marked P&amp;L = cash + inventory × public card value. Hover for details; click a chart to jump to that round${hidden ? '' : ', and a trader’s name to hide or show it'}.</span></figcaption>
        <div class="rp-panel"><div class="rp-axis-title">Prices and volume</div><div class="c-price"></div></div>
        <div class="rp-panel"><div class="rp-axis-title">${hidden ? 'Your' : 'Each trader’s'} marked P&amp;L ($)</div><div class="c-pnl"></div></div>
        <div class="rp-panel"><div class="rp-axis-title">${hidden ? 'Your' : 'Each trader’s'} inventory (units)</div><div class="c-inv"></div></div>
      </figure>
      <div class="rp-controls">
        <button class="rp-prev" aria-label="Previous round">◀</button>
        <input class="rp-slider" type="range" min="1" max="${n}" value="1" aria-label="Round">
        <button class="rp-next" aria-label="Next round">▶</button>
        <span class="rp-label"></span>
      </div>
      <div class="rp-round"></div>`;
    const pick = r => show(r);
    const SIZE = narrow ? { width: 470, height: 230 } : { width: 900, height: 236 };   // every panel: same width, height and left margin
    const informed = ids.filter(id => kindOf(id) === 'informed');
    const isTarget = new Set(data.targets);
    const bands = [{ cls: 'rp-band-me', on: R.map(r => r.agents[me].packet.length > 0) }];
    if (informed.length) bands.unshift({ cls: 'rp-band-inf', on: R.map(r => informed.some(id => r.agents[id].packet.some(([pos]) => isTarget.has(pos)))) });
    const packetText = (a, r) => `packet ${a.packet.map(([p, c]) => cardText(c) + ' at ' + p).join(', ')}: value ${money(a.mean)} vs public ${money(r.public_mean)}`;
    const packetLine = (a, r, who = '') => a.packet.length ? `<br><span class="rp-tip-pk">${who}${packetText(a, r)}</span>` : '';
    let hot = null;
    const setHot = key => {
      if (key === hot) return;
      root.querySelectorAll('path.rp-hot').forEach(p => p.classList.remove('rp-hot'));
      if (key) root.querySelectorAll(`path[data-key="${key}"]`).forEach(p => p.classList.add('rp-hot'));
      hot = key;
    };
    const pnlOf = (id, r) => r.agents[id].cash + r.agents[id].inventory * r.public_mean;
    const traderHover = valueOf => (t, v) => {
      if (v == null) return null;
      const r = R[t - 1], shown = ids.filter(id => !root.querySelector(`.rp-toggle button[data-key="${id}"][aria-pressed="false"]`));
      if (!shown.length) return null;
      const id = shown.reduce((best, id) => Math.abs(valueOf(id, r) - v) < Math.abs(valueOf(best, r) - v) ? id : best);
      setHot(id);
      const a = r.agents[id], pnl = pnlOf(id, r);
      return `<b style="color:${COLOR[kindOf(id)]}">${esc(name(id, data.bot))}</b> · round ${t}<br>
        marked P&amp;L <b class="${pnl >= 0 ? 'rp-pos' : 'rp-neg'}">${money(pnl)}</b> · inventory <b>${signed(a.inventory)}</b>${packetLine(a, r)}`;
    };
    const priceHover = t => {
      const r = R[t - 1], mine = r.agents[me];
      return `<b>Round ${t}</b> · card ${cardText(r.card)}${isTarget.has(t) ? ' (target)' : ''}<br>
        public value ${money(r.public_mean)} · others’ bid ${money(mine.best_bid)} / ask ${money(mine.best_ask)}<br>
        traded ${r.volume} at ${money(r.price)} (crossed ${r.volume - r.buy_initiated - r.sell_initiated}, buy-initiated ${r.buy_initiated}, sell-initiated ${r.sell_initiated})`
        + informed.map(id => packetLine(r.agents[id], r, esc(name(id)) + ': ')).join('')
        + packetLine(mine, r, esc(name(me, data.bot)) + ': ');
    };
    const showDeck = deckStrip($('.rp-deck-host', root), R, isTarget, narrow, pick);
    const cursors = [
      chart($('.c-price', root), [
        { values: R.map(r => r.agents[me].best_bid), cls: 's-bid', kind: 'step' },
        { values: R.map(r => r.agents[me].best_ask), cls: 's-ask', kind: 'step' },
        { values: R.map(r => r.public_mean), cls: 's-mean', kind: 'step' },
        { values: R.map(r => r.price), cls: 's-vwap', kind: 'dots' }],
        { ...SIZE, height: SIZE.height - 74, rounds: n, targets: data.targets, bands, hover: priceHover, onPick: pick, fmt: axisMoney, title: 'Prices and volume by round',
          volume: [{ cls: 's-crossv', values: R.map(r => r.volume - r.buy_initiated - r.sell_initiated) },
                   { cls: 's-buyv', values: R.map(r => r.buy_initiated) },
                   { cls: 's-sellv', values: R.map(r => r.sell_initiated) }] }),
      chart($('.c-inv', root), ids.map(id => ({ key: id, kind: 'step', cls: 's-trader', color: COLOR[kindOf(id)],
          width: id === me ? 3 : 1.6, values: R.map(r => r.agents[id].inventory) })),
        { ...SIZE, rounds: n, targets: data.targets, bands, hover: traderHover((id, r) => r.agents[id].inventory), onLeave: () => setHot(null),
          onPick: pick, zero: true, title: 'Inventory of each trader by round' }),
      chart($('.c-pnl', root), ids.map(id => ({ key: id, kind: 'line', cls: 's-trader', color: COLOR[kindOf(id)],
          width: id === me ? 3 : 1.6, values: R.map(r => r.agents[id].cash + r.agents[id].inventory * r.public_mean) })),
        { ...SIZE, rounds: n, targets: data.targets, bands, hover: traderHover(pnlOf), onLeave: () => setHot(null),
          onPick: pick, zero: true, fmt: axisMoney, title: 'Marked P&L of each trader by round' })];
    root.querySelectorAll('.rp-toggle button').forEach(button => button.addEventListener('click', () => {
      const on = button.getAttribute('aria-pressed') !== 'true';
      button.setAttribute('aria-pressed', on);
      root.querySelectorAll(`path[data-key="${button.dataset.key}"]`).forEach(path => path.classList.toggle('rp-off', !on));
    }));
    const slider = $('.rp-slider', root);
    slider.addEventListener('input', () => show(+slider.value));
    $('.rp-prev', root).addEventListener('click', () => show(Math.max(1, cur - 1)));
    $('.rp-next', root).addEventListener('click', () => show(Math.min(n, cur + 1)));
    root.tabIndex = 0;
    root.addEventListener('keydown', e => {
      if (e.key === 'ArrowLeft') show(Math.max(1, cur - 1));
      if (e.key === 'ArrowRight') show(Math.min(n, cur + 1));
    });
    let cur = 1;

    function show(t) {
      cur = t; slider.value = t;
      cursors.forEach(c => c(t));
      showDeck(t);
      root.dataset.rpRound = t;
      const r = R[t - 1];
      $('.rp-label', root).textContent = `Round ${t} of ${n}`;
      const row = id => {
        const a = r.agents[id];
        const f1 = fillText(a.fills, 1), f2 = fillText(a.fills, 2);
        return `<tr class="${id === me ? 'rp-me' : ''}"><td>${esc(name(id, data.bot))}${a.packet.length ? ' <span class="rp-tag rp-packet" title="' + a.packet.map(([p, c]) => c + ' at ' + p).join(', ') + '">packet</span>' : ''}</td><td>${orderText(a)}</td>
          <td>${f1 || '<span class="rp-muted">—</span>'}</td><td>${f2 || '<span class="rp-muted">—</span>'}</td>
          <td class="num">${signed(a.inventory)}</td></tr>`;
      };
      const p1 = r.phase1.volume
        ? `<b>${r.phase1.volume}</b> units crossed at one price, <b>${money(r.phase1.price)}</b>: the middle of the range of prices that trade the most units (${money(r.phase1.range[0])} to ${money(r.phase1.range[1])}).`
        : 'No bid was at or above an ask, so nothing traded in phase 1.';
      const bids = r.resting.filter(x => x[1] === 'buy').sort((a, b) => b[2] - a[2]);
      const asks = r.resting.filter(x => x[1] === 'sell').sort((a, b) => a[2] - b[2]);
      const ladder = (rows, side) => rows.length ? rows.map(([id, , p, q]) =>
        `<tr class="${id === me ? 'rp-me' : ''}"><td>${money(p)}</td><td class="num">${q}</td><td>${esc(name(id, data.bot))}</td></tr>`).join('')
        : `<tr><td colspan="3" class="rp-muted">no ${side}</td></tr>`;
      const takers = Object.entries(r.agents).filter(([, a]) => a.market.length);
      const p2 = takers.length ? takers.map(([id, a]) => {
        const [side, q] = a.market[0];
        const got = a.fills.filter(f => f[3] === 2).reduce((s, f) => s + f[1], 0);
        return `<li>${esc(name(id, data.bot))}: market ${side} ${q} → filled ${got}${got < q ? ' <span class="rp-muted">(rest cancelled: price bound or no quotes left)</span>' : ''}</li>`;
      }).join('') : '<li class="rp-muted">No market orders this round.</li>';
      const mine = r.agents[me];
      $('.rp-round', root).innerHTML = `
        <section class="rp-card">
          <h3>Round ${t}: card ${esc(r.card)} revealed${r.target ? ' <span class="rp-tag">target card</span>' : ''}</h3>
          <p>Public card value <b>${money(r.public_mean)}</b> (SD ${money(r.public_sd)}).
          ${hidden ? '' : `Noise, momentum and reversal orders trade only within ${money(r.public_mean - r.cap)} to ${money(r.public_mean + r.cap)} (X = ${money(r.cap)}).`}</p>
          <p>Your bot: value ${money(mine.mean)} (SD ${money(mine.sd)})${mine.packet.length ? `, private packet: ${mine.packet.map(([p, c]) => `${c} at ${p}`).join(', ')}` : ''}.
          Cash ${money(mine.cash)}, inventory ${mine.inventory} after this round.</p>
          ${mine.messages.length ? `<p class="rp-note">${mine.messages.map(esc).join('<br>')}</p>` : ''}
        </section>
        <section class="rp-card"><h3>1 · Orders submitted</h3>
          <table class="rp-table"><thead><tr><th>Trader</th><th>Orders</th><th>Phase 1 fills</th><th>Phase 2 fills</th><th class="num">Inventory</th></tr></thead>
          <tbody>${ids.map(row).join('')}</tbody></table>
          ${hidden ? '<p class="rp-muted">Other traders are hidden on the evaluation market.</p>' : ''}</section>
        <div class="rp-cols">
          <section class="rp-card"><h3>2 · Phase 1: limit orders cross</h3><p>${p1}</p>
            <h4>Book after phase 1 (what market orders faced)</h4>
            <div class="rp-book"><table class="rp-table"><thead><tr><th>Bid</th><th class="num">Size</th><th>Trader</th></tr></thead><tbody>${ladder(bids, 'bids')}</tbody></table>
            <table class="rp-table"><thead><tr><th>Ask</th><th class="num">Size</th><th>Trader</th></tr></thead><tbody>${ladder(asks, 'asks')}</tbody></table></div>
          </section>
          <section class="rp-card"><h3>3 · Phase 2: market orders</h3><ul class="rp-list">${p2}</ul>
            <p class="rp-muted">Market buys take the cheapest asks first, each at the ask's own price; market sells take the highest bids. Buys and sells never trade with each other.</p></section>
        </div>
        <section class="rp-card"><h3>4 · Published after the round (what your bot sees next round)</h3>
          <table class="rp-table rp-fields"><tbody>
          <tr><td><code>price</code></td><td>${money(r.price)}</td><td>average price of all trades</td></tr>
          <tr><td><code>volume</code></td><td>${r.volume}</td><td>units traded, both phases</td></tr>
          <tr><td><code>buy_initiated</code></td><td>${r.buy_initiated}</td><td>units bought by market orders</td></tr>
          <tr><td><code>sell_initiated</code></td><td>${r.sell_initiated}</td><td>units sold by market orders</td></tr>
          <tr><td><code>crossed</code></td><td>${r.volume - r.buy_initiated - r.sell_initiated}</td><td>units crossed in phase 1 (volume minus both)</td></tr>
          <tr><td><code>best_bid</code></td><td>${money(mine.best_bid)}</td><td>best bid of <i>other</i> traders after phase 1</td></tr>
          <tr><td><code>best_ask</code></td><td>${money(mine.best_ask)}</td><td>best ask of <i>other</i> traders after phase 1</td></tr>
          </tbody></table></section>`;
    }
    show(Math.min(n, Math.max(1, data.start || 1)));
  };
})();
