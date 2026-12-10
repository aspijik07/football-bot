import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { fetchAllMatches, loadCachedMatches, loadDiagnostics } from './fetcher.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PORT = 3000;
const AUTH_CONFIG_PATH = path.join(__dirname, 'auth_config.json');
const SESSION_COOKIE_NAME = 'fs_dash_session';
const SESSION_TTL_MS = 12 * 60 * 60 * 1000;
const SESSION_SECRET = process.env.DASHBOARD_SESSION_SECRET || crypto.randomBytes(32).toString('hex');
const LOGIN_ATTEMPTS = new Map();

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon'
};

const TEAM_ALIASES = {
  'maroc': 'Morocco',
  'maghrib': 'Morocco',
  'al maghrib': 'Morocco',
  'bresil': 'Brazil',
  'brasil': 'Brazil',
  'espagne': 'Spain',
  'espana': 'Spain',
  'allemagne': 'Germany',
  'italie': 'Italy',
  'angleterre': 'England',
  'algerie': 'Algeria',
  'tunisie': 'Tunisia',
  'egypte': 'Egypt',
  'pays bas': 'Netherlands',
  'pays-bas': 'Netherlands',
  'hollande': 'Netherlands',
  'belgique': 'Belgium',
  'suisse': 'Switzerland',
  'etats unis': 'United States',
  'usa': 'United States',
  'coree du sud': 'South Korea',
  'arabie saoudite': 'Saudi Arabia',
  'cote divoire': 'Ivory Coast',
  "cote d'ivoire": 'Ivory Coast',
  'cameroun': 'Cameroon',
  'nigeria': 'Nigeria'
};

const ALLOWED_CREST_HOSTS = new Set([
  'a.espncdn.com',
  'a1.espncdn.com',
  'a2.espncdn.com',
  'a3.espncdn.com',
  'a4.espncdn.com',
  'images.fotmob.com',
  'api.sofascore.app',
  'media.api-sports.io',
  'www.thesportsdb.com',
  'r2.thesportsdb.com',
  'upload.wikimedia.org',
  'crests.football-data.org',
  'flagcdn.com',
  'cdn.sportmonks.com',
  'statics-files.tycsports.com'
]);

let TEAMS_CATALOG_CACHE = null;
function getTeamsCatalog() {
  if (Array.isArray(TEAMS_CATALOG_CACHE) && TEAMS_CATALOG_CACHE.length > 0) {
    return TEAMS_CATALOG_CACHE;
  }
  const candidates = [
    path.join(__dirname, 'teams_catalog.json'),
    path.join(__dirname, 'dist', 'teams_catalog.json')
  ];
  for (const p of candidates) {
    if (fs.existsSync(p)) {
      try {
        const parsed = JSON.parse(fs.readFileSync(p, 'utf8'));
        if (Array.isArray(parsed)) {
          TEAMS_CATALOG_CACHE = parsed;
          return TEAMS_CATALOG_CACHE;
        }
      } catch (e) {
        console.warn('Failed reading teams_catalog.json:', e.message);
      }
    }
  }
  return [];
}

