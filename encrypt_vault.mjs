import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const DASHBOARD_PASS = String(process.env.DASHBOARD_PASS || '');
const DASHBOARD_USER = String(process.env.DASHBOARD_USER || '').trim();

if (!DASHBOARD_PASS) {
  console.error('ERROR: DASHBOARD_PASS environment variable / GitHub Secret is not set.');
  console.error('Set DASHBOARD_PASS in GitHub Repo -> Settings -> Secrets and variables -> Actions before running.');
  process.exit(1);
}

const INDEX_HTML_PATH = path.join(__dirname, 'index.html');
const MATCHES_PATH = path.join(__dirname, 'matches.json');
const DIAG_PATH = path.join(__dirname, 'diagnostics_log.json');
const BANNERS_DIR = path.join(__dirname, 'banners');
const ASSETS_DIR = path.join(__dirname, 'assets');
const CATALOG_PATH = path.join(__dirname, 'teams_catalog.json');
const OUT_DIR = path.join(__dirname, 'gh_pages_dist');

if (!fs.existsSync(INDEX_HTML_PATH)) {
  console.error('ERROR: index.html not found.');
  process.exit(1);
}

const html = fs.readFileSync(INDEX_HTML_PATH, 'utf8');
let matches = { today: [], tomorrow: [] };
if (fs.existsSync(MATCHES_PATH)) {
  try {
    matches = JSON.parse(fs.readFileSync(MATCHES_PATH, 'utf8'));
  } catch (e) {
    console.warn('Warning: failed parsing matches.json, using empty structure:', e.message);
  }
}

let diagnostics = {};
if (fs.existsSync(DIAG_PATH)) {
  try {
    diagnostics = JSON.parse(fs.readFileSync(DIAG_PATH, 'utf8'));
  } catch (e) {
    console.warn('Warning: failed parsing diagnostics_log.json:', e.message);
  }
}

let bannerFiles = [];
if (fs.existsSync(BANNERS_DIR)) {
  bannerFiles = fs.readdirSync(BANNERS_DIR)
    .filter(f => /\.(jpg|jpeg|png|webp)$/i.test(f))
    .map(f => {
      const st = fs.statSync(path.join(BANNERS_DIR, f));
      return {
        filename: f,
        url: `./banners/${f}`,
        mtimeMs: st.mtimeMs,
        sizeBytes: st.size
      };
    })
    .sort((a, b) => b.mtimeMs - a.mtimeMs);
}

const requireUser = DASHBOARD_USER.length > 0;
const passphrase = requireUser
  ? `${DASHBOARD_USER.toLowerCase()}:${DASHBOARD_PASS}`
  : DASHBOARD_PASS;

const payloadObj = {
  v: 1,
  operator: requireUser ? DASHBOARD_USER : 'admin',
  generatedAt: new Date().toISOString(),
  html,
  matches,
  diagnostics,
  bannerFiles
};

const plaintextBuf = Buffer.from(JSON.stringify(payloadObj), 'utf8');
const salt = crypto.randomBytes(16);
const iv = crypto.randomBytes(12);
const iterations = 310000;

const aesKey = crypto.pbkdf2Sync(Buffer.from(passphrase, 'utf8'), salt, iterations, 32, 'sha256');
const cipher = crypto.createCipheriv('aes-256-gcm', aesKey, iv);
const encrypted = Buffer.concat([cipher.update(plaintextBuf), cipher.final()]);
const authTag = cipher.getAuthTag();
const ctCombined = Buffer.concat([encrypted, authTag]);

const vaultEnvelope = {
  v: 1,
  alg: 'PBKDF2-SHA256-AES-256-GCM',
  iter: iterations,
  requireUser,
  salt: salt.toString('base64'),
  iv: iv.toString('base64'),
  ct: ctCombined.toString('base64')
};

