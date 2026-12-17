import fs from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import * as icons from 'simple-icons';
import subsetFont from 'subset-font';

const require = createRequire(import.meta.url);
const dir = new URL('./', import.meta.url);
const root = new URL('../', dir);
const cfg = JSON.parse(await fs.readFile(new URL('config.json', dir), 'utf8'));
const fontFile = await fs.readFile(require.resolve('@fontsource/jetbrains-mono/files/jetbrains-mono-latin-500-normal.woff2'));

let data, sample = false;
try { data = JSON.parse(await fs.readFile(new URL('data/github.json', dir), 'utf8')); }
catch (e) { if (e.code !== 'ENOENT') throw e; sample = true; data = sampleData(); }

function sampleData() {
  const weeks = [];
  const start = new Date(); start.setUTCDate(start.getUTCDate() - 364 - start.getUTCDay());
  for (let w = 0, d = new Date(start); d <= new Date(); w++) {
    const week = [];
    for (let i = 0; i < 7 && d <= new Date(); i++, d.setUTCDate(d.getUTCDate() + 1)) {
      const n = (w * 7 + i * 3) % 11 < 5 ? (w + i) % 6 : 0;
      week.push({ date: d.toISOString().slice(0, 10), contributionCount: n, weekday: i,
        contributionLevel: ['NONE','FIRST_QUARTILE','FIRST_QUARTILE','SECOND_QUARTILE','THIRD_QUARTILE','FOURTH_QUARTILE'][n] });
    }
    weeks.push(week);
  }
  return { commits: 120, prs: 8, issues: 4, stars: 12, repos: 10,
    total: weeks.flat().reduce((a, d) => a + d.contributionCount, 0), weeks, repoList: [],
    languages: [{ name: 'JavaScript', color: '#f1e05a', size: 55 }, { name: 'HTML', color: '#e34c26', size: 25 }, { name: 'CSS', color: '#663399', size: 20 }] };
}

const palettes = {
  blue: { light: { card: '#F3F8FE', border: '#CFE0F5', text: '#0A1730', sub: '#52658A', sq: ['#E0ECFB','#B9D6FA','#6FA8F5','#1F6FEB','#0B3D91'] },
          dark:  { card: '#0A0F1A', border: '#1B2A44', text: '#F0F6FF', sub: '#8CA0C4', sq: ['#0F1B2E','#0E3264','#14509E','#1F6FEB','#58A6FF'] } },
  red:  { light: { card: '#FBF3EC', border: '#EAD3CC', text: '#1E0B0C', sub: '#7A5E5A', sq: ['#F1E2DD','#F7C6BF','#F08A80','#E1141A','#9A0B10'] },
          dark:  { card: '#140A0B', border: '#2E1A1C', text: '#FBF3EC', sub: '#A98F8B', sq: ['#24100F','#5A0D12','#9A1218','#E1141A','#FF5A5E'] } }
};

const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c]));
const cut = (s, n) => [...s].length > n ? [...s].slice(0, n - 1).join('') + '…' : s;
const T = 12; // seconds per loop
let t; // current theme

