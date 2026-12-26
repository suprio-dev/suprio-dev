import fs from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import * as icons from 'simple-icons';
import subsetFont from 'subset-font';

const require = createRequire(import.meta.url);
const dir = new URL('./', import.meta.url);
const root = new URL('../', dir);
const cfg = JSON.parse(await fs.readFile(new URL('config.json', dir), 'utf8'));
cfg.accent = 'blue'; // theme is fixed to blue here, so config.json can't switch it by accident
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
// brand colour, but black or white brand colours would vanish on the card, so those use the text colour
const brand = (hex) => {
  const [r, g, b] = [0, 2, 4].map(i => parseInt(hex.slice(i, i + 2), 16));
  const lum = (.299 * r + .587 * g + .114 * b) / 255;
  return (t === palettes[cfg.accent].dark ? lum < .16 : lum > .8) ? t.text : '#' + hex;
};
const customColor = { Java: '#F89820', 'GitHub Pages': '#58A6FF', LinkedIn: '#0A66C2', Email: '#EA4335' };
const lineIcons = {
  // coffee cup with steam
  'Java': 'M5 11h11v4a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5z M16 12h1.5a2.5 2.5 0 0 1 0 5H16 M8 8c-1.500-1.500 1.500-3 0-5 M12 8c-1.500-1.500 1.500-3 0-5 M4 23h13',
  // web page with a globe
  'GitHub Pages': 'M4 2h11l5 5v15H4z M15 2v5h5 M12 10.500a4.500 4.500 0 1 0 0 9a4.500 4.500 0 1 0 0-9 M7.500 15h9 M12 10.500c-2.500 2.500-2.500 6.500 0 9 M12 10.500c2.500 2.500 2.500 6.500 0 9'
};
function logo(slug, label, x, y, size) {
  if (lineIcons[label]) return `<path transform="translate(${x} ${y}) scale(${size / 24})" d="${lineIcons[label]}" fill="none" stroke="${customColor[label] ?? t.text}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>`;
  const i = icon(slug);
  if (i) return `<path transform="translate(${x} ${y}) scale(${size / 24})" d="${i.path}" fill="${brand(i.hex)}"/>`;
  const mark = { linkedin: 'in', email: '@', vscode: '</>' }[slug] ?? label[0];
  const c = customColor[label] ?? t.text;
  return `<rect x="${x}" y="${y}" width="${size}" height="${size}" rx="6" fill="none" stroke="${c}" stroke-width="2"/>` +
    text(x + size / 2, y + size * .68, mark, size * (mark.length > 2 ? .34 : .5), c, 'text-anchor="middle"');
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
<rect x="1" y="1" width="${w - 2}" height="${h - 2}" rx="24" fill="${t.card}" stroke="${t.border}" stroke-width="2"/>
${body}</svg>`;
  await fs.writeFile(new URL(`cards/${name}-${mode}.svg`, dir), svg);
}
const cat = n => ({ blue: ['#58A6FF', '#0969DA'], purple: ['#A371F7', '#8250DF'], orange: ['#F0883E', '#D9730D'], yellow: ['#F7C948', '#BF8700'], green: ['#3FB950', '#1A7F37'] }[n][t === palettes[cfg.accent].dark ? 0 : 1]);
const mix = (a, b, k) => { const h = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)); const [x, y] = [h(a), h(b)]; return '#' + x.map((v, i) => Math.round(v + (y[i] - v) * k).toString(16).padStart(2, '0')).join(''); };
const CH = 14.4; // width of one character at font-size 24
const sqIcon = (x, y) => rect(x, y, 18, t.sq[3]);
const title = (word, cmd, w = 1280) => {
  const cmdX = 62 + [...word].length * CH + CH;
  let out = sqIcon(28, 22) + text(62, 40, word, 24, t.text) + text(cmdX, 40, cmd, 22, t.sub);
  const start = cmdX + [...cmd].length * 13.2 + 18;
  for (let x = start, i = 0; x < w - (sample ? 170 : 28); x += 18, i++) out += rect(x, 31, 6, t.sq[Math.max(0, 3 - Math.floor(i / 5))]);
  return out;
};
const badge = (w, y = 34) => sample ? text(w - 24, y, 'Sample data', 18, t.sub, 'text-anchor="end"') : '';

const FONT = { A:'01110 10001 10001 11111 10001 10001 10001', B:'11110 10001 10001 11110 10001 10001 11110', C:'01111 10000 10000 10000 10000 10000 01111', D:'11110 10001 10001 10001 10001 10001 11110', E:'11111 10000 10000 11110 10000 10000 11111', F:'11111 10000 10000 11110 10000 10000 10000', G:'01111 10000 10000 10111 10001 10001 01111', H:'10001 10001 10001 11111 10001 10001 10001', I:'11111 00100 00100 00100 00100 00100 11111', J:'00111 00010 00010 00010 00010 10010 01100', K:'10001 10010 10100 11000 10100 10010 10001', L:'10000 10000 10000 10000 10000 10000 11111', M:'10001 11011 10101 10101 10001 10001 10001', N:'10001 11001 10101 10011 10001 10001 10001', O:'01110 10001 10001 10001 10001 10001 01110', P:'11110 10001 10001 11110 10000 10000 10000', Q:'01110 10001 10001 10001 10101 10010 01101', R:'11110 10001 10001 11110 10100 10010 10001', S:'01111 10000 10000 01110 00001 00001 11110', T:'11111 00100 00100 00100 00100 00100 00100', U:'10001 10001 10001 10001 10001 10001 01110', V:'10001 10001 10001 10001 10001 01010 00100', W:'10001 10001 10001 10101 10101 11011 10001', X:'10001 10001 01010 00100 01010 10001 10001', Y:'10001 10001 01010 00100 00100 00100 00100', Z:'11111 00001 00010 00100 01000 10000 11111' };

const rng = seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let x = Math.imul(seed ^ seed >>> 15, 1 | seed); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; };
const f1 = v => +v.toFixed(1), cid = v => String(v).replace('.', '_');
function kf(id, frames) {
  if (!anims.has(id)) anims.set(id, `@keyframes ${id}{${frames}}.${id}{animation:${id} ${T}s ease-in-out infinite}`);
  return id;
}
// letters appear one by one, and are erased again before the name sinks back into the graph
function typed(str, size, fill, cx, y, from, step, withIcon = false) {
  const chars = [...str], cw = size * .6, n = chars.length;
  const total = n * cw + (withIcon ? 28 : 0), x0 = cx - total / 2;
  let out = '';
  if (withIcon) {
    const cls = kf(`i${cid(from)}`, `0%,${f1(from)}%{opacity:0}${f1(from + 2)}%,${f1(75 + 0)}%{opacity:1}${f1(78)}%,100%{opacity:0}`);
    out += sqIcon(x0, y - 18).replace('<rect ', `<rect class="${cls}" `);
  }
  chars.forEach((ch, i) => {
    if (ch === ' ') return;
    const a = f1(from + i * step), b = f1(74 + (n - 1 - i) * .15);
    const cls = kf(`c${cid(a)}_${cid(b)}`, `0%,${a}%{opacity:0}${f1(a + 1.2)}%,${b}%{opacity:1}${f1(b + 1)}%,100%{opacity:0}`);
    out += text(x0 + (withIcon ? 28 : 0) + i * cw, y, ch, size, fill, `class="${cls}"`);
  });
  return out;
}

function header() {
  let out = '';
  const rnd = rng(7);
  const name = cfg.name.toUpperCase().slice(0, 8);
  const cols = name.length * 6 - 1, s = Math.min(32, Math.floor(1120 / cols));
  const x0 = Math.round((1280 - cols * s + 3) / 2), y0 = 56;
  const shadeOf = () => { const r = rnd(); return r < .4 ? 0 : r < .65 ? 1 : r < .85 ? 2 : 3; };
  const bright = t.sq[3];
  [...name].forEach((ch, i) => {
    const rows = (FONT[ch] ?? '00000 00000 00000 00000 00000 00000 00000').split(' ');
    for (let c = 0; c < 6; c++) for (let r = 0; r < 7; r++) {
      if (c === 5 && i === name.length - 1) continue;
      const col = i * 6 + c, x = x0 + col * s, y = y0 + r * s, shade = shadeOf(), from = t.sq[shade];
      if (rows[r][c] === '1') {
        // starts as a random contribution square, then slowly turns bright, and sinks back at the end
        const rs = Math.round(6 + 22 * col / (cols - 1)), fs = Math.round(80 + 6 * col / (cols - 1));
        const cls = kf(`n${rs}_${fs}_${shade}`, `0%,${rs}%{fill:${from}}${rs + 8}%,${fs}%{fill:${bright}}${fs + 6}%,100%{fill:${from}}`);
        out += rect(x, y, s - 2, bright, `class="${cls}"`);
      } else {
        // the unused squares of the graph fade away one by one while the name lights up
        const o = Math.round(8 + rnd() * 24), n = Math.round(90 + rnd() * 5);
        const cls = kf(`u${o}_${n}`, `0%,${o}%{opacity:1}${o + 7}%,${n}%{opacity:0}${n + 4}%,100%{opacity:1}`);
        out += rect(x, y, s - 2, from, `opacity="0" class="${cls}"`);
      }
    }
  });
  const base = y0 + 7 * s;
  out += typed(cfg.role, 32, t.text, 640, base + 64, 38, .5);
  out += typed(cfg.location, 24, t.sub, 640, base + 108, 46, .6, true);
  return out;
}

function about() {
  let out = title('about', 'git log --graph');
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
  return title('stack', `ls ~/stack | wc -l   ${cfg.stack.reduce((a, g) => a + g[1].length, 0)}`) + cfg.stack.map(([group, items], r) => {
    const y = 70 + r * 108;
    return text(30, y + 60, group, 22, t.sub) + items.map(([label, slug], i) => {
      const x = 220 + i * 148;
      return `<g class="${anim(.2 + n++ * .15, 'flip')}">` + logo(slug, label, x + 47, y + 18, 42) + text(x + 68, y + 88, label, 16, t.text, 'text-anchor="middle"') + '</g>';
    }).join('');
  }).join('');
}

function stats() {
  let out = title('stats', 'gh api user', 630) + badge(630);
  [['Commits / yr', data.commits, 'blue'], ['PRs', data.prs, 'purple'], ['Issues', data.issues, 'orange'], ['Stars', data.stars, 'yellow'], ['Repos', data.repos, 'green']].forEach(([label, v, color], i) => {
    const blocks = v ? Math.min(10, Math.max(1, Math.round(Math.log2(v + 1)))) : 0;
    const x = 52 + i * 118, c = cat(color);
    for (let b = 0; b < blocks; b++) out += rect(x, 320 - b * 24, 52, c, `height="20" fill-opacity="${(.5 + .5 * b / Math.max(1, blocks - 1)).toFixed(2)}" class="${anim(.3 + i * .4 + b * .1, 'drop')}"`).replace('height="52" ', '');
    out += text(x + 26, 336 - blocks * 24, v, 24, c, 'text-anchor="middle"') + text(x + 26, 372, label, 15, t.sub, 'text-anchor="middle"');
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
  const tones = ['#FF5A5E', '#58A6FF', '#F7C948', '#3FB950', '#A371F7', '#8B949E'];
  parts.forEach((p, i) => p.color = tones[i]);
  const cells = parts.flatMap(p => Array(p.n).fill(p.color));
  let out = title('languages', 'linguist --breakdown', 630) + badge(630);
  for (let i = 0; i < 100; i++) out += rect(28 + (i % 10) * 31, 68 + Math.floor(i / 10) * 31, 26, cells[i] ?? t.sq[0], `class="${anim(.2 + i * .04)}"`);
  parts.forEach((p, i) => out += rect(372, 100 + i * 44, 18, p.color) + text(400, 116 + i * 44, `${cut(p.name, 11)} ${p.n}%`, 18));
  return out;
}

function portfolio() {
  const host = cfg.portfolio.replace(/^https?:\/\//, '').replace(/\/$/, '');
  const blue = cat('blue'), violet = cat('purple');
  let out = `<g class="${anim(.2, 'fade')}"><path transform="translate(44 26) scale(2.1)" d="${lineIcons['GitHub Pages']}" fill="none" stroke="${blue}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>` +
    text(116, 46, 'portfolio', 30, t.text) + text(116, 76, host, 22, mix(blue, violet, .5)) + '</g>';
  for (let i = 0; i < 22; i++) out += rect(840 + i * 19, 40, 14, mix(blue, violet, i / 21), `class="${anim(.4 + i * .07)}"`);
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
  return { best, cur, curDays: new Set(days.slice(i + 1, end + 1).map(d => d.date)), curRange: cur ? `${days[i + 1].date} to ${days[end].date}` : '' };
}
function streak() {
  const { best, cur, curRange, curDays } = streaks();
  const lit = new Map(best.map((d, i) => [d.date, i]));
  const level = { NONE: 0, FIRST_QUARTILE: 1, SECOND_QUARTILE: 2, THIRD_QUARTILE: 3, FOURTH_QUARTILE: 4 };
  let out = title('streak', 'git log --since=1.year') + badge(1280);
  data.weeks.slice(-53).forEach((w, c) => w.forEach(d => {
    const x = 28 + c * 17, y = 72 + d.weekday * 17;
    out += rect(x, y, 13, t.sq[level[d.contributionLevel]]);
    if (cur && curDays.has(d.date)) out += rect(x, y, 13, cat('orange'), `class="${anim(.8)}"`);
    if (lit.has(d.date)) out += rect(x, y, 13, cat('green'), `class="${anim(1 + lit.get(d.date) * Math.min(.25, 5 / best.length))}"`);
  }));
  [[data.total, 'total contributions', 'past year', 'blue'], [cur, 'current streak', curRange, 'orange'],
   [best.length, 'longest streak', best.length ? `${best[0].date} to ${best.at(-1).date}` : '', 'green']].forEach(([v, l, sub, color], i) => {
    out += rect(940, 100 + i * 62 - 8, 8, cat(color), 'opacity="0"') + text(960, 82 + i * 62, v, 32, cat(color)) + text(1040, 72 + i * 62, l, 18) + text(1040, 94 + i * 62, sub, 14, t.sub);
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
  const lines = [''];
  for (const w of p.description.split(' ')) { if ((lines.at(-1) + ' ' + w).trim().length > 44) lines.push(w); else lines[lines.length - 1] = (lines.at(-1) + ' ' + w).trim(); }
  let out = `<rect x="28" y="8" width="592" height="200" rx="16" fill="${t.sq[0]}" stroke="${t.border}" stroke-width="2"/>`;
  for (let i = 0; i < 6; i++) out += rect(496 + i * 17, 30, 13, t.sq[1 + i % 4], `class="${anim(.3 + i * .12)}"`);
  out += `<g class="${anim(.4, 'fade')}">` + text(52, 50, p.title, 28);
  lines.slice(0, 3).forEach((l, i) => out += text(52, 90 + i * 27, i === 2 && lines.length > 3 ? l + '…' : l, 20, t.sub));
  if (p.language) out += rect(52, 172, 14, t.sq[3]) + text(76, 185, p.language.name, 18);
  out += text(596, 185, cut(p.tags.slice(0, 3).join('  '), 30), 18, t.sq[4], 'text-anchor="end"') + '</g>';
  return out;
}

const heading = () => title('projects', 'ls -la ./projects');
const link = ([label, slug]) => `<g class="${anim(.3, 'fade')}">` + logo(slug, label, 56, 28, 40) + text(116, 58, label, 26) + '</g>';
function footer() {
  let out = title('deploy', 'git push origin main');
  for (let i = 0; i < 60; i++) out += rect(32 + i * 20.3, 74, 16, t.sq[0]) + rect(32 + i * 20.3, 74, 16, mix(cat('blue'), cat('green'), i / 59), `class="${anim(.5 + i * .08)}"`);
  return out + `<g class="${anim(6, 'fade')}">` + rect(32, 114, 14, cat('green')) + text(58, 128, 'Everything up-to-date', 22, cat('green')) + '</g>';
}

await fs.rm(new URL('cards/', dir), { recursive: true, force: true });
await fs.mkdir(new URL('cards/', dir), { recursive: true });

const sections = [
  [420, [header]], [96 + cfg.about.length * 56, [about]], [80 + cfg.stack.length * 108, [stack]],
  [410, [stats, languages]], [270, [streak]], [70, [heading]],
  [216, projects.slice(0, 2).map(p => () => project(p))],
  [228, projects.slice(2, 4).map(p => () => project(p))],
  [160, [footer]]
];
const height = sections.reduce((a, [h]) => a + h, 40);
async function everything(mode) {
  let y = 16, out = '';
  for (const [h, parts] of sections) {
    for (let i = 0; i < parts.length; i++) out += `<g transform="translate(${i * (1280 / parts.length)} ${y})">${await parts[i](mode)}</g>`;
    y += h;
  }
  return out;
}
for (const mode of ['light', 'dark']) await card('profile', mode, 1280, height, everything);
// social buttons are separate small images, because only those can be clicked on GitHub
if (cfg.portfolio) for (const mode of ['light', 'dark']) await card('portfolio', mode, 1280, 100, portfolio);
for (const [i, l] of cfg.links.entries()) for (const mode of ['light', 'dark']) await card(`link${i}`, mode, 300, 88, () => link(l));

const readme = `<p align="center">
<picture><source media="(prefers-color-scheme: dark)" srcset="profile/cards/profile-dark.svg"><img src="profile/cards/profile-light.svg" width="100%" alt="${esc(`${cfg.name}, ${cfg.role}, ${cfg.location}`)}"></picture>
</p>
${cfg.portfolio ? `<p align="center">
<a href="${esc(cfg.portfolio)}"><picture><source media="(prefers-color-scheme: dark)" srcset="profile/cards/portfolio-dark.svg"><img src="profile/cards/portfolio-light.svg" width="100%" alt="Portfolio website"></picture></a>
</p>` : ''}
<p align="center">
${cfg.links.map((l, i) => `<a href="${esc(l[2])}"><picture><source media="(prefers-color-scheme: dark)" srcset="profile/cards/link${i}-dark.svg"><img src="profile/cards/link${i}-light.svg" width="23%" alt="${esc(l[0])}"></picture></a>`).join(' ')}
</p>
`;
await fs.writeFile(new URL('README.md', root), readme);
const page = (mode, bg) => `<div style="background:${bg};padding:24px"><div style="max-width:846px;margin:auto">${readme.replace(/<source[^>]*>/g, '').replace(/-light\.svg/g, `-${mode}.svg`)}</div></div>`;
await fs.writeFile(new URL('preview.html', dir), `<!doctype html><meta charset="utf-8"><body style="margin:0">${page('dark', '#0d1117')}${page('light', '#ffffff')}`.replace(/(src=")profile\//g, '$1'));
console.log(`Rendered the profile card${sample ? ' (sample data)' : ''}. Open profile/preview.html`);