const gateHtml = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Private Access Gate — Football Broadcast Dashboard</title>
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
      max-width: 430px;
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
      font-size: 1.25rem;
      font-weight: 800;
      color: #ffffff;
      line-height: 1.25;
    }
    .gate-sub {
      margin: 0 0 22px 0;
      font-size: 0.86rem;
      color: #94a3b8;
      line-height: 1.5;
    }
    .field {
      margin-bottom: 15px;
    }
    .field.hidden {
      display: none;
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
      font-size: 0.74rem;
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
        <div class="gate-badge">AES-256-GCM VAULT GATE</div>
        <h1>Football Broadcast Dashboard</h1>
      </div>
    </div>
    <p class="gate-sub">This dashboard is cryptographically encrypted. Enter your secret operator credentials to decrypt and unlock in browser memory.</p>
    <div id="gate-error" class="error-box"></div>
    <form id="vault-form" autocomplete="on">
      <div id="user-field" class="field hidden">
        <label for="vault-user">Username</label>
        <input id="vault-user" name="username" type="text" autocomplete="username" placeholder="Enter operator username">
      </div>
      <div class="field">
        <label for="vault-pass">Access Password</label>
        <input id="vault-pass" name="password" type="password" required autocomplete="current-password" placeholder="Enter secret password" autofocus>
      </div>
      <button type="submit" id="vault-btn" class="btn-submit">Decrypt &amp; Open Dashboard</button>
    </form>
    <div class="gate-foot">
      <span>Zero-Secret Public Host</span>
      <span>[PBKDF2 + AES-GCM]</span>
    </div>
  </div>

  <script>
    let vaultMeta = null;
    let failedAttempts = 0;

    function b64ToBytes(b64) {
      const bin = atob(b64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      return bytes;
    }

    function showErr(msg) {
      const box = document.getElementById('gate-error');
      box.textContent = msg;
      box.style.display = 'block';
    }

    function escapeJsonForScript(obj) {
      return JSON.stringify(obj).replace(/<\\//g, '<\\\\/');
    }

    async function loadVaultEnvelope() {
      try {
        const res = await fetch('./vault.enc?t=' + Date.now(), { cache: 'no-store' });
        if (!res.ok) throw new Error('Encrypted vault not found (HTTP ' + res.status + ')');
        vaultMeta = await res.json();
        if (vaultMeta.requireUser) {
          const uf = document.getElementById('user-field');
          const ui = document.getElementById('vault-user');
          uf.classList.remove('hidden');
          ui.required = true;
          ui.focus();
        }
      } catch (err) {
        showErr('Unable to load encrypted vault: ' + err.message);
      }
    }

    function buildVaultShimScript(unlocked) {
      const safeMatches = escapeJsonForScript(unlocked.matches || { today: [], tomorrow: [] });
      const safeDiag = escapeJsonForScript(unlocked.diagnostics || {});
      const safeBanners = escapeJsonForScript(unlocked.bannerFiles || []);
      const safeOperator = JSON.stringify(unlocked.operator || 'admin');
      return '<script>' +
        'window.__VAULT_MODE__ = true;' +
        'window.__VAULT_STATE__ = {' +
        '  matches: ' + safeMatches + ',' +
        '  diagnostics: ' + safeDiag + ',' +
        '  banners: ' + safeBanners + ',' +
        '  operator: ' + safeOperator +
        '};' +
        '(function(){' +
        '  const origFetch = window.fetch.bind(window);' +
        '  window.fetch = function(input, init) {' +
        '    const urlStr = typeof input === "string" ? input : (input && input.url ? input.url : "");' +
        '    const clean = urlStr.split("?")[0];' +
        '    if (clean === "matches.json" || clean === "./matches.json" || clean === "/matches.json") {' +
        '      return Promise.resolve(new Response(JSON.stringify(window.__VAULT_STATE__.matches), { status: 200, headers: { "Content-Type": "application/json" } }));' +
        '    }' +
        '    if (clean === "/api/matches") {' +
        '      const m = window.__VAULT_STATE__.matches;' +
        '      const arr = Array.isArray(m) ? m : [].concat(m.today || [], m.tomorrow || []);' +
        '      return Promise.resolve(new Response(JSON.stringify({ success: true, count: arr.length, matches: arr }), { status: 200, headers: { "Content-Type": "application/json" } }));' +
        '    }' +
        '    if (clean === "diagnostics_log.json" || clean === "./diagnostics_log.json" || clean === "/diagnostics_log.json" || clean === "/api/diagnostics") {' +
        '      return Promise.resolve(new Response(JSON.stringify(Object.assign({ success: true }, window.__VAULT_STATE__.diagnostics)), { status: 200, headers: { "Content-Type": "application/json" } }));' +
        '    }' +
        '    if (clean === "/api/my-ip") {' +
        '      return Promise.resolve(new Response(JSON.stringify({ ip: "Encrypted Vault", user: window.__VAULT_STATE__.operator }), { status: 200, headers: { "Content-Type": "application/json" } }));' +
        '    }' +
        '    if (clean === "/api/banners/list") {' +
        '      return Promise.resolve(new Response(JSON.stringify({ success: true, banners: window.__VAULT_STATE__.banners }), { status: 200, headers: { "Content-Type": "application/json" } }));' +
        '    }' +
        '    if (clean === "/api/logs" && (!init || !init.method || init.method === "GET")) {' +
        '      return Promise.resolve(new Response(JSON.stringify({ success: true, logs: [] }), { status: 200, headers: { "Content-Type": "application/json" } }));' +
        '    }' +
        '    return origFetch(input, init);' +
        '  };' +
        '})();' +
        '<\\/script>';
    }

    document.getElementById('vault-form').addEventListener('submit', async function(e) {
      e.preventDefault();
      const errBox = document.getElementById('gate-error');
      const btn = document.getElementById('vault-btn');
      errBox.style.display = 'none';

      if (!vaultMeta) {
        await loadVaultEnvelope();
        if (!vaultMeta) return;
      }

      const passVal = document.getElementById('vault-pass').value;
      const userVal = document.getElementById('vault-user').value.trim().toLowerCase();
      const passphrase = vaultMeta.requireUser ? (userVal + ':' + passVal) : passVal;

      btn.disabled = true;
      btn.textContent = 'Decrypting AES-256-GCM...';

      try {
        const enc = new TextEncoder();
        const baseKey = await window.crypto.subtle.importKey(
          'raw',
          enc.encode(passphrase),
          'PBKDF2',
          false,
          ['deriveKey']
        );
        const aesKey = await window.crypto.subtle.deriveKey(
          {
            name: 'PBKDF2',
            salt: b64ToBytes(vaultMeta.salt),
            iterations: vaultMeta.iter || 310000,
            hash: 'SHA-256'
          },
          baseKey,
          { name: 'AES-GCM', length: 256 },
          false,
          ['decrypt']
        );
        const plainBuf = await window.crypto.subtle.decrypt(
          {
            name: 'AES-GCM',
            iv: b64ToBytes(vaultMeta.iv)
          },
          aesKey,
          b64ToBytes(vaultMeta.ct)
        );

        const decodedJson = new TextDecoder().decode(plainBuf);
        const unlocked = JSON.parse(decodedJson);
        const shim = buildVaultShimScript(unlocked);
        let fullHtml = String(unlocked.html || '');
        if (/<head[^>]*>/i.test(fullHtml)) {
          fullHtml = fullHtml.replace(/<head[^>]*>/i, match => match + '\\n' + shim);
        } else {
          fullHtml = shim + fullHtml;
        }
        document.open();
        document.write(fullHtml);
        document.close();
      } catch (err) {
        failedAttempts += 1;
        const waitMs = Math.min(failedAttempts * 600, 3000);
        setTimeout(() => {
          showErr('Access denied: invalid credentials.');
          btn.disabled = false;
          btn.textContent = 'Decrypt & Open Dashboard';
        }, waitMs);
      }
    });

    loadVaultEnvelope();
  </script>
</body>
</html>
`;

fs.rmSync(OUT_DIR, { recursive: true, force: true });
fs.mkdirSync(OUT_DIR, { recursive: true });
fs.writeFileSync(path.join(OUT_DIR, '.nojekyll'), '', 'utf8');
fs.writeFileSync(path.join(OUT_DIR, 'vault.enc'), JSON.stringify(vaultEnvelope), 'utf8');
fs.writeFileSync(path.join(OUT_DIR, 'index.html'), gateHtml, 'utf8');

if (fs.existsSync(BANNERS_DIR)) {
  fs.cpSync(BANNERS_DIR, path.join(OUT_DIR, 'banners'), { recursive: true });
}
if (fs.existsSync(ASSETS_DIR)) {
  fs.cpSync(ASSETS_DIR, path.join(OUT_DIR, 'assets'), { recursive: true });
}
if (fs.existsSync(CATALOG_PATH)) {
  fs.copyFileSync(CATALOG_PATH, path.join(OUT_DIR, 'teams_catalog.json'));
}

console.log(`Encrypted vault built cleanly in ${OUT_DIR}:`);
console.log(`- requireUser: ${requireUser}`);
console.log(`- vault.enc bytes: ${fs.statSync(path.join(OUT_DIR, 'vault.enc')).size}`);
console.log(`- public banners copied: ${bannerFiles.length}`);