// Each animated element is visible by default, hidden at the loop start and end.
let anims = new Map();
function anim(delay, kind = 'pop') {
  const a = Math.min(70, Math.round(delay / T * 1000) / 10);
  const id = `${kind}${String(a).replace('.', '_')}`;
  const from = { pop: 'opacity:0;transform:scale(.2)', drop: 'opacity:0;transform:translateY(-60px)', flip: 'opacity:0;transform:scaleX(0)', fade: 'opacity:0', draw: 'transform:scaleY(0)' }[kind];
  const to = 'opacity:1;transform:none';
  anims.set(id, `@keyframes ${id}{0%,${a}%{${from}}${a + 5}%,94%{${to}}100%{${from}}}.${id}{animation:${id} ${T}s ease-out infinite;transform-box:fill-box;transform-origin:${kind === 'draw' ? 'top' : 'center'}}`);
  return id;
}
const rect = (x, y, s, fill, extra = '') => `<rect x="${x}" y="${y}" width="${s}" height="${s}" rx="${Math.max(2, s * .2)}" fill="${fill}" ${extra}/>`;
const text = (x, y, s, size = 24, fill = t.text, extra = '') => `<text x="${x}" y="${y}" font-size="${size}" fill="${fill}" ${extra}>${esc(s)}</text>`;
const icon = slug => icons['si' + slug[0].toUpperCase() + slug.slice(1)];
function logo(slug, label, x, y, size) {
  const i = icon(slug);
  if (i) return `<path transform="translate(${x} ${y}) scale(${size / 24})" d="${i.path}" fill="${t.text}"/>`;
  const mark = { linkedin: 'in', email: '@', vscode: '</>' }[slug] ?? label[0];
  return `<rect x="${x}" y="${y}" width="${size}" height="${size}" rx="6" fill="none" stroke="${t.text}" stroke-width="2"/>` +
    text(x + size / 2, y + size * .68, mark, size * (mark.length > 2 ? .34 : .5), t.text, 'text-anchor="middle"');
}

