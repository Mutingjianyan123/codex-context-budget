(() => {
  'use strict';
  const VERSION = '0.3.4-beta';
  const HOST_ID = 'context-turbo-nav-entry';
  const BTN_ID = 'context-turbo-nav-entry-btn';
  const STYLE_ID = 'context-turbo-nav-entry-style';
  const DEFAULT_URL = 'http://127.0.0.1:8765/';
  const LABEL = '统计后台';

  if (window.__CONTEXT_TURBO_NAV__) {
    if (window.__CONTEXT_TURBO_NAV__.version === VERSION) return;
    try { window.__CONTEXT_TURBO_NAV__.uninstall(); } catch (e) {}
  }

  const ICON_SVG = '<svg width="20" height="20" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" class="size-full" aria-hidden="true">' +
    '<path d="M3.1 16.4h13.8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>' +
    '<path d="M5.5 16.4v-4.9M10 16.4V6.7M14.5 16.4V3.8" stroke="currentColor" stroke-width="1.55" stroke-linecap="round"/>' +
    '</svg>';

  let alive = true;
  let row = null;        // button inside sidebar nav flow
  let host = null;       // fixed-position fallback host
  let fallbackBtn = null;
  let dot = null;
  let mode = '';         // 'nav' | 'fallback'
  let busy = false;
  let clickAt = 0;
  let tickTimer = 0;
  const status = { received: false, running: false, url: DEFAULT_URL, error: '' };

  function isVisible(el) {
    if (!el || !el.getBoundingClientRect) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  function ensureStyle() {
    if (document.getElementById(STYLE_ID)) return;
    const st = document.createElement('style');
    st.id = STYLE_ID;
    st.setAttribute('data-zh-ui-skip', '');
    st.textContent = [
      '#' + BTN_ID + ' .ct-dot{width:6px;height:6px;border-radius:50%;background:#9ca3af;flex:none;display:inline-block;margin-left:2px;transition:background .15s ease}',
      '#' + BTN_ID + ' .ct-dot[data-state="ok"]{background:#22c55e}',
      '#' + BTN_ID + ' .ct-dot[data-state="busy"]{background:#f59e0b;animation:ctDotPulse 1s ease-in-out infinite}',
      '#' + BTN_ID + ' .ct-dot[data-state="err"]{background:#ef4444}',
      '@keyframes ctDotPulse{0%,100%{opacity:.35}50%{opacity:1}}'
    ].join('\n');
    (document.head || document.documentElement).appendChild(st);
  }

  function findSidebar() {
    const list = [...document.querySelectorAll('aside, nav, [role="navigation"]')].filter(el => {
      if (el.closest('#' + HOST_ID) || el.id === BTN_ID) return false;
      const r = el.getBoundingClientRect();
      return r.width >= 170 && r.height >= Math.min(300, innerHeight * 0.45) && r.left < 90 && r.width <= 520;
    });
    if (!list.length) return null;
    // Prefer the inner nav (contains the new-chat row), then the widest candidate.
    const hasNavRow = el => [...el.querySelectorAll('button, a, [role="button"]')].some(b => {
      const t = (b.innerText || '').trim();
      return /^(新聊天|New chat|插件|Plugins|更多|More)$/.test(t);
    });
    list.sort((a, b) => {
      const ha = hasNavRow(a) ? 1 : 0, hb = hasNavRow(b) ? 1 : 0;
      if (ha !== hb) return hb - ha;
      const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
      return (rb.width * rb.height) - (ra.width * ra.height);
    });
    return list[0];
  }

  function findAnchor(root) {
    if (!root) return null;
    const cands = [...root.querySelectorAll('button, a, [role="button"]')].filter(el => {
      if (el.id === BTN_ID || el.closest('#' + HOST_ID)) return false;
      if (!isVisible(el)) return false;
      const r = el.getBoundingClientRect();
      if (r.left > 90 || r.width < 140 || r.height < 22 || r.height > 46 || r.top > 430) return false;
      const t = (el.innerText || '').trim();
      return /^(更多|More|插件|Plugins|技能|Skills)$/.test(t);
    });
    if (!cands.length) return null;
    const score = el => {
      const t = (el.innerText || '').trim();
      if (/^(更多|More)$/.test(t)) return 3;
      if (/^(插件|Plugins|技能|Skills)$/.test(t)) return 2;
      return 0;
    };
    cands.sort((a, b) => (score(b) - score(a)) || (b.getBoundingClientRect().top - a.getBoundingClientRect().top));
    return cands[0];
  }

  function buildDot() {
    const d = document.createElement('span');
    d.className = 'ct-dot';
    d.setAttribute('aria-hidden', 'true');
    return d;
  }

  function buildNavRow(anchor) {
    const el = anchor.cloneNode(true);
    ['id', 'role', 'aria-selected', 'tabindex', 'data-state', 'data-sidebar-destination', 'data-sidebar-cycle-item'].forEach(a => el.removeAttribute(a));
    [...el.attributes].forEach(a => { if (/^data-(radix|state|orientation)/.test(a.name)) el.removeAttribute(a.name); });
    el.id = BTN_ID;
    el.setAttribute('type', 'button');
    el.setAttribute('data-context-turbo-entry', 'nav');
    el.setAttribute('data-zh-ui-skip', '');
    const svg = el.querySelector('svg');
    if (svg && svg.parentElement) svg.parentElement.innerHTML = ICON_SVG;
    const anchorText = (anchor.innerText || '').trim();
    const labelSpans = [...el.querySelectorAll('span')].filter(s => s.children.length === 0 && s.textContent.trim() === anchorText);
    const labelSpan = labelSpans[labelSpans.length - 1] || null;
    if (labelSpan) {
      labelSpan.textContent = LABEL;
      dot = buildDot();
      if (labelSpan.parentElement) labelSpan.parentElement.appendChild(dot);
    } else {
      dot = null;
    }
    el.addEventListener('click', onClick);
    return el;
  }

  function ensureFallbackHost() {
    if (host && host.isConnected) return;
    const old = document.getElementById(HOST_ID);
    if (old) old.remove();
    host = document.createElement('div');
    host.id = HOST_ID;
    host.setAttribute('data-zh-ui-skip', '');
    host.setAttribute('data-context-turbo-entry', 'fallback');
    host.style.cssText = 'position:fixed;left:8px;bottom:56px;z-index:2147482000;pointer-events:auto;display:block;';
    const shadow = host.attachShadow({ mode: 'open' });
    const st = document.createElement('style');
    st.textContent = [
      ':host{all:initial}',
      '*,*::before,*::after{box-sizing:border-box}',
      '.row{display:flex;align-items:center;gap:8px;width:100%;height:30px;padding:0 8px;border:0;border-radius:8px;background:transparent;',
      'color:var(--color-token-text-primary,#1a1c1f);font:400 14px/30px "Segoe UI Variable Text","Segoe UI","Microsoft YaHei UI",system-ui,sans-serif;',
      'text-align:left;cursor:pointer;outline:none;-webkit-appearance:none;appearance:none;opacity:.86;transition:background .15s ease,opacity .15s ease}',
      '.row:hover{background:rgba(127,127,127,.12);opacity:1}',
      '.row:active{background:rgba(127,127,127,.18)}',
      '.row:focus-visible{box-shadow:0 0 0 2px rgba(16,163,127,.4)}',
      '.ico{display:inline-flex;width:20px;height:20px;align-items:center;justify-content:center;flex:none}',
      '.ico svg{width:20px;height:20px;display:block}',
      '.txt{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.ct-dot{width:6px;height:6px;border-radius:50%;background:#9ca3af;flex:none;display:inline-block;margin-left:4px;transition:background .15s ease}',
      '.ct-dot[data-state="ok"]{background:#22c55e}',
      '.ct-dot[data-state="busy"]{background:#f59e0b;animation:ctDotPulse 1s ease-in-out infinite}',
      '.ct-dot[data-state="err"]{background:#ef4444}',
      '@keyframes ctDotPulse{0%,100%{opacity:.35}50%{opacity:1}}',
      '@media (prefers-color-scheme: dark){.row{color:#e6e7ea}}'
    ].join('\n');
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.id = BTN_ID;
    btn.className = 'row';
    btn.setAttribute('aria-label', '打开 Context Turbo 统计后台');
    const ico = document.createElement('span');
    ico.className = 'ico';
    ico.innerHTML = ICON_SVG;
    const txt = document.createElement('span');
    txt.className = 'txt';
    txt.textContent = LABEL;
    dot = buildDot();
    btn.append(ico, txt, dot);
    btn.addEventListener('click', onClick);
    shadow.appendChild(st);
    shadow.appendChild(btn);
    document.body.appendChild(host);
    fallbackBtn = btn;
  }

  function placeFallback() {
    if (!host || !host.isConnected) return;
    let side = findSidebar();
    const sr = side ? side.getBoundingClientRect() : null;
    const width = sr && sr.width >= 190 ? Math.round(sr.width - 26) : 220;
    host.style.width = width + 'px';
    const bottomBtns = [...document.querySelectorAll('button, [role="button"]')].filter(el => {
      if (el.closest('#' + HOST_ID) || el.id === BTN_ID || !isVisible(el)) return false;
      const r = el.getBoundingClientRect();
      return r.left < 260 && r.bottom > innerHeight - 70 && r.width >= 80 && r.height >= 24 && r.height <= 44;
    });
    let top = innerHeight - 46;
    if (bottomBtns.length) {
      bottomBtns.sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
      top = Math.round(bottomBtns[0].getBoundingClientRect().top) - 36;
    }
    host.style.top = Math.max(44, top) + 'px';
    host.style.bottom = 'auto';
    host.style.left = (sr ? Math.round(sr.left) + 8 : 8) + 'px';
  }

  function dropNavRow() {
    if (row) { try { row.remove(); } catch (e) {} }
    row = null;
  }

  function dropFallback() {
    if (host) { try { host.remove(); } catch (e) {} }
    host = null;
    fallbackBtn = null;
  }

  function onClick() {
    if (!alive || busy) return;
    busy = true;
    clickAt = Date.now();
    render();
  }

  function dotState() {
    if (busy) return 'busy';
    if (status.error) return 'err';
    if (status.running) return 'ok';
    return '';
  }

  function titleText() {
    const lines = ['Context Turbo 统计后台'];
    if (status.running) lines.push('运行中 · ' + status.url);
    else if (busy) lines.push('正在启动本地后台…');
    else lines.push('点击打开（自动启动本地后台 ' + status.url + '）');
    if (status.error) lines.push('上次失败：' + status.error);
    return lines.join('\n');
  }

  function render() {
    const state = dotState();
    const title = titleText();
    [row, fallbackBtn].forEach(el => {
      if (!el || !el.isConnected) return;
      const d = el.querySelector('.ct-dot') || dot;
      if (d) d.setAttribute('data-state', state);
      el.setAttribute('data-running', status.running ? '1' : '0');
      el.setAttribute('data-busy', busy ? '1' : '0');
      el.title = title;
      el.setAttribute('aria-label', status.running ? '打开 Context Turbo 统计后台（运行中）' : '打开 Context Turbo 统计后台');
    });
  }

  function ensureAttached() {
    if (!alive || !document.body) return;
    ensureStyle();
    const side = findSidebar();
    const anchor = findAnchor(side);
    if (anchor && anchor.parentElement) {
      if (mode !== 'nav') { dropFallback(); dropNavRow(); mode = 'nav'; }
      if (!row || !row.isConnected) {
        dropNavRow();
        row = buildNavRow(anchor);
        dot = row.querySelector('.ct-dot') || null;
      }
      const parent = anchor.parentElement;
      if (row.parentElement !== parent || parent.lastElementChild !== row) {
        try { parent.appendChild(row); } catch (e) {}
      }
      render();
      return;
    }
    if (mode !== 'fallback') { dropNavRow(); dropFallback(); mode = 'fallback'; }
    ensureFallbackHost();
    placeFallback();
    render();
  }

  function tick() {
    if (!alive) return;
    try { ensureAttached(); } catch (e) {}
  }

  function update(next) {
    if (!alive) return;
    busy = false;
    if (next && typeof next === 'object') {
      status.received = true;
      if (typeof next.running === 'boolean') status.running = next.running;
      if (typeof next.url === 'string' && next.url) status.url = next.url;
      if (typeof next.port === 'number' && next.port > 0 && !next.url) status.url = 'http://127.0.0.1:' + next.port + '/';
      status.error = next.error ? String(next.error) : '';
    }
    render();
  }

  window.__CONTEXT_TURBO_NAV__ = {
    version: VERSION,
    update,
    setBusy(v) { busy = !!v; render(); },
    clickAt() { return clickAt; },
    state() {
      return {
        version: VERSION,
        visible: !!((row && row.isConnected) || (host && host.isConnected)),
        mode,
        busy,
        running: status.running,
        url: status.url,
        error: status.error,
        received: status.received,
        clickAt
      };
    },
    uninstall() {
      alive = false;
      clearInterval(tickTimer);
      dropNavRow();
      dropFallback();
      const st = document.getElementById(STYLE_ID);
      if (st) st.remove();
      try { delete window.__CONTEXT_TURBO_NAV__; } catch (e) {}
    }
  };

  function boot() {
    ensureAttached();
    tickTimer = setInterval(tick, 700);
    addEventListener('resize', tick);
  }
  if (document.body) boot();
  else document.addEventListener('DOMContentLoaded', boot, { once: true });
})();