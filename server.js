import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { fetchAllMatches, loadCachedMatches, loadDiagnostics } from './fetcher.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PORT = 3000;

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

function appendActivityLog(req, action, details, user = 'ysf') {
  try {
    const rawIp = req.headers['x-forwarded-for'] || req.socket.remoteAddress || '127.0.0.1';
    const clientIp = String(rawIp).split(',')[0].trim().replace(/^::ffff:/, '');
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

const server = http.createServer(async (req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, DELETE, HEAD, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-Action');

  if (req.method === 'OPTIONS') {
    res.writeHead(204);
    res.end();
    return;
  }

  const urlObj = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  const reqPath = urlObj.pathname;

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
      appendActivityLog(req, 'DIAG_PROBE', diagnostics.summary || `Diagnostic run checked ${matches.length} fixtures`);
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
          payload.user || 'ysf'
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
    const rawIp = req.headers['x-forwarded-for'] || req.socket.remoteAddress || '127.0.0.1';
    const clientIp = String(rawIp).split(',')[0].trim().replace(/^::ffff:/, '');
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ ip: clientIp, user: 'ysf' }));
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
        diagnostics.summary || `Synced ${matches.length} real fixtures`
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
        'Cache-Control': 'public, max-age=86400',
        'Access-Control-Allow-Origin': '*'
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

        appendActivityLog(req, 'BANNER_CREATE', `Generated custom banner ${filename} (${homeTeam} vs ${awayTeam})`);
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

  // API: Health Check
  if (reqPath === '/api/health') {
    const diag = loadDiagnostics();
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({
      status: 'ok',
      time: new Date().toISOString(),
      overall_health: diag.overall_health || 'UNKNOWN'
    }));
    return;
  }

  if (reqPath.startsWith('/api/')) {
    res.writeHead(404, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ success: false, error: 'API endpoint not found' }));
    return;
  }

  let staticPath = reqPath;
  if (staticPath === '/' || staticPath === '') {
    staticPath = '/index.html';
  }

  const safePath = path.normalize(staticPath).replace(/^(\.\.[\/\\])+/, '');
  let filePath = path.join(__dirname, safePath);

  if (!fs.existsSync(filePath)) {
    const distPath = path.join(__dirname, 'dist', safePath);
    if (fs.existsSync(distPath)) {
      filePath = distPath;
    } else if (/\.(png|jpg|jpeg|webp|gif|svg|json|js|css|ico)$/i.test(safePath)) {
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