async function card(name, mode, w, h, draw) {
  t = palettes[cfg.accent][mode];
  anims = new Map();
  const body = await draw(mode);
  const chars = [...new Set(body.replace(/<[^>]+>/g, '') .replace(/&(amp|lt|gt|quot|#39);/g, '&<>"\'') + 'M')].join('');
  const font = (await subsetFont(fontFile, chars, { targetFormat: 'woff2' })).toString('base64');
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}">
<style>@font-face{font-family:M;src:url(data:font/woff2;base64,${font}) format('woff2')}text{font-family:M,monospace}
${[...anims.values()].join('\n')}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>
<rect x="1" y="1" width="${w - 2}" height="${h - 2}" rx="18" fill="${t.card}" stroke="${t.border}" stroke-width="2"/>
${body}</svg>`;
  await fs.writeFile(new URL(`cards/${name}-${mode}.svg`, dir), svg);
}
const badge = (w, y = 34) => sample ? text(w - 24, y, 'Sample data', 18, t.sub, 'text-anchor="end"') : '';

const FONT = { A:'01110 10001 10001 11111 10001 10001 10001', B:'11110 10001 10001 11110 10001 10001 11110', C:'01111 10000 10000 10000 10000 10000 01111', D:'11110 10001 10001 10001 10001 10001 11110', E:'11111 10000 10000 11110 10000 10000 11111', F:'11111 10000 10000 11110 10000 10000 10000', G:'01111 10000 10000 10111 10001 10001 01111', H:'10001 10001 10001 11111 10001 10001 10001', I:'11111 00100 00100 00100 00100 00100 11111', J:'00111 00010 00010 00010 00010 10010 01100', K:'10001 10010 10100 11000 10100 10010 10001', L:'10000 10000 10000 10000 10000 10000 11111', M:'10001 11011 10101 10101 10001 10001 10001', N:'10001 11001 10101 10011 10001 10001 10001', O:'01110 10001 10001 10001 10001 10001 01110', P:'11110 10001 10001 11110 10000 10000 10000', Q:'01110 10001 10001 10001 10101 10010 01101', R:'11110 10001 10001 11110 10100 10010 10001', S:'01111 10000 10000 01110 00001 00001 11110', T:'11111 00100 00100 00100 00100 00100 00100', U:'10001 10001 10001 10001 10001 10001 01110', V:'10001 10001 10001 10001 10001 01010 00100', W:'10001 10001 10001 10101 10101 11011 10001', X:'10001 10001 01010 00100 01010 10001 10001', Y:'10001 10001 01010 00100 00100 00100 00100', Z:'11111 00001 00010 00100 01000 10000 11111' };

function header() {
  let out = '';
  const name = cfg.name.toUpperCase().slice(0, 8);
  const cols = name.length * 6 - 1, s = Math.min(30, Math.floor(1100 / cols));
  const x0 = Math.round((1280 - cols * s + 3) / 2), y0 = 60;
  [...name].forEach((ch, i) => {
    const rows = (FONT[ch] ?? '00000 00000 00000 00000 00000 00000 00000').split(' ');
    for (let c = 0; c < 6; c++) for (let r = 0; r < 7; r++) {
      if (c === 5 && i === name.length - 1) continue;
      const col = i * 6 + c, x = x0 + col * s, y = y0 + r * s;
      out += rect(x, y, s - 3, t.sq[(col * 5 + r * 3) % 7 < 4 ? 0 : 1]);
      if (rows[r][c] === '1') out += rect(x, y, s - 3, t.sq[4], `class="${anim(1.2 + col * .06)}"`);
    }
  });
  out += text(640, y0 + 7 * s + 70, cfg.role, 34, t.text, 'text-anchor="middle"') + text(640, y0 + 7 * s + 115, cfg.location, 24, t.sub, 'text-anchor="middle"');
  return out;
}

function about() {
  let out = text(32, 46, '$ git log --graph', 22, t.sub);
  const n = cfg.about.length;
  out += `<rect class="${anim(.3, 'draw')}" x="45" y="88" width="4" height="${(n - 1) * 56}" fill="${t.sq[2]}"/>`;
  cfg.about.forEach(([msg, when], i) => {
    const y = 88 + i * 56;
    const hash = createHash('sha1').update(msg).digest('hex').slice(0, 7);
    out += `<g class="${anim(.4 + i * .7, 'fade')}">` + rect(39, y - 8, 16, t.sq[3]) +
      text(80, y + 8, hash, 22, t.sq[3]) +
      text(200, y + 8, cut((i ? '' : '(HEAD -> main) ') + msg, 66), 22) +
      text(1248, y + 8, when, 20, t.sub, 'text-anchor="end"') + '</g>';
  });
  return out;
}

function stack() {
  let n = 0;
  return cfg.stack.map(([group, items], r) => {
    const y = 20 + r * 118;
    return text(30, y + 60, group, 22, t.sub) + items.map(([label, slug], i) => {
      const x = 220 + i * 148;
      return `<g class="${anim(.2 + n++ * .15, 'flip')}">` + `<rect x="${x}" y="${y}" width="136" height="106" rx="14" fill="${t.sq[0]}"/>` +
        logo(slug, label, x + 47, y + 18, 42) + text(x + 68, y + 88, label, 16, t.text, 'text-anchor="middle"') + '</g>';
    }).join('');
  }).join('');
}

function stats() {
  let out = text(24, 40, 'Stats', 24) + badge(630);
  [['Commits / yr', data.commits], ['PRs', data.prs], ['Issues', data.issues], ['Stars', data.stars], ['Repos', data.repos]].forEach(([label, v], i) => {
    const blocks = v ? Math.min(10, Math.max(1, Math.round(Math.log2(v + 1)))) : 0;
    const x = 52 + i * 118;
    for (let b = 0; b < blocks; b++) out += rect(x, 320 - b * 24, 52, t.sq[Math.min(4, 1 + Math.floor(b / 2))], `height="20" class="${anim(.3 + i * .4 + b * .1, 'drop')}"`).replace('height="52" ', '');
    out += text(x + 26, 336 - blocks * 24, v, 24, t.text, 'text-anchor="middle"') + text(x + 26, 372, label, 15, t.sub, 'text-anchor="middle"');
  });
  return out;
}

function languages() {
  const top = data.languages.slice(0, 5);
  const rest = data.languages.slice(5).reduce((a, l) => a + l.size, 0);
  if (rest) top.push({ name: 'Other', color: '#888888', size: rest });
  const sum = top.reduce((a, l) => a + l.size, 0);
  // largest remainder, so the squares always add up to exactly 100
  const parts = top.map(l => ({ ...l, n: Math.floor(l.size / sum * 100), r: (l.size / sum * 100) % 1 }));
  let left = sum ? 100 - parts.reduce((a, p) => a + p.n, 0) : 0;
  [...parts].sort((a, b) => b.r - a.r).forEach(p => { if (left > 0) { p.n++; left--; } });
  const cells = parts.flatMap(p => Array(p.n).fill(p.color ?? '#888888'));
  let out = text(24, 40, 'Languages', 24) + badge(630);
  for (let i = 0; i < 100; i++) out += rect(28 + (i % 10) * 31, 68 + Math.floor(i / 10) * 31, 26, cells[i] ?? t.sq[0], `class="${anim(.2 + i * .04)}"`);
  parts.forEach((p, i) => out += rect(372, 100 + i * 44, 18, p.color ?? '#888888') +
    text(400, 116 + i * 44, `${cut(p.name, 11)} ${p.n}%`, 18));
  return out;
}

function streaks() {
  const days = data.weeks.flat();
  let best = [], run = [];
  for (const d of days) { run = d.contributionCount ? [...run, d] : []; if (run.length > best.length) best = run; }
  let cur = 0, i = days.length - 1;
  if (i >= 0 && !days[i].contributionCount) i--; // today is not over yet
  const end = i;
  while (i >= 0 && days[i].contributionCount) { cur++; i--; }
  return { best, cur, curRange: cur ? `${days[i + 1].date} to ${days[end].date}` : '' };
}
function streak() {
  const { best, cur, curRange } = streaks();
  const lit = new Map(best.map((d, i) => [d.date, i]));
  const level = { NONE: 0, FIRST_QUARTILE: 1, SECOND_QUARTILE: 2, THIRD_QUARTILE: 3, FOURTH_QUARTILE: 4 };
  let out = text(28, 42, 'A year of contributions', 24) + badge(1280);
  data.weeks.slice(-53).forEach((w, c) => w.forEach(d => {
    const x = 28 + c * 17, y = 72 + d.weekday * 17;
    out += rect(x, y, 13, t.sq[level[d.contributionLevel]]);
    if (lit.has(d.date)) out += rect(x, y, 13, t.sq[4], `stroke="${t.text}" class="${anim(1 + lit.get(d.date) * Math.min(.25, 5 / best.length))}"`);
  }));
  [[data.total, 'total contributions', 'past year'], [cur, 'current streak', curRange],
   [best.length, 'longest streak', best.length ? `${best[0].date} to ${best.at(-1).date}` : '']].forEach(([v, l, sub], i) => {
    out += text(960, 82 + i * 62, v, 32, t.sq[3]) + text(1040, 72 + i * 62, l, 18) + text(1040, 94 + i * 62, sub, 14, t.sub);
  });
  return out;
}

const projects = cfg.projects.map(p => {
  const key = s => s.toLowerCase().replace(/[^a-z0-9]/g, '');
  const r = data.repoList.find(r => key(r.name) === key(p.repo)) ?? data.repoList.find(r => key(r.name).startsWith(key(p.title)));
  if (!sample && !r) console.warn(`Repo "${p.repo}" not found, fix it in config.json`);
  return { title: p.title, url: r?.url ?? `https://github.com/${cfg.username}/${p.repo}`,
    description: p.description || r?.description || '', language: r?.language, tags: p.tags.length ? p.tags : (r?.topics ?? []) };
});
function project(p) {
  const words = p.description.split(' '), lines = [''];
  for (const w of words) { if ((lines.at(-1) + ' ' + w).trim().length > 46) lines.push(w); else lines[lines.length - 1] = (lines.at(-1) + ' ' + w).trim(); }
  let out = `<g class="${anim(.3, 'fade')}">` + text(28, 52, p.title, 30);
  lines.slice(0, 3).forEach((l, i) => out += text(28, 92 + i * 28, i === 2 && lines.length > 3 ? l + '…' : l, 19, t.sub));
  if (p.language) out += rect(28, 192, 16, p.language.color ?? t.sq[3]) + text(52, 207, p.language.name, 18);
  out += text(602, 207, cut(p.tags.slice(0, 3).join('  '), 32), 16, t.sq[3], 'text-anchor="end"') + '</g>';
  for (let i = 0; i < 8; i++) out += rect(470 + i * 17, 32, 13, t.sq[1 + i % 4], `class="${anim(.5 + i * .12)}"`);
  return out;
}

const heading = () => text(32, 58, '$ ls ./projects', 28) + Array.from({ length: 12 }, (_, i) => rect(1040 + i * 18, 38, 14, t.sq[1 + i % 4], `class="${anim(.2 + i * .1)}"`)).join('');
const link = ([label, slug]) => `<g class="${anim(.3, 'fade')}">` + logo(slug, label, 66, 40, 44) + text(130, 71, label, 26) + '</g>';
function footer() {
  let out = text(32, 50, '$ git push origin main', 24);
  for (let i = 0; i < 60; i++) out += rect(32 + i * 20.3, 74, 16, t.sq[0]) + rect(32 + i * 20.3, 74, 16, t.sq[3], `class="${anim(.5 + i * .08)}"`);
  return out + `<g class="${anim(6, 'fade')}">` + text(32, 132, 'Everything up-to-date', 22, t.sub) + '</g>';
}

await fs.rm(new URL('cards/', dir), { recursive: true, force: true });
await fs.mkdir(new URL('cards/', dir), { recursive: true });
const all = [['header', 1280, 420, header], ['about', 1280, 90 + cfg.about.length * 56, about],
  ['stack', 1280, 28 + cfg.stack.length * 118, stack], ['stats', 630, 400, stats],
  ['languages', 630, 400, languages], ['streak', 1280, 260, streak], ['projects', 1280, 96, heading],
  ...projects.map((p, i) => [`project${i}`, 630, 232, () => project(p)]),
  ...cfg.links.map((l, i) => [`link${i}`, 300, 124, () => link(l)]), ['footer', 1280, 160, footer]];
for (const [name, w, h, draw] of all) for (const mode of ['light', 'dark']) await card(name, mode, w, h, draw);

const pic = (name, alt, width) => `<picture><source media="(prefers-color-scheme: dark)" srcset="profile/cards/${name}-dark.svg"><img src="profile/cards/${name}-light.svg" width="${width}" alt="${esc(alt)}"></picture>`;
const p = i => `<a href="${esc(projects[i].url)}">${pic('project' + i, projects[i].title, '49%')}</a>`;
const readme = `<p align="center">
${pic('header', `${cfg.name}, ${cfg.role}, ${cfg.location}`, '100%')}
${pic('about', 'About: ' + cfg.about.map(a => a[0]).join(', '), '100%')}
${pic('stack', 'Stack: ' + cfg.stack.flatMap(g => g[1].map(s => s[0])).join(', '), '100%')}
${pic('stats', 'GitHub stats', '49%')} ${pic('languages', 'Most used languages', '49%')}
${pic('streak', 'Contribution streak', '100%')}
${pic('projects', 'Projects', '100%')}
${p(0)} ${p(1)}
${p(2)} ${p(3)}
${cfg.links.map((l, i) => `<a href="${esc(l[2])}">${pic('link' + i, l[0], '23%')}</a>`).join(' ')}
${pic('footer', 'git push origin main: everything up to date', '100%')}
</p>
`;
await fs.writeFile(new URL('README.md', root), readme);
const page = (mode, bg) => `<div style="background:${bg};padding:24px"><div style="max-width:846px;margin:auto">${readme.replace(/<source[^>]*>/g, '').replace(/-light\.svg/g, `-${mode}.svg`)}</div></div>`;
await fs.writeFile(new URL('preview.html', dir), `<!doctype html><meta charset="utf-8"><body style="margin:0">${page('dark', '#0d1117')}${page('light', '#ffffff')}`.replace(/(src=")profile\//g, '$1'));
console.log(`Rendered ${all.length} cards${sample ? ' (sample data)' : ''}. Open profile/preview.html`);