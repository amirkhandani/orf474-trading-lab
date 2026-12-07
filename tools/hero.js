/* Opening animation: a real recorded game, replayed on a loop.
   Cards are dealt one per round; tokens marked B or S are trades between each trader and the market.
   Each trader shows its inventory (vertical bar) and marked P&L. */
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const KIND = { noise: 'Noise', momentum: 'Momentum', reversal: 'Reversal', market_maker: 'Market maker', informed: 'Informed', student: 'Your bot' };
  const COLOR = { noise: '#9A958C', momentum: '#7F5A3A', reversal: '#5B8A72', market_maker: '#1A1A1A', informed: '#3D6E9E', student: '#E77500' };
  const SUIT = { C: '♣', D: '♦', H: '♥', S: '♠' };
  const kindOf = id => id === 'student' ? 'student' : id.replace(/_\d+$/, '');
  const money = x => x == null ? '—' : (x < 0 ? '−$' : '$') + Math.abs(x).toFixed(2);
  const signedMoney = x => (x > 0.004 ? '+' : '') + money(x);
  const signed = x => (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x);

  function el(tag, attrs, parent, text) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }

  window.mountHero = function (host, data) {
    const R = data.rounds, N = R.length, targets = new Set(data.targets);
    /* Phones in portrait get a narrower, taller drawing: the deck in four rows and the names above the traders. */
    const narrow = host.clientWidth < 600;
    const PER = narrow ? 13 : 26, ROWS = 52 / PER;
    const W = narrow ? 440 : 900;
    const deckH = 14 + ROWS * 58;
    const ROWGAP = narrow ? 100 : 70;
    const bookY = narrow ? deckH + 50 + ROWGAP : 248;
    const chartTop = narrow ? bookY + ROWGAP + 100 : 364;
    const H = chartTop + 140;
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, class: 'hero-svg', role: 'img',
      'aria-label': 'Animation of one game: cards are revealed one per round while traders buy and sell.' }, host);

    /* controls: back, play/pause, forward, round slider */
    const bar = document.createElement('div');
    bar.className = 'hero-bar';
    bar.innerHTML = `<button type="button" class="hero-prev" aria-label="Previous round">◀</button>
      <button type="button" class="hero-play" aria-label="Pause">❚❚ Pause</button>
      <button type="button" class="hero-next" aria-label="Next round">▶</button>
      <input type="range" min="0" max="${N}" value="0" aria-label="Round">
      <span class="hero-round"></span>`;
    host.appendChild(bar);
    const caption = document.createElement('p');
    caption.className = 'hero-caption';
    const legend = document.createElement('div');
    legend.className = 'hero-legend';
    const token = letter => `<svg viewBox="-9 -9 18 18" width="18" height="18" aria-hidden="true"><circle r="8" class="hero-token"/><text y="3.6" text-anchor="middle" class="hero-token-text">${letter}</text></svg>`;
    legend.innerHTML = `<span>${token('B')} a trader buys (moves from the market to the trader)</span>
      <span>${token('S')} a trader sells (moves from the trader to the market)</span>
      <span><svg viewBox="-11 -11 22 22" width="20" height="20" aria-hidden="true"><circle r="9" class="hero-ring"/></svg> holds a private packet (its value vs the public value is shown)</span>
      <span><svg width="22" height="10" aria-hidden="true"><path d="M1 7H11V3H21" class="hero-value"/></svg> public card value</span>
      <span><svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="3.5" class="hero-dot"/></svg> traded price</span>
      <span><svg width="10" height="12" aria-hidden="true"><rect x="1" y="1" width="8" height="11" class="hero-vol"/></svg> units traded (volume)</span>`;
    host.appendChild(legend);
    host.appendChild(caption);
    const playBtn = bar.querySelector('.hero-play'), slider = bar.querySelector('input'), roundLabel = bar.querySelector('.hero-round');

    /* the deck: 52 slots in two rows; target slots are outlined */
    const cw = 29, ch = 40, gap = 4, x0 = (W - PER * (cw + gap) + gap) / 2;
    const slots = [];
    for (let i = 0; i < 52; i++) {
      const x = x0 + (i % PER) * (cw + gap), y = 14 + Math.floor(i / PER) * (ch + 18);
      const g = el('g', { class: 'hero-slot' + (targets.has(i + 1) ? ' hero-target' : ''), transform: `translate(${x},${y})` }, svg);
      el('rect', { width: cw, height: ch, rx: 4, class: 'hero-back' }, g);
      const face = el('g', { class: 'hero-face', opacity: 0 }, g);
      el('rect', { width: cw, height: ch, rx: 4 }, face);
      const t = el('text', { x: cw / 2, y: ch / 2 + 5, 'text-anchor': 'middle' }, face);
      if (targets.has(i + 1)) el('text', { x: cw / 2, y: ch + 12, 'text-anchor': 'middle', class: 'hero-pays' }, g, 'pays');
      slots.push({ g, t, face });
    }

    /* the market in the middle, three traders on each side */
    const book = { x: W / 2, y: bookY };
    const order = ['noise', 'momentum', 'reversal', 'market_maker', 'informed', 'student'];
    const ids = Object.keys(R[0].agents).sort((a, b) => order.indexOf(kindOf(a)) - order.indexOf(kindOf(b)) || a.localeCompare(b));
    const half = Math.ceil(ids.length / 2), GAUGE = 28;
    /* full bar = the largest position anyone holds in this game, rounded up to 10 */
    const FULL = Math.max(10, Math.ceil(Math.max(...R.flatMap(r => ids.map(id => Math.abs(r.agents[id].inventory)))) / 10) * 10);
    const nodes = {};
    ids.forEach((id, i) => {
      const left = i < half, row = left ? i : i - half;
      const inset = narrow ? 92 : 236;
      const x = left ? inset : W - inset, y = book.y - ROWGAP * (half - 1) / 2 + row * ROWGAP;
      el('line', { x1: x, y1: y, x2: book.x, y2: book.y, class: 'hero-wire' }, svg);
      const g = el('g', { transform: `translate(${x},${y})` }, svg);
      const color = COLOR[kindOf(id)];
      const ring = el('circle', { r: 21, class: 'hero-ring', opacity: 0 }, g);   // shown while it holds a packet
      el('circle', { r: 15, fill: color, class: 'hero-node' }, g);
      /* inventory gauge: a vertical bar from zero, full height = 100 units */
      const gx = left ? -36 : 26;
      el('rect', { x: gx, y: -GAUGE, width: 10, height: 2 * GAUGE, class: 'hero-gauge' }, g);
      const fill = el('rect', { x: gx, y: 0, width: 10, height: 0, fill: color }, g);
      el('line', { x1: gx - 3, x2: gx + 13, y1: 0, y2: 0, class: 'hero-gauge-zero' }, g);
      const tx = narrow ? 0 : left ? -48 : 48, anchor = narrow ? 'middle' : left ? 'end' : 'start';
      el('text', { x: tx, y: narrow ? -33 : -6, 'text-anchor': anchor, class: 'hero-name' }, g, KIND[kindOf(id)]);
      const stat = el('text', { x: tx, y: narrow ? 46 : 13, 'text-anchor': anchor, class: 'hero-stat' }, g);
      const inv = el('tspan', {}, stat);
      el('tspan', {}, stat, ' · P&L ');
      const pnl = el('tspan', {}, stat);
      const info = el('text', { x: tx, y: narrow ? 61 : 30, 'text-anchor': anchor, class: 'hero-info' }, g);
      nodes[id] = { x, y, fill, inv, pnl, ring, info };
    });
    el('circle', { cx: book.x, cy: book.y, r: 50, class: 'hero-book' }, svg);
    el('text', { x: book.x, y: book.y - 10, 'text-anchor': 'middle', class: 'hero-book-label' }, svg, 'market');
    const priceText = el('text', { x: book.x, y: book.y + 17, 'text-anchor': 'middle', class: 'hero-price' }, svg, '—');
    if (!narrow) el('text', { x: book.x, y: book.y + 76, 'text-anchor': 'middle', class: 'hero-axis' }, svg,
      `bars: inventory, full bar = ${FULL} units`);
    if (!narrow) el('text', { x: book.x, y: book.y + 92, 'text-anchor': 'middle', class: 'hero-axis' }, svg, 'long above the line, short below');
    else el('text', { x: book.x, y: book.y + ROWGAP + 82, 'text-anchor': 'middle', class: 'hero-axis' }, svg,
      `bars: inventory (full = ${FULL} units), long above the line`);

    /* price history along the bottom, volume bars underneath */
    const px0 = narrow ? 56 : 76, px1 = W - (narrow ? 14 : 40), py0 = chartTop, py1 = chartTop + 66, vy0 = chartTop + 82, vy1 = chartTop + 122;
    const prices = R.flatMap(r => [r.public_mean, r.price]).filter(v => v != null);
    const lo = Math.min(...prices) - 0.5, hi = Math.max(...prices) + 0.5;
    const vmax = Math.max(1, ...R.map(r => r.volume));
    const X = t => px0 + (px1 - px0) * (t - 0.5) / N, Y = v => py1 - (py1 - py0) * (v - lo) / (hi - lo);
    const VY = v => vy1 - (vy1 - vy0) * v / vmax, bw = Math.max(3, (px1 - px0) / N - 4);
    for (const t of targets) if (t <= N) el('line', { x1: X(t), x2: X(t), y1: py0, y2: vy1, class: 'hero-tline' }, svg);
    el('text', { x: px0 - 8, y: py0 + 9, 'text-anchor': 'end', class: 'hero-axis' }, svg, '$' + Math.round(hi));
    el('text', { x: px0 - 8, y: py1, 'text-anchor': 'end', class: 'hero-axis' }, svg, '$' + Math.round(lo));
    el('text', { x: px0 - 8, y: (py0 + py1) / 2 + 4, 'text-anchor': 'end', class: 'hero-axis-name' }, svg, 'price');
    el('text', { x: px0 - 8, y: vy0 + 9, 'text-anchor': 'end', class: 'hero-axis' }, svg, vmax);
    el('text', { x: px0 - 8, y: vy1, 'text-anchor': 'end', class: 'hero-axis-name' }, svg, 'volume');
    el('line', { x1: px0, x2: px1, y1: vy1, y2: vy1, class: 'hero-baseline' }, svg);
    const valueLine = el('path', { class: 'hero-value' }, svg);
    const dots = el('g', {}, svg), vols = el('g', {}, svg);
    const now = el('line', { y1: py0, y2: vy1, class: 'hero-now', opacity: 0 }, svg);
    const flying = el('g', {}, svg);

    function fly(id, buy, delay) {
      const n = nodes[id];
      const from = buy ? book : n, to = buy ? n : book;
      const dot = el('g', { transform: `translate(${from.x},${from.y})` }, flying);
      el('circle', { r: 8, class: 'hero-token' }, dot);
      el('text', { y: 3.6, 'text-anchor': 'middle', class: 'hero-token-text' }, dot, buy ? 'B' : 'S');
      const start = performance.now() + delay, dur = 520;
      (function step(time) {
        const k = Math.min(1, Math.max(0, (time - start) / dur)), e = k * k * (3 - 2 * k);
        dot.setAttribute('transform', `translate(${from.x + (to.x - from.x) * e},${from.y + (to.y - from.y) * e})`);
        if (k < 1) requestAnimationFrame(step); else dot.remove();
      })(performance.now());
      setTimeout(() => dot.remove(), delay + 800);   // if frames are throttled
    }

    function flip(face, animate) {
      const c = cw / 2;
      const set = k => {
        face.setAttribute('opacity', Math.min(1, k * 1.5));
        face.setAttribute('transform', `translate(${c},0) scale(${0.1 + 0.9 * k},1) translate(${-c},0)`);
      };
      if (!animate) return set(1);
      const start = performance.now();
      let done = false;
      (function step(time) {
        const k = Math.min(1, (time - start) / 320);
        if (done) return;
        set(k);
        if (k < 1) requestAnimationFrame(step); else done = true;
      })(start);
      setTimeout(() => { if (!done) { done = true; set(1); } }, 450);   // if frames are throttled
    }

    function showTraders(r) {
      ids.forEach(id => {
        const a = r ? r.agents[id] : { inventory: 0, cash: 0 };
        const n = nodes[id], inv = a.inventory, h = GAUGE * Math.min(FULL, Math.abs(inv)) / FULL;
        n.fill.setAttribute('y', inv > 0 ? -h : 0);
        n.fill.setAttribute('height', h);
        n.inv.textContent = 'inv ' + signed(inv);
        const pnl = r ? a.cash + inv * r.public_mean : 0;
        n.pnl.textContent = signedMoney(pnl);
        n.pnl.setAttribute('class', pnl > 0.004 ? 'hero-pos' : pnl < -0.004 ? 'hero-neg' : '');
        const knows = r && a.packet && a.packet.length;
        n.ring.setAttribute('opacity', knows ? 1 : 0);
        n.info.textContent = knows ? (narrow ? `knows ${money(a.mean)}` : `knows ${money(a.mean)} vs public ${money(r.public_mean)}`) : '';
      });
    }

    function clear() {
      slots.forEach(s => { s.g.classList.remove('hero-up'); s.face.setAttribute('opacity', 0); s.face.removeAttribute('transform'); });
      valueLine.setAttribute('d', '');
      dots.innerHTML = ''; vols.innerHTML = ''; flying.innerHTML = '';
      now.setAttribute('opacity', 0);
      priceText.textContent = '—';
      showTraders(null);
    }

    /* reveal round t on top of rounds 1..t-1 */
    function draw(t, animate) {
      const r = R[t - 1], s = slots[t - 1];
      s.t.textContent = r.card.slice(0, -1) + SUIT[r.card.slice(-1)];
      s.t.setAttribute('class', 'DH'.includes(r.card.slice(-1)) ? 'hero-red' : '');
      s.g.classList.add('hero-up');
      flip(s.face, animate);
      let d = '';
      for (let i = 1; i <= t; i++) d += (i === 1 ? 'M' : 'L') + X(i - 0.5) + ',' + Y(R[i - 1].public_mean) + 'L' + X(i + 0.5) + ',' + Y(R[i - 1].public_mean);
      valueLine.setAttribute('d', d);
      if (r.price != null) el('circle', { cx: X(t), cy: Y(r.price), r: 3, class: 'hero-dot' }, dots);
      if (r.volume) el('rect', { x: X(t) - bw / 2, width: bw, y: VY(r.volume), height: vy1 - VY(r.volume), class: 'hero-vol' }, vols);
      now.setAttribute('x1', X(t)); now.setAttribute('x2', X(t)); now.setAttribute('opacity', 1);
      priceText.textContent = r.price == null ? 'no trade' : money(r.price);
      showTraders(r);
      if (animate) {
        let k = 0;
        ids.forEach(id => r.agents[id].fills.forEach(f => fly(id, f[0] === 'buy', 90 * k++)));
      }
    }

    /* state: cur = rounds shown (0..N) */
    let cur = 0, playing = false, timer = null;
    function label() {
      slider.value = cur;
      roundLabel.textContent = cur ? `Round ${cur} of ${N}` : 'Before trading';
      if (!cur) {
        caption.textContent = 'A recorded game. Cards are dealt one per round; the outlined cards set the payoff.';
      } else if (cur === N) {
        caption.textContent = `Card 52 settles the game: the payoff is ${money(data.payoff)}. Each trader’s P&L is now final.`;
      } else {
        const r = R[cur - 1], card = slots[cur - 1].t.textContent;
        const traded = r.volume ? `${r.volume} units traded at ${money(r.price)} on average` : 'no trades';
        caption.textContent = `Round ${cur}: card ${card} revealed${targets.has(cur) ? ' (a target card: it counts toward the payoff)' : ''} · public card value ${money(r.public_mean)} · ${traded}.`;
      }
    }
    function goTo(t) {
      t = Math.max(0, Math.min(N, t));
      if (t === cur + 1) draw(t, true);
      else { clear(); for (let i = 1; i <= t; i++) draw(i, false); }
      cur = t;
      label();
    }
    function setPlaying(on) {
      playing = on;
      clearTimeout(timer);
      playBtn.textContent = on ? '❚❚ Pause' : '▶ Play';
      playBtn.setAttribute('aria-label', on ? 'Pause' : 'Play');
      if (on) timer = setTimeout(tick, 400);
    }
    function tick() {
      if (!playing) return;
      if (document.hidden) { timer = setTimeout(tick, 500); return; }
      if (cur === N) { goTo(0); timer = setTimeout(tick, 900); return; }
      goTo(cur + 1);
      timer = setTimeout(tick, cur === N ? 4000 : targets.has(cur) ? 1500 : 850);
    }
    playBtn.addEventListener('click', () => { if (!playing && cur === N) goTo(0); setPlaying(!playing); });
    bar.querySelector('.hero-prev').addEventListener('click', () => { setPlaying(false); goTo(cur - 1); });
    bar.querySelector('.hero-next').addEventListener('click', () => { setPlaying(false); goTo(cur + 1); });
    slider.addEventListener('input', () => { setPlaying(false); goTo(+slider.value); });

    clear();
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { goTo(N); setPlaying(false); }
    else { label(); setPlaying(true); }
    return () => { playing = false; clearTimeout(timer); };
  };

  /* Draw the animation, and redraw it when the page switches between phone-portrait and wider layouts. */
  window.mountHeroResponsive = function (host, data) {
    let narrow = host.clientWidth < 600, stop = window.mountHero(host, data);
    window.addEventListener('resize', () => {
      const now = host.clientWidth < 600;
      if (now === narrow) return;
      narrow = now; stop(); host.innerHTML = ''; stop = window.mountHero(host, data);
    });
  };
})();