function searchCatalogTeams(query, rawQuery = '') {
  const catalog = getTeamsCatalog();
  if (!catalog.length) return [];
  const qLower = String(query || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const rLower = String(rawQuery || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const qNorm = normalizeTeamKey(query);
  const rNorm = normalizeTeamKey(rawQuery);
  const matches = [];

  for (const item of catalog) {
    const nameClean = String(item.name || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
    const nameNorm = normalizeTeamKey(item.name);
    const abbrClean = String(item.abbr || '').toLowerCase().trim();
    const aliases = (item.aliases || []).map(a => String(a || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim());

    let score = 0;
    if (nameClean === qLower || nameClean === rLower || nameNorm === qNorm || (rNorm && nameNorm === rNorm)) {
      score = 220;
    } else if (abbrClean && (abbrClean === qLower || abbrClean === rLower)) {
      score = 195;
    } else if (aliases.some(a => a === qLower || a === rLower)) {
      score = 205;
    } else if (nameClean.startsWith(qLower) || (rLower && nameClean.startsWith(rLower))) {
      score = 170;
    } else if (aliases.some(a => a.startsWith(qLower) || (rLower && a.startsWith(rLower)))) {
      score = 155;
    } else if (qLower.length >= 3 && (nameClean.includes(qLower) || (rLower.length >= 3 && nameClean.includes(rLower)))) {
      score = 130;
    } else if (qLower.length >= 3 && aliases.some(a => a.includes(qLower) || (rLower.length >= 3 && a.includes(rLower)))) {
      score = 115;
    }

    if (score > 0) {
      if (item.isNational) score += 12;
      if (String(item.logo || '').includes('/countries/')) score += 8;
      matches.push({
        name: item.name,
        league: item.league || (item.isNational ? 'National Team' : 'Club'),
        logo: item.logo,
        proxyLogo: item.logo.startsWith('./') || item.logo.startsWith('/') ? item.logo : `/api/crest-proxy?url=${encodeURIComponent(item.logo)}`,
        isNational: Boolean(item.isNational),
        score
      });
    }
  }

  matches.sort((a, b) => b.score - a.score);
  return matches.slice(0, 15);
}

function normalizeTeamKey(name) {
  if (!name) return '';
  let n = String(name).normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const prefixes = ['club atletico ', 'ca ', 'cd ', 'cf ', 'fc ', 'ad ', 'sc '];
  for (const p of prefixes) {
    if (n.startsWith(p)) {
      n = n.slice(p.length);
      break;
    }
  }
  return n.replace(/[^a-z0-9]/g, '');
}

function findLocalCrestFile(query) {
  const crestsDir = path.join(__dirname, 'assets', 'crests');
  if (!fs.existsSync(crestsDir)) return null;
  const qNorm = normalizeTeamKey(query);
  if (!qNorm) return null;
  const files = fs.readdirSync(crestsDir).filter(f => /\.(png|jpg|jpeg|webp)$/i.test(f));
  const exact = files.find(f => f.replace(/\.[^.]+$/, '').toLowerCase() === qNorm);
  if (exact) return `/assets/crests/${exact}`;
  if (qNorm.length >= 4) {
    const partial = files.find(f => {
      const base = f.replace(/\.[^.]+$/, '').toLowerCase();
      return base.includes(qNorm) || qNorm.includes(base);
    });
    if (partial) return `/assets/crests/${partial}`;
  }
  return null;
}

function scoreTeamCandidate(item, query) {
  const q = String(query || '').toLowerCase().trim();
  const name = String(item.displayName || item.name || '').toLowerCase().trim();
  const league = String(item.league || '').toLowerCase();
  const logo = item.logos?.[0]?.href || item.logo || '';
  let score = 0;
  if (name === q) score += 100;
  else if (name.startsWith(q)) score += 60;
  else if (name.includes(q)) score += 30;
  if (logo) score += 25;
  if (logo.includes('/countries/')) score += 20;
  if (/^(fifa\.world|caf\.|uefa\.|conmebol\.|arg\.1|bra\.1|esp\.1|eng\.1|ita\.1|ger\.1|fra\.1)/.test(league)) score += 15;
  if (/\b(u17|u19|u20|u21|u23)\b/.test(name) || league.includes('.w.') || league.includes('wworld') || league.includes('women')) {
    score -= 40;
  }
  return score;
}

function getClientIp(req) {
  const rawIp = req.headers['x-forwarded-for'] || req.socket.remoteAddress || '127.0.0.1';
  return String(rawIp).split(',')[0].trim().replace(/^::ffff:/, '');
}

function appendActivityLog(req, action, details, user = 'ysf') {
  try {
    const clientIp = getClientIp(req);
    const logEntry = {
      id: 'log_' + Date.now() + '_' + Math.random().toString(36).substr(2, 4),
      timestamp: new Date().toISOString(),
      user,
      ip: clientIp,
      action,
      details
    };
    const logsFile = path.join(__dirname, 'activity_logs.json');
    let logs = [];
    if (fs.existsSync(logsFile)) {
      try { logs = JSON.parse(fs.readFileSync(logsFile, 'utf8')); } catch (e) { logs = []; }
    }
    logs.unshift(logEntry);
    if (logs.length > 200) logs = logs.slice(0, 200);
    fs.writeFileSync(logsFile, JSON.stringify(logs, null, 2), 'utf8');
    return logEntry;
  } catch (err) {
    console.warn('Logging error:', err.message);
    return null;
  }
}

function parseCookies(req) {
  const header = String(req.headers.cookie || '');
  const cookies = {};
  if (!header) return cookies;
  for (const part of header.split(';')) {
    const idx = part.indexOf('=');
    if (idx <= 0) continue;
    const key = part.slice(0, idx).trim();
    const val = part.slice(idx + 1).trim();
    try {
      cookies[key] = decodeURIComponent(val);
    } catch {
      cookies[key] = val;
    }
  }
  return cookies;
}

function isHttpsRequest(req) {
  if (req.socket && req.socket.encrypted) return true;
  const proto = String(req.headers['x-forwarded-proto'] || '').split(',')[0].trim().toLowerCase();
  return proto === 'https';
}

function buildSessionCookie(token, req, clear = false) {
  const maxAge = clear ? 0 : Math.floor(SESSION_TTL_MS / 1000);
  const val = clear ? '' : encodeURIComponent(token);
  if (isHttpsRequest(req)) {
    return `${SESSION_COOKIE_NAME}=${val}; Path=/; HttpOnly; Secure; SameSite=None; Partitioned; Max-Age=${maxAge}`;
  }
  return `${SESSION_COOKIE_NAME}=${val}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAge}`;
}

function timingSafeTextEqual(a, b) {
  const hashA = crypto.createHash('sha256').update(String(a || '')).digest();
  const hashB = crypto.createHash('sha256').update(String(b || '')).digest();
  return crypto.timingSafeEqual(hashA, hashB);
}

function getAuthState() {
  const envPass = String(process.env.DASHBOARD_PASS || '').trim();
  const envUser = String(process.env.DASHBOARD_USER || 'admin').trim();
  if (envPass.length > 0) {
    return { mode: 'env', username: envUser || 'admin', password: envPass };
  }
  if (fs.existsSync(AUTH_CONFIG_PATH)) {
    try {
      const parsed = JSON.parse(fs.readFileSync(AUTH_CONFIG_PATH, 'utf8'));
      if (parsed && typeof parsed.username === 'string' && typeof parsed.salt === 'string' && typeof parsed.hash === 'string') {
        return { mode: 'claimed', username: parsed.username, salt: parsed.salt, hash: parsed.hash };
      }
    } catch {}
  }
  return { mode: 'setup_required', username: null };
}

function verifyPasswordAgainstState(inputPass, authState) {
  const pwd = String(inputPass || '');
  if (!pwd) return false;
  if (authState.mode === 'env') {
    return timingSafeTextEqual(pwd, authState.password);
  }
  if (authState.mode === 'claimed') {
    try {
      const derived = crypto.scryptSync(pwd, authState.salt, 64);
      const expected = Buffer.from(authState.hash, 'hex');
      if (derived.length !== expected.length) return false;
      return crypto.timingSafeEqual(derived, expected);
    } catch {
      return false;
    }
  }
  return false;
}

function signSessionToken(username) {
  const payload = {
    u: String(username),
    exp: Date.now() + SESSION_TTL_MS,
    n: crypto.randomBytes(8).toString('hex')
  };
  const payloadB64 = Buffer.from(JSON.stringify(payload), 'utf8').toString('base64url');
  const sigB64 = crypto.createHmac('sha256', SESSION_SECRET).update(payloadB64).digest('base64url');
  return `${payloadB64}.${sigB64}`;
}

function verifySessionRequest(req, authState) {
  if (!authState || authState.mode === 'setup_required') return null;
  const cookies = parseCookies(req);
  const rawToken = cookies[SESSION_COOKIE_NAME];
  if (!rawToken || !rawToken.includes('.')) return null;
  const [payloadB64, sigB64] = rawToken.split('.');
  if (!payloadB64 || !sigB64) return null;
  try {
    const expectedSig = crypto.createHmac('sha256', SESSION_SECRET).update(payloadB64).digest();
    const actualSig = Buffer.from(sigB64, 'base64url');
    if (expectedSig.length !== actualSig.length || !crypto.timingSafeEqual(expectedSig, actualSig)) {
      return null;
    }
    const payload = JSON.parse(Buffer.from(payloadB64, 'base64url').toString('utf8'));
    if (!payload || typeof payload.u !== 'string' || typeof payload.exp !== 'number') return null;
    if (payload.exp <= Date.now()) return null;
    if (!timingSafeTextEqual(payload.u.toLowerCase(), authState.username.toLowerCase())) return null;
    return { username: authState.username };
  } catch {
    return null;
  }
}

function verifySameOriginRequest(req) {
  const secFetchSite = String(req.headers['sec-fetch-site'] || '').toLowerCase();
  if (secFetchSite === 'cross-site') return false;
  if (secFetchSite === 'same-origin') return true;

  const hosts = new Set(
    [req.headers['x-forwarded-host'], req.headers.host]
      .filter(Boolean)
      .map(v => String(v).split(',')[0].trim().toLowerCase())
      .filter(Boolean)
  );

  const origin = req.headers.origin;
  if (origin) {
    try {
      const parsedOrigin = new URL(origin);
      if (hosts.has(parsedOrigin.host.toLowerCase())) return true;
    } catch {
      return false;
    }
  }

  const referer = req.headers.referer;
  if (referer) {
    try {
      const parsedRef = new URL(referer);
      if (hosts.has(parsedRef.host.toLowerCase())) return true;
    } catch {
      return false;
    }
  }

  if (Boolean(req.headers['x-requested-with'])) {
    return true;
  }
  return false;
}

function readJsonBody(req, maxBytes = 16384) {
  return new Promise((resolve, reject) => {
    let body = '';
    let aborted = false;
    req.on('data', chunk => {
      if (aborted) return;
      body += chunk;
      if (body.length > maxBytes) {
        aborted = true;
        reject(new Error('Payload too large'));
      }
    });
    req.on('end', () => {
      if (aborted) return;
      try {
        resolve(JSON.parse(body || '{}'));
      } catch {
        reject(new Error('Invalid JSON body'));
      }
    });
    req.on('error', reject);
  });
}

function resolveInsideBase(baseDir, unsafeRelPath) {
  const cleaned = String(unsafeRelPath || '').replace(/^[/\\]+/, '');
  const resolvedBase = path.resolve(baseDir);
  const resolvedTarget = path.resolve(resolvedBase, cleaned);
  if (resolvedTarget !== resolvedBase && !resolvedTarget.startsWith(resolvedBase + path.sep)) {
    return null;
  }
  return resolvedTarget;
}

function renderAuthGateHtml(mode) {
  const isSetup = mode === 'setup_required';
  const badgeText = isSetup ? 'FIRST-TIME ADMIN SETUP' : 'PRIVATE ACCESS GATE';
  const headingText = isSetup ? 'Initialize Dashboard Admin' : 'Football Broadcast Dashboard';
  const subtitleText = isSetup
    ? 'Create the operator username and password to lock your private dashboard. Your apps on masterdowns.com stay unaffected.'
    : 'Enter your operator credentials to access live match tools, API diagnostics, and Banner Studio.';
  const btnText = isSetup ? 'Create Admin & Unlock' : 'Sign In to Dashboard';

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Access Gate — Football Broadcast Dashboard</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at 20% 20%, #15254a 0%, #0b1329 55%, #060b18 100%);
      color: #f8fafc;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
    }
    .gate-card {
      width: 100%;
      max-width: 420px;
      background: #111a31;
      border: 1px solid #243454;
      border-radius: 14px;
      padding: 32px 28px;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55), 0 0 0 1px rgba(56, 189, 248, 0.08);
    }
    .gate-top {
      display: flex;
      align-items: center;
      gap: 12px;
      margin-bottom: 18px;
    }
    .gate-icon {
      width: 44px;
      height: 44px;
      border-radius: 10px;
      background: rgba(56, 189, 248, 0.12);
      border: 1px solid rgba(56, 189, 248, 0.35);
      display: flex;
      align-items: center;
      justify-content: center;
      color: #38bdf8;
      flex-shrink: 0;
    }
    .gate-badge {
      display: inline-block;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.08em;
      color: #38bdf8;
      background: rgba(56, 189, 248, 0.1);
      border: 1px solid rgba(56, 189, 248, 0.25);
      padding: 3px 8px;
      border-radius: 4px;
      margin-bottom: 4px;
    }
    h1 {
      margin: 0;
      font-size: 1.28rem;
      font-weight: 800;
      color: #ffffff;
      line-height: 1.25;
    }
    .gate-sub {
      margin: 0 0 22px 0;
      font-size: 0.87rem;
      color: #94a3b8;
      line-height: 1.5;
    }
    .field {
      margin-bottom: 15px;
    }
    label {
      display: block;
      font-size: 0.76rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: #cbd5e1;
      margin-bottom: 6px;
    }
    input {
      width: 100%;
      padding: 11px 13px;
      border-radius: 8px;
      border: 1px solid #2b3c60;
      background: #0a1022;
      color: #ffffff;
      font-size: 0.95rem;
      outline: none;
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    input:focus {
      border-color: #38bdf8;
      box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.15);
    }
    .btn-submit {
      width: 100%;
      margin-top: 8px;
      padding: 12px 16px;
      border: none;
      border-radius: 8px;
      background: #38bdf8;
      color: #081226;
      font-weight: 800;
      font-size: 0.95rem;
      cursor: pointer;
      transition: background 0.15s ease, transform 0.1s ease;
    }
    .btn-submit:hover { background: #7dd3fc; transform: translateY(-1px); }
    .btn-submit:disabled { opacity: 0.65; cursor: not-allowed; transform: none; }
    .error-box {
      display: none;
      margin-bottom: 14px;
      padding: 10px 12px;
      border-radius: 8px;
      background: rgba(239, 68, 68, 0.14);
      border: 1px solid rgba(239, 68, 68, 0.4);
      color: #fca5a5;
      font-size: 0.84rem;
    }
    .gate-foot {
      margin-top: 18px;
      padding-top: 14px;
      border-top: 1px solid #1e2b48;
      font-size: 0.75rem;
      color: #64748b;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
  </style>
</head>
<body>
  <div class="gate-card">
    <div class="gate-top">
      <div class="gate-icon">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
      </div>
      <div>
        <div class="gate-badge">${badgeText}</div>
        <h1>${headingText}</h1>
      </div>
    </div>
    <p class="gate-sub">${subtitleText}</p>
    <div id="gate-error" class="error-box"></div>
    <form id="gate-form" autocomplete="on">
      <div class="field">
        <label for="gate-user">Username</label>
        <input id="gate-user" name="username" type="text" required minlength="2" maxlength="40" autocomplete="username" placeholder="e.g. ysf" autofocus>
      </div>
      <div class="field">
        <label for="gate-pass">Password</label>
        <input id="gate-pass" name="password" type="password" required minlength="6" autocomplete="${isSetup ? 'new-password' : 'current-password'}" placeholder="Enter password">
      </div>
      ${isSetup ? `
      <div class="field">
        <label for="gate-pass-confirm">Confirm Password</label>
        <input id="gate-pass-confirm" name="confirmPassword" type="password" required minlength="6" autocomplete="new-password" placeholder="Repeat password">
      </div>` : ''}
      <button type="submit" id="gate-btn" class="btn-submit">${btnText}</button>
    </form>
    <div class="gate-foot">
      <span>HTTP-Only Session Protection</span>
      <span>[STEP 1 ACTIVE]</span>
    </div>
  </div>
  <script>
    const isSetupMode = ${isSetup ? 'true' : 'false'};
    const form = document.getElementById('gate-form');
    const errBox = document.getElementById('gate-error');
    const btn = document.getElementById('gate-btn');

    function showErr(msg) {
      errBox.textContent = msg;
      errBox.style.display = 'block';
    }

    form.addEventListener('submit', async function(e) {
      e.preventDefault();
      errBox.style.display = 'none';
      const username = document.getElementById('gate-user').value.trim();
      const password = document.getElementById('gate-pass').value;
      if (isSetupMode) {
        const confirmVal = document.getElementById('gate-pass-confirm').value;
        if (password !== confirmVal) {
          showErr('Passwords do not match.');
          return;
        }
      }
      btn.disabled = true;
      btn.textContent = isSetupMode ? 'Saving Admin...' : 'Verifying...';
      try {
        const endpoint = isSetupMode ? '/api/auth/setup' : '/api/auth/login';
        const res = await fetch(endpoint, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-Requested-With': 'XMLHttpRequest'
          },
          body: JSON.stringify({ username, password })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.success) {
          showErr(data.error || 'Authentication failed.');
          btn.disabled = false;
          btn.textContent = ${JSON.stringify(btnText)};
          return;
        }
        window.location.replace('/');
      } catch (err) {
        showErr('Connection error. Please try again.');
        btn.disabled = false;
        btn.textContent = ${JSON.stringify(btnText)};
      }
    });
  </script>
</body>
</html>`;
}

const server = http.createServer(async (req, res) => {
  const urlObj = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  const reqPath = urlObj.pathname;
  const authState = getAuthState();

  // 1. Public Health Check (no sensitive data)
  if (reqPath === '/api/health') {
    const diag = loadDiagnostics();
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-cache' });
    res.end(JSON.stringify({
      status: 'ok',
      time: new Date().toISOString(),
      overall_health: diag.overall_health || 'UNKNOWN'
    }));
    return;
  }

  // 2. Public Banner & Crest Assets (kept open for masterdowns.com apps during Step 1)
  if ((req.method === 'GET' || req.method === 'HEAD') && (reqPath.startsWith('/banners/') || reqPath.startsWith('/assets/'))) {
    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Access-Control-Allow-Methods', 'GET, HEAD, OPTIONS');
    const relPath = reqPath.replace(/^\/+/, '');
    let mediaPath = resolveInsideBase(__dirname, relPath);
    if (!mediaPath || !fs.existsSync(mediaPath)) {
      mediaPath = resolveInsideBase(path.join(__dirname, 'dist'), relPath);
    }
    if (!mediaPath || !fs.existsSync(mediaPath)) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('404 Not Found');
      return;
    }
    fs.stat(mediaPath, (err, stats) => {
      if (err || !stats.isFile()) {
        res.writeHead(404, { 'Content-Type': 'text/plain' });
        res.end('404 Not Found');
        return;
      }
      const ext = path.extname(mediaPath).toLowerCase();
      const contentType = MIME_TYPES[ext] || 'application/octet-stream';
      res.writeHead(200, {
        'Content-Type': contentType,
        'Content-Length': stats.size,
        'Cache-Control': 'public, max-age=300'
      });
      if (req.method === 'HEAD') {
        res.end();
        return;
      }
      fs.createReadStream(mediaPath).pipe(res);
    });
    return;
  }

  // 3. Auth Endpoints
  if (reqPath === '/api/auth/status' && req.method === 'GET') {
    const sess = verifySessionRequest(req, authState);
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(JSON.stringify({
      success: true,
      authenticated: Boolean(sess),
      mode: authState.mode,
      user: sess ? sess.username : null
    }));
    return;
  }

  if (reqPath === '/api/auth/setup' && req.method === 'POST') {
    if (!verifySameOriginRequest(req)) {
      res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: 'Invalid request origin' }));
      return;
    }
    if (authState.mode !== 'setup_required') {
      res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: 'Admin account is already configured' }));
      return;
    }
    try {
      const payload = await readJsonBody(req);
      const username = String(payload.username || '').trim();
      const password = String(payload.password || '');
      if (username.length < 2 || username.length > 40 || !/^[a-zA-Z0-9._-]+$/.test(username)) {
        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ success: false, error: 'Username must be 2-40 characters (letters, numbers, ., _, -).' }));
        return;
      }
      if (password.length < 6 || password.length > 128) {
        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ success: false, error: 'Password must be at least 6 characters.' }));
        return;
      }
      const salt = crypto.randomBytes(16).toString('hex');
      const hash = crypto.scryptSync(password, salt, 64).toString('hex');
      const record = { username, salt, hash, createdAt: new Date().toISOString() };
      try {
        fs.writeFileSync(AUTH_CONFIG_PATH, JSON.stringify(record, null, 2), { encoding: 'utf8', flag: 'wx', mode: 0o600 });
      } catch (wxErr) {
        if (wxErr && wxErr.code === 'EEXIST') {
          res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
          res.end(JSON.stringify({ success: false, error: 'Admin account is already configured' }));
          return;
        }
        throw wxErr;
      }
      const token = signSessionToken(username);
      appendActivityLog(req, 'ADMIN_SETUP', `Initialized private dashboard admin account (${username})`, username);
      res.writeHead(200, {
        'Content-Type': 'application/json; charset=utf-8',
        'Set-Cookie': buildSessionCookie(token, req, false),
        'Cache-Control': 'no-store'
      });
      res.end(JSON.stringify({ success: true, user: username }));
    } catch (err) {
      res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: err.message }));
    }
    return;
  }

  if (reqPath === '/api/auth/login' && req.method === 'POST') {
    if (!verifySameOriginRequest(req)) {
      res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: 'Invalid request origin' }));
      return;
    }
    if (authState.mode === 'setup_required') {
      res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: 'Setup required before login' }));
      return;
    }
    const ip = getClientIp(req);
    const tracker = LOGIN_ATTEMPTS.get(ip) || { count: 0, lockedUntil: 0 };
    if (tracker.lockedUntil > Date.now()) {
      const waitSec = Math.ceil((tracker.lockedUntil - Date.now()) / 1000);
      res.writeHead(429, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: `Too many attempts. Retry in ${waitSec}s.` }));
      return;
    }
    try {
      const payload = await readJsonBody(req);
      const inputUser = String(payload.username || '').trim();
      const inputPass = String(payload.password || '');
      const userOk = timingSafeTextEqual(inputUser.toLowerCase(), authState.username.toLowerCase());
      const passOk = verifyPasswordAgainstState(inputPass, authState);

      if (!userOk || !passOk) {
        tracker.count += 1;
        if (tracker.count >= 6) {
          tracker.lockedUntil = Date.now() + 5 * 60 * 1000;
          tracker.count = 0;
        }
        LOGIN_ATTEMPTS.set(ip, tracker);
        appendActivityLog(req, 'LOGIN_FAILED', `Rejected login attempt for user "${inputUser || 'unknown'}"`, inputUser || 'unknown');
        res.writeHead(401, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ success: false, error: 'Invalid username or password.' }));
        return;
      }

      LOGIN_ATTEMPTS.delete(ip);
      const token = signSessionToken(authState.username);
      appendActivityLog(req, 'LOGIN_SUCCESS', `Authenticated dashboard session started`, authState.username);
      res.writeHead(200, {
        'Content-Type': 'application/json; charset=utf-8',
        'Set-Cookie': buildSessionCookie(token, req, false),
        'Cache-Control': 'no-store'
      });
      res.end(JSON.stringify({ success: true, user: authState.username }));
    } catch (err) {
      res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: err.message }));
    }
    return;
  }

  if (reqPath === '/api/auth/logout' && req.method === 'POST') {
    if (!verifySameOriginRequest(req)) {
      res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: 'Invalid request origin' }));
      return;
    }
    const sess = verifySessionRequest(req, authState);
    if (sess) {
      appendActivityLog(req, 'LOGOUT', `Dashboard session signed out`, sess.username);
    }
    res.writeHead(200, {
      'Content-Type': 'application/json; charset=utf-8',
      'Set-Cookie': buildSessionCookie('', req, true),
      'Cache-Control': 'no-store'
    });
    res.end(JSON.stringify({ success: true }));
    return;
  }

  if (reqPath === '/login' && req.method === 'GET') {
    const sess = verifySessionRequest(req, authState);
    if (sess) {
      res.writeHead(302, { Location: '/' });
      res.end();
      return;
    }
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(renderAuthGateHtml(authState.mode));
    return;
  }

  // 4. Enforce Session Authentication on ALL Dashboard Routes & APIs
  const session = verifySessionRequest(req, authState);
  if (!session) {
    if (reqPath.startsWith('/api/') || /\.(json|js|css)$/i.test(reqPath)) {
      res.writeHead(401, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ success: false, error: 'Authentication required' }));
      return;
    }
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(renderAuthGateHtml(authState.mode));
    return;
  }

  // CSRF check for cookie-authenticated mutations
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(req.method) && !verifySameOriginRequest(req)) {
    res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ success: false, error: 'Cross-site request blocked' }));
    return;
  }

  // API: Get Current Matches
  if (reqPath === '/api/matches') {
    try {
      const matches = loadCachedMatches();
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-cache' });
      res.end(JSON.stringify({ success: true, count: matches.length, matches }));
    } catch (err) {
      res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: err.message }));
    }
    return;
  }

  // API: Get Diagnostic Telemetry
  if (reqPath === '/api/diagnostics' && req.method === 'GET') {
    try {
      const diag = loadDiagnostics();
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-cache' });
      res.end(JSON.stringify({ success: true, ...diag }));
    } catch (err) {
      res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: err.message }));
    }
    return;
  }

  // API: Run Live Diagnostic Probe + Sync
  if (reqPath === '/api/diagnostics/run' && (req.method === 'POST' || req.method === 'GET')) {
    try {
      const result = await fetchAllMatches();
      const matches = Array.isArray(result) ? result : (result.matches || []);
      const diagnostics = result.diagnostics || loadDiagnostics();
      appendActivityLog(req, 'DIAG_PROBE', diagnostics.summary || `Diagnostic run checked ${matches.length} fixtures`, session.username);
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({
        success: true,
        count: matches.length,
        matches,
        diagnostics,
        last_updated: new Date().toISOString()
      }));
    } catch (err) {
      res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: err.message }));
    }
    return;
  }

  // API: Clear audit logs
  if (reqPath === '/api/logs' && ((req.method === 'POST' && req.headers['x-action'] === 'clear') || req.method === 'DELETE')) {
    const logsFile = path.join(__dirname, 'activity_logs.json');
    try {
      if (fs.existsSync(logsFile)) fs.writeFileSync(logsFile, '[]', 'utf8');
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: true, message: 'Logs cleared' }));
    } catch (e) {
      res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: e.message }));
    }
    return;
  }

  // API: Get audit logs (Activity Logs)
  if (reqPath === '/api/logs' && req.method === 'GET') {
    const logsFile = path.join(__dirname, 'activity_logs.json');
    let logs = [];
    if (fs.existsSync(logsFile)) {
      try {
        logs = JSON.parse(fs.readFileSync(logsFile, 'utf8'));
      } catch (e) {
        logs = [];
      }
    }
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ success: true, logs }));
    return;
  }

  // API: Record audit log entry
  if (reqPath === '/api/logs' && req.method === 'POST') {
    let body = '';
    req.on('data', chunk => { body += chunk; });
    req.on('end', () => {
      try {
        const payload = JSON.parse(body || '{}');
        const logEntry = appendActivityLog(
          req,
          payload.action || 'UPDATE_ACTION',
          payload.details || 'Operation executed on dashboard',
          payload.user || session.username
        );
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ success: true, entry: logEntry }));
      } catch (err) {
        res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ success: false, error: err.message }));
      }
    });
    return;
  }

  // API: Get Client IP & Info
  if (reqPath === '/api/my-ip') {
    const clientIp = getClientIp(req);
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ ip: clientIp, user: session.username }));
    return;
  }

  // API: Refresh Matches from Live Providers (ZERO Fake Data)
  if (reqPath === '/api/refresh' || reqPath === '/api/update') {
    try {
      console.log('Refreshing live football matches data...');
      const result = await fetchAllMatches();
      const matches = Array.isArray(result) ? result : (result.matches || []);
      const diagnostics = result.diagnostics || loadDiagnostics();

      appendActivityLog(
        req,
        'START_UPDATE',
        diagnostics.summary || `Synced ${matches.length} real fixtures`,
        session.username
      );

      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-cache' });
      res.end(JSON.stringify({
        success: true,
        count: matches.length,
        matches,
        diagnostics,
        last_updated: new Date().toISOString()
      }));
    } catch (err) {
      console.error('Error refreshing matches:', err);
      res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({
        success: false,
        count: 0,
        matches: [],
        diagnostics: loadDiagnostics(),
        error: err.message
      }));
    }
    return;
  }

  // Direct route for matches.json, diagnostics_log.json & teams_catalog.json
  if (reqPath === '/matches.json' || reqPath === '/diagnostics_log.json' || reqPath === '/teams_catalog.json') {
    const jsonPath = path.join(__dirname, reqPath.slice(1));
    if (fs.existsSync(jsonPath)) {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-cache' });
      fs.createReadStream(jsonPath).pipe(res);
      return;
    }
  }

  // API: Search Club or National Team + Resolve Official PNG Crest
  if (reqPath === '/api/team-search' && req.method === 'GET') {
    const rawQ = String(urlObj.searchParams.get('q') || '').trim();
    if (rawQ.length < 2) {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: true, query: rawQ, results: [] }));
      return;
    }

    try {
      const normalizedAlias = TEAM_ALIASES[rawQ.toLowerCase()] || rawQ;
      const results = [];
      const seenKeys = new Set();

      const pushUnique = (entry) => {
        if (!entry || !entry.logo) return;
        const k = `${normalizeTeamKey(entry.name)}|${entry.logo}`;
        if (seenKeys.has(entry.logo) || seenKeys.has(k)) return;
        seenKeys.add(entry.logo);
        seenKeys.add(k);
        results.push(entry);
      };

      // 1. Instant Worldwide Catalog Lookup (216 National Teams + 840+ Global Clubs)
      for (const hit of searchCatalogTeams(normalizedAlias, rawQ)) {
        pushUnique(hit);
      }

      // 2. Local ./assets/crests/ check
      const localCrest = findLocalCrestFile(normalizedAlias) || findLocalCrestFile(rawQ);
      if (localCrest) {
        pushUnique({
          name: normalizedAlias || rawQ,
          league: 'Local Cache',
          logo: localCrest,
          proxyLogo: localCrest,
          isNational: false,
          score: 145
        });
      }

      // 3. Live ESPN & TheSportsDB lookups for any unlisted teams
      const queries = normalizedAlias.toLowerCase() !== rawQ.toLowerCase()
        ? [normalizedAlias, rawQ]
        : [rawQ];

      const liveFetches = [];
      for (const qStr of queries) {
        liveFetches.push((async () => {
          try {
            const searchUrl = `https://site.web.api.espn.com/apis/common/v3/search?query=${encodeURIComponent(qStr)}&limit=12&type=team`;
            const espnRes = await fetch(searchUrl, {
              headers: { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36' },
              signal: AbortSignal.timeout(5000)
            });
            if (!espnRes.ok) return;
            const data = await espnRes.json();
            const soccerItems = (data.items || []).filter(item => item.sport === 'soccer');
            for (const item of soccerItems) {
              const logo = item.logos?.[0]?.href || item.logo || '';
              if (!logo) continue;
              pushUnique({
                name: item.displayName || item.name || qStr,
                league: item.league || 'soccer',
                logo,
                proxyLogo: `/api/crest-proxy?url=${encodeURIComponent(logo)}`,
                isNational: logo.includes('/countries/'),
                score: scoreTeamCandidate(item, qStr)
              });
            }
          } catch {}
        })());
      }

      // Query TheSportsDB (key 123) if catalog + ESPN has fewer than 5 matches
      if (results.length < 5) {
        liveFetches.push((async () => {
          try {
            const tsdbUrl = `https://www.thesportsdb.com/api/v1/json/123/searchteams.php?t=${encodeURIComponent(normalizedAlias)}`;
            const tsRes = await fetch(tsdbUrl, {
              headers: { 'User-Agent': 'Mozilla/5.0' },
              signal: AbortSignal.timeout(5000)
            });
            if (!tsRes.ok) return;
            const data = await tsRes.json();
            for (const t of (data.teams || [])) {
              if (t.strSport !== 'Soccer') continue;
              const logo = t.strBadge || t.strLogo || '';
              if (!logo) continue;
              pushUnique({
                name: t.strTeam,
                league: t.strLeague || t.strCountry || 'Club',
                logo,
                proxyLogo: `/api/crest-proxy?url=${encodeURIComponent(logo)}`,
                isNational: String(t.strLeague || '').toLowerCase().includes('international'),
                score: scoreTeamCandidate({ displayName: t.strTeam, league: t.strLeague || '', logos: [{ href: logo }] }, normalizedAlias)
              });
            }
          } catch {}
        })());
      }

      await Promise.all(liveFetches);

      results.sort((a, b) => b.score - a.score);
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-cache' });
      res.end(JSON.stringify({ success: true, query: rawQ, results: results.slice(0, 12) }));
    } catch (err) {
      res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: err.message, results: [] }));
    }
    return;
  }

  // API: CORS-Safe Image Proxy for Canvas Crest Rendering
  if (reqPath === '/api/crest-proxy' && req.method === 'GET') {
    const targetUrl = String(urlObj.searchParams.get('url') || '').trim();
    if (!targetUrl) {
      res.writeHead(400, { 'Content-Type': 'text/plain' });
      res.end('Missing url');
      return;
    }
    try {
      const parsed = new URL(targetUrl);
      if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') {
        res.writeHead(400, { 'Content-Type': 'text/plain' });
        res.end('Invalid protocol');
        return;
      }
      if (!ALLOWED_CREST_HOSTS.has(parsed.hostname)) {
        res.writeHead(403, { 'Content-Type': 'text/plain' });
        res.end('Host not allowed');
        return;
      }

      const imgRes = await fetch(parsed.toString(), {
        headers: { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36' },
        signal: AbortSignal.timeout(8000)
      });
      if (!imgRes.ok) {
        res.writeHead(imgRes.status, { 'Content-Type': 'text/plain' });
        res.end(`Upstream HTTP ${imgRes.status}`);
        return;
      }
      const buf = Buffer.from(await imgRes.arrayBuffer());
      const contentType = imgRes.headers.get('content-type') || 'image/png';
      res.writeHead(200, {
        'Content-Type': contentType,
        'Content-Length': buf.length,
        'Cache-Control': 'public, max-age=86400'
      });
      res.end(buf);
    } catch (err) {
      res.writeHead(502, { 'Content-Type': 'text/plain' });
      res.end('Proxy fetch failed: ' + err.message);
    }
    return;
  }

  // API: Save Custom Generated Banner into ./banners/
  if (reqPath === '/api/banners/save' && req.method === 'POST') {
    let body = '';
    let tooLarge = false;
    req.on('data', chunk => {
      body += chunk;
      if (body.length > 6 * 1024 * 1024) {
        tooLarge = true;
        res.writeHead(413, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ success: false, error: 'Image payload too large' }));
        req.destroy();
      }
    });
    req.on('end', () => {
      if (tooLarge) return;
      try {
        const payload = JSON.parse(body || '{}');
        const homeTeam = String(payload.homeTeam || 'Home').trim();
        const awayTeam = String(payload.awayTeam || 'Away').trim();
        const dataUrl = String(payload.dataUrl || '').trim();
        const match = dataUrl.match(/^data:image\/(jpeg|jpg|png);base64,([A-Za-z0-9+/=]+)$/);
        if (!match) {
          res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
          res.end(JSON.stringify({ success: false, error: 'Invalid image dataUrl' }));
          return;
        }
        const ext = match[1] === 'png' ? 'png' : 'jpg';
        const hNorm = normalizeTeamKey(homeTeam) || 'home';
        const aNorm = normalizeTeamKey(awayTeam) || 'away';
        const filename = `${hNorm}_${aNorm}.${ext}`;
        const buf = Buffer.from(match[2], 'base64');

        const bannersDir = path.join(__dirname, 'banners');
        fs.mkdirSync(bannersDir, { recursive: true });
        fs.writeFileSync(path.join(bannersDir, filename), buf);

        const distDir = path.join(__dirname, 'dist');
        if (fs.existsSync(distDir)) {
          const distBannersDir = path.join(distDir, 'banners');
          fs.mkdirSync(distBannersDir, { recursive: true });
          fs.writeFileSync(path.join(distBannersDir, filename), buf);
        }

        appendActivityLog(req, 'BANNER_CREATE', `Generated custom banner ${filename} (${homeTeam} vs ${awayTeam})`, session.username);
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({
          success: true,
          filename,
          url: `./banners/${filename}`,
          sizeBytes: buf.length
        }));
      } catch (err) {
        res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ success: false, error: err.message }));
      }
    });
    return;
  }

  // API: List Saved Banners in ./banners/
  if (reqPath === '/api/banners/list' && req.method === 'GET') {
    try {
      const bannersDir = path.join(__dirname, 'banners');
      if (!fs.existsSync(bannersDir)) {
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ success: true, banners: [] }));
        return;
      }
      const files = fs.readdirSync(bannersDir)
        .filter(f => /\.(jpg|jpeg|png)$/i.test(f))
        .map(f => {
          const st = fs.statSync(path.join(bannersDir, f));
          return { filename: f, url: `./banners/${f}`, mtimeMs: st.mtimeMs, sizeBytes: st.size };
        })
        .sort((a, b) => b.mtimeMs - a.mtimeMs);
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-cache' });
      res.end(JSON.stringify({ success: true, banners: files }));
    } catch (err) {
      res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({ success: false, error: err.message, banners: [] }));
    }
    return;
  }

  if (reqPath.startsWith('/api/')) {
    res.writeHead(404, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ success: false, error: 'API endpoint not found' }));
    return;
  }

  // Block direct access to server-side config files
  if (reqPath === '/auth_config.json' || reqPath === '/.env' || reqPath === '/.env.example') {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('404 Not Found');
    return;
  }

  let staticPath = reqPath;
  if (staticPath === '/' || staticPath === '') {
    staticPath = '/index.html';
  }

  const relPath = staticPath.replace(/^[/\\]+/, '');
  let filePath = resolveInsideBase(__dirname, relPath);

  if (!filePath || !fs.existsSync(filePath)) {
    const distPath = resolveInsideBase(path.join(__dirname, 'dist'), relPath);
    if (distPath && fs.existsSync(distPath)) {
      filePath = distPath;
    } else if (/\.(png|jpg|jpeg|webp|gif|svg|json|js|css|ico)$/i.test(relPath)) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('404 File Not Found');
      return;
    } else {
      filePath = path.join(__dirname, 'index.html');
    }
  }

  fs.stat(filePath, (err, stats) => {
    if (err || !stats.isFile()) {
      res.writeHead(404, { 'Content-Type': 'text/plain' });
      res.end('404 Not Found');
      return;
    }

    const ext = path.extname(filePath).toLowerCase();
    const contentType = MIME_TYPES[ext] || 'application/octet-stream';

    res.writeHead(200, {
      'Content-Type': contentType,
      'Content-Length': stats.size,
      'Cache-Control': 'no-cache'
    });

    const stream = fs.createReadStream(filePath);
    stream.pipe(res);
  });
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(`Server running at http://0.0.0.0:${PORT}`);
});
