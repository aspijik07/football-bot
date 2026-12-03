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

  // Direct route for matches.json & diagnostics_log.json
  if (reqPath === '/matches.json' || reqPath === '/diagnostics_log.json') {
    const jsonPath = path.join(__dirname, reqPath.slice(1));
    if (fs.existsSync(jsonPath)) {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-cache' });
      fs.createReadStream(jsonPath).pipe(res);
      return;
    }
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
