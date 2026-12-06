const toggle = document.querySelector('.nav-toggle');
const nav = document.querySelector('.site-nav');

if (toggle && nav) {
  toggle.addEventListener('click', () => {
    const isOpen = nav.dataset.open === 'true';
    nav.dataset.open = String(!isOpen);
    toggle.setAttribute('aria-expanded', String(!isOpen));
    toggle.textContent = isOpen ? 'Menu' : 'Close';
  });

  nav.querySelectorAll('a').forEach((link) => {
    link.addEventListener('click', () => {
      nav.dataset.open = 'false';
      toggle.setAttribute('aria-expanded', 'false');
      toggle.textContent = 'Menu';
    });
  });
}

/*
 * Hack The Box profile
 *
 * Data lives in /data/*.json and is refreshed daily by the "Sync HTB profile"
 * GitHub Action (scripts/sync_htb.py). To add a walkthrough, set "walkthrough"
 * on the machine in data/htb-machines.json to the page path, e.g.
 * "writeups/cap.html". Machine entries are merged by the sync, never removed.
 */

const scriptUrl = document.currentScript ? document.currentScript.src : location.href;
const siteRoot = new URL('../../', scriptUrl);
const pageRoot = (path) => new URL(path, siteRoot).href;

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[c]));

const safeUrl = (value) => {
  try {
    const url = new URL(value, siteRoot);
    return ['https:', 'http:', 'file:'].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
};

const num = (value) => (Number.isFinite(value) ? value.toLocaleString('en-IN') : null);

const fmtDate = (value) => {
  const date = value ? new Date(value) : null;
  return date && !Number.isNaN(date.getTime())
    ? date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
    : null;
};

async function loadJson(file) {
  try {
    const response = await fetch(pageRoot(`data/${file}`), { cache: 'no-cache' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (error) {
    console.warn(`HTB data "${file}" unavailable:`, error);
    return null;
  }
}

/* ---------- stats ---------- */

function statItems(stats) {
  return [
    ['Rank', stats.rankLabel ? esc(stats.rankLabel) : null],
    ['Global position', num(stats.globalRank) ? `#${num(stats.globalRank)}` : null],
    ['Points', num(stats.points)],
    ['Machines rooted', num(stats.machinesRooted)],
    ['User flags', num(stats.userFlags)],
    ['Bloods', stats.bloods ? num(stats.bloods) : null]
  ].filter(([, value]) => value !== null);
}

function renderStatsGrid(container, stats) {
  container.innerHTML = statItems(stats).map(([label, value]) => `
      <div class="card htb-stat">
        <p class="meta">${label}</p>
        <h3>${value}</h3>
      </div>`).join('') +
    `<p class="htb-updated">Synced from Hack The Box · last change ${esc(fmtDate(stats.updatedAt) || '—')}</p>`;
}

function renderRankProgress(stats) {
  if (!Number.isFinite(stats.rankProgress) || !stats.nextRank) return '';
  const pct = Math.max(0, Math.min(100, stats.rankProgress));
  return `
    <div class="htb-progress" role="img" aria-label="${pct}% of the way to ${esc(stats.nextRank)}">
      <div class="htb-progress__label">
        <span>${esc(stats.rankLabel || '')}</span>
        <span>${pct}% → ${esc(stats.nextRank)}</span>
      </div>
      <div class="htb-progress__track"><span style="width:${pct}%"></span></div>
    </div>`;
}

function renderHomeCard(card, stats, season) {
  const tags = [
    stats.rankLabel && esc(stats.rankLabel),
    num(stats.machinesRooted) && `${num(stats.machinesRooted)} Machines`,
    season && season.tier && `${esc(season.name)} · ${esc(season.tier)}`,
    stats.country && esc(stats.country)
  ].filter(Boolean);

  card.innerHTML = `
    <p class="meta">HTB · ${esc(stats.rankLabel || 'Profile')}</p>
    <h3>${esc(stats.username)}</h3>
    <p>
      Hack The Box rank <strong>${num(stats.globalRank) ? `#${num(stats.globalRank)}` : '—'}</strong> ·
      <strong>${num(stats.points) ?? '—'}</strong> points ·
      <strong>${num(stats.machinesRooted) ?? '—'}</strong> machines rooted
    </p>
    ${renderRankProgress(stats)}
    <ul class="tags">${tags.map((t) => `<li>${t}</li>`).join('')}</ul>
    <p class="htb-updated">Synced from Hack The Box · last change ${esc(fmtDate(stats.updatedAt) || '—')}</p>
    <div class="hero-actions">
      <a class="button" href="${esc(stats.profileUrl)}" target="_blank" rel="noopener noreferrer">View HTB Profile</a>
      <a class="button button--secondary" href="${pageRoot('writeups.html#hack-the-box')}">All machines &amp; seasons</a>
    </div>`;
}

/* ---------- seasons ---------- */

function seasonCard(season) {
  const rank = num(season.rank)
    ? `#${num(season.rank)}${num(season.totalPlayers) ? ` <small>/ ${num(season.totalPlayers)}</small>` : ''}`
    : '—';
  const facts = [
    Number.isFinite(season.rootFlags) && `${num(season.rootFlags)} root flag${season.rootFlags === 1 ? '' : 's'}`,
    Number.isFinite(season.userFlags) && `${num(season.userFlags)} user flag${season.userFlags === 1 ? '' : 's'}`,
    num(season.totalMachines) && `${num(season.totalMachines)} season machines`,
    season.bloods && `${num(season.bloods)} blood${season.bloods === 1 ? '' : 's'}`
  ].filter(Boolean);
  const dates = [fmtDate(season.start), fmtDate(season.end)].filter(Boolean).join(' – ');

  return `
    <article class="card season-card${season.active ? ' season-card--active' : ''}">
      <p class="meta">${season.active ? '<span class="status">Active</span> ' : ''}${esc(dates)}</p>
      <h3>${esc(season.name)}</h3>
      ${season.subtitle ? `<p class="season-subtitle">${esc(season.subtitle)}</p>` : ''}
      <dl class="season-stats">
        <div><dt>Tier</dt><dd>${esc(season.tier || (season.played === false ? 'Not joined yet' : 'Unranked'))}</dd></div>
        <div><dt>Rank</dt><dd>${rank}</dd></div>
      </dl>
      ${facts.length ? `<ul class="tags">${facts.map((f) => `<li>${f}</li>`).join('')}</ul>` : ''}
    </article>`;
}

function renderSeasons(container, seasons) {
  if (!seasons.length) {
    container.innerHTML = '<p class="note">Season results will appear here after the first sync.</p>';
    return;
  }
  container.innerHTML = seasons.map(seasonCard).join('');
}

/* ---------- recent activity ---------- */

function renderRecent(container, recent) {
  if (!recent.length) {
    container.hidden = true;
    return;
  }
  container.innerHTML = `
    <p class="eyebrow">Recent activity</p>
    <ol class="htb-recent">${recent.map((item) => `
      <li>
        <span class="htb-recent__type">${item.type === 'root' ? 'root' : 'user'}${item.blood ? ' 🩸' : ''}</span>
        <strong>${esc(item.name)}</strong>
        <time datetime="${esc(item.date)}">${esc(fmtDate(item.date) || '')}</time>
      </li>`).join('')}
    </ol>`;
}

/* ---------- machines ---------- */

function machineCard(machine) {
  const logo = safeUrl(machine.logo);
  const walkthrough = machine.walkthrough && safeUrl(pageRoot(machine.walkthrough));
  const achievement = safeUrl(machine.achievement);
  const htb = safeUrl(machine.htb);
  const meta = [machine.difficulty, machine.os].filter(Boolean).map(esc).join(' · ');

  return `
    <article class="card machine-card">
      <div class="machine-logo">
        ${logo ? `<img src="${esc(logo)}" alt="${esc(machine.name)} machine logo" loading="lazy" decoding="async">` : ''}
      </div>
      <p class="meta">${meta}</p>
      <h3>${esc(machine.name)}</h3>
      <p class="machine-status">✓ Pwned${machine.rootedAt ? ` · ${esc(fmtDate(machine.rootedAt))}` : ''}</p>
      ${machine.season ? `<ul class="tags"><li>Seasonal · ${esc(machine.season)}</li></ul>` : ''}
      <div class="machine-actions">
        ${walkthrough ? `<a class="button" href="${esc(walkthrough)}">Read Walkthrough</a>` : ''}
        ${achievement ? `<a class="button button--secondary" href="${esc(achievement)}" target="_blank" rel="noopener noreferrer">HTB Achievement ↗</a>` : ''}
        ${htb ? `<a class="button" href="${esc(htb)}" target="_blank" rel="noopener noreferrer">HTB Machine ↗</a>` : ''}
      </div>
    </article>`;
}

function renderMachines(grid, machines, filter = 'all') {
  const list = filter === 'seasonal' ? machines.filter((m) => m.season) : machines;
  grid.innerHTML = list.length
    ? list.map(machineCard).join('')
    : '<p class="note">No machines match this filter yet.</p>';
}

function setupMachineFilter(machines, grid) {
  const filter = document.querySelector('#machine-filter');
  if (!filter) return;
  const seasonalCount = machines.filter((m) => m.season).length;
  if (!seasonalCount) {
    filter.hidden = true;
    return;
  }
  filter.hidden = false;
  filter.querySelector('[data-count="all"]').textContent = machines.length;
  filter.querySelector('[data-count="seasonal"]').textContent = seasonalCount;
  filter.querySelectorAll('button').forEach((button) => {
    button.addEventListener('click', () => {
      filter.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b === button)));
      renderMachines(grid, machines, button.dataset.filter);
    });
  });
}

/* ---------- boot ---------- */

async function loadHtb() {
  const targets = {
    homeCard: document.querySelector('#htb-home'),
    stats: document.querySelector('#htb-stats'),
    seasons: document.querySelector('#htb-seasons'),
    recent: document.querySelector('#htb-recent'),
    machines: document.querySelector('#machine-grid')
  };
  if (!Object.values(targets).some(Boolean)) return;

  const [statsData, seasonsData, machinesData] = await Promise.all([
    loadJson('htb-stats.json'),
    targets.seasons || targets.homeCard ? loadJson('htb-seasons.json') : null,
    targets.machines ? loadJson('htb-machines.json') : null
  ]);

  const stats = statsData && statsData.stats && statsData.stats.updatedAt ? statsData.stats : null;
  const seasons = (seasonsData && Array.isArray(seasonsData.seasons)) ? seasonsData.seasons : [];
  const activeSeason = seasons.find((s) => s.active) || null;

  // Without synced stats the static HTML snapshot stays in place.
  if (stats && targets.homeCard) renderHomeCard(targets.homeCard, stats, activeSeason);
  if (stats && targets.stats) renderStatsGrid(targets.stats, stats);
  if (targets.recent) renderRecent(targets.recent, (statsData && statsData.recent) || []);
  if (targets.seasons) renderSeasons(targets.seasons, seasons);

  if (targets.machines) {
    const machines = (machinesData && Array.isArray(machinesData.machines)) ? machinesData.machines : [];
    if (machines.length) {
      renderMachines(targets.machines, machines);
      setupMachineFilter(machines, targets.machines);
    } else {
      targets.machines.innerHTML = `<p class="note">Machine list unavailable right now. See the
        <a href="https://app.hackthebox.com/public/users/1910661" target="_blank" rel="noopener noreferrer">HTB profile ↗</a>.</p>`;
    }
  }
}

loadHtb();

/*
 * Copy buttons for code blocks
 */

document.querySelectorAll('pre').forEach((pre) => {
  const code = pre.querySelector('code');

  if (!code) {
    return;
  }

  const button = document.createElement('button');

  button.className = 'code-copy';
  button.type = 'button';
  button.textContent = 'Copy';

  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(code.innerText);
      button.textContent = 'Copied';

      setTimeout(() => {
        button.textContent = 'Copy';
      }, 1500);
    } catch {
      button.textContent = 'Failed';

      setTimeout(() => {
        button.textContent = 'Copy';
      }, 1500);
    }
  });

  pre.appendChild(button);
});
