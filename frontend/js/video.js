/**
 * video.js — AI Video Engine tab
 *
 * Key features:
 *  1. preloadVideo() — called at page load. Fires POST /api/video/generate
 *     immediately in the background (server uses a dedicated thread) so the
 *     video is ready or near-ready by the time the user switches to this tab.
 *  2. generateVideo() — manual trigger from the UI. Re-uses the preload if
 *     the server is already running or done.
 *  3. Polling loop shows a progress bar and step list.
 *
 * Thread isolation: the server's BackgroundTasks + threading.Lock ensure this
 * does NOT block the radar/chart/chat endpoints.
 */

let _videoPoller    = null;
let _preloadFired   = false;
let _pollInterval   = 3000;   // ms between status polls

// ── Preload: fire generation at page load ────────────────────────────────────
window.preloadVideo = async function () {
  if (_preloadFired) return;
  _preloadFired = true;

  // Show the preload hint bar on the video tab
  const barWrap = document.getElementById('preload-bar-wrap');
  const bar     = document.getElementById('preload-bar');
  const status  = document.getElementById('preload-status');
  const label   = document.getElementById('preload-label');

  if (barWrap) barWrap.style.display = 'block';
  if (status)  status.style.display  = 'block';

  try {
    const res  = await fetch(`${window.API}/api/video/generate`, { method: 'POST' });
    const data = await res.json();
    // If already running (from a previous open) or just started, begin polling silently
    if (data.status === 'started' || data.status === 'running') {
      _startSilentPoller(bar, label, status);
    } else if (data.status === 'done') {
      _showVideoReady(bar, label, status);
    }
  } catch (e) {
    // Silently fail — preload is best-effort
    if (status) status.style.display = 'none';
    console.info('[preload] Video preload skipped:', e.message);
  }
};

// Silent background poller (doesn't touch the main progress UI)
let _silentPoller = null;
function _startSilentPoller(bar, label, statusEl) {
  let fakeProgress = 0;
  // Animate the gold-teal progress bar sinusoidally to look alive
  _silentPoller = setInterval(async () => {
    try {
      const res  = await fetch(`${window.API}/api/video/status`);
      const data = await res.json();

      // Nudge progress bar forward
      fakeProgress = Math.min(fakeProgress + Math.random() * 8, 92);
      if (bar) bar.style.width = fakeProgress + '%';

      if (data.status === 'done') {
        clearInterval(_silentPoller);
        _showVideoReady(bar, label, statusEl);
      } else if (data.status === 'error') {
        clearInterval(_silentPoller);
        if (statusEl) statusEl.style.display = 'none';
      }
    } catch (e) {
      clearInterval(_silentPoller);
    }
  }, 4000);
}

function _showVideoReady(bar, label, statusEl) {
  if (bar)    { bar.style.width = '100%'; }
  if (label)  { label.textContent = 'Video ready — click Generate to play'; label.style.color = 'var(--green)'; }

  // Show ready badge on video tab nav
  const badge = document.getElementById('video-ready-badge');
  if (badge)  badge.style.display = 'inline-flex';

  // Auto-load the video player without user needing to click
  setTimeout(() => _loadPlayerFromStatus(), 600);
}

async function _loadPlayerFromStatus() {
  try {
    const res  = await fetch(`${window.API}/api/video/status`);
    const data = await res.json();
    if (data.status === 'done') {
      const player      = document.getElementById('video-player');
      const placeholder = document.getElementById('video-placeholder');
      const download    = document.getElementById('video-download');
      const scriptBox   = document.getElementById('video-script-box');
      const scriptText  = document.getElementById('video-script-text');
      const badge       = document.getElementById('video-ready-badge');

      if (player) {
        player.src         = `${window.API}/api/video/file?t=${Date.now()}`;
        player.style.display = 'block';
        if (placeholder) placeholder.style.display = 'none';
      }
      if (download)  download.style.display  = 'block';
      if (badge)     badge.style.display     = 'inline-flex';

      const result = data.result || {};
      if (result.script && scriptBox && scriptText) {
        scriptBox.style.display = 'block';
        scriptText.textContent  = result.script;
      }
    }
  } catch (e) {
    console.warn('Could not auto-load video:', e.message);
  }
}

// ── Manual generate button ────────────────────────────────────────────────────
window.generateVideo = async function () {
  const btn         = document.getElementById('gen-video-btn');
  const progress    = document.getElementById('video-progress');
  const player      = document.getElementById('video-player');
  const download    = document.getElementById('video-download');
  const placeholder = document.getElementById('video-placeholder');
  const stepsList   = document.getElementById('video-steps-list');
  const scriptBox   = document.getElementById('video-script-box');
  const barWrap     = document.getElementById('preload-bar-wrap');

  // Reset UI
  btn.disabled = true;
  btn.innerHTML = '<div class="spinner" style="width:16px;height:16px;border-width:2px;margin:0;"></div> &nbsp;Generating…';
  if (progress)    progress.style.display    = 'block';
  if (stepsList)   stepsList.innerHTML       = '';
  if (scriptBox)   scriptBox.style.display   = 'none';
  if (player)      player.style.display      = 'none';
  if (download)    download.style.display    = 'none';
  if (placeholder) placeholder.style.display = 'none';
  if (barWrap)     barWrap.style.display     = 'none';

  try {
    const res  = await fetch(`${window.API}/api/video/generate`, { method: 'POST' });
    const data = await res.json();
    if (data.status === 'error') throw new Error(data.message);

    // If server says already running or done, just poll
    _videoPoller = setInterval(_pollVideoStatus, _pollInterval);
    // Do one immediate check in case it's already done
    await _pollVideoStatus();
  } catch (e) {
    _resetBtn(btn);
    _appendStep(`Generation error: ${e.message}`, 'error');
  }
};

async function _pollVideoStatus() {
  try {
    const res  = await fetch(`${window.API}/api/video/status`);
    const data = await res.json();

    if (data.status === 'running') {
      const result = data.result || {};
      if (result.steps) _updateSteps(result.steps, false);
      else _updateSteps(['Generating video…'], false);
      return;
    }

    clearInterval(_videoPoller);
    _videoPoller = null;

    if (data.status === 'done') {
      const result = data.result || {};
      _updateSteps(result.steps || ['Done!'], true);

      if (result.script) {
        const scriptBox  = document.getElementById('video-script-box');
        const scriptText = document.getElementById('video-script-text');
        if (scriptBox && scriptText) {
          scriptBox.style.display = 'block';
          scriptText.textContent  = result.script;
        }
      }

      const player   = document.getElementById('video-player');
      const download = document.getElementById('video-download');
      const ph       = document.getElementById('video-placeholder');
      const badge    = document.getElementById('video-ready-badge');
      if (player) {
        player.src         = `${window.API}/api/video/file?t=${Date.now()}`;
        player.style.display = 'block';
        if (ph) ph.style.display = 'none';
      }
      if (download) download.style.display = 'block';
      if (badge)    badge.style.display    = 'inline-flex';

      const btn = document.getElementById('gen-video-btn');
      _resetBtn(btn, 'Generate Again');

    } else if (data.status === 'error') {
      const result = data.result || {};
      _appendStep(`Error: ${result.error || 'Unknown error'}`, 'error');
      _resetBtn(document.getElementById('gen-video-btn'), 'Retry');
    }
  } catch (e) {
    console.error('Poll error:', e);
  }
}

// ── Helpers ──────────────────────────────────────────────────────────────────
function _updateSteps(steps, allDone) {
  const list = document.getElementById('video-steps-list');
  if (!list) return;
  list.innerHTML = steps.map((s, i) => {
    const cls = allDone
      ? 'done'
      : i < steps.length - 1 ? 'done' : 'active';
    return `<div class="video-step ${cls}">
      <div class="step-icon"></div>
      <span>${s}</span>
    </div>`;
  }).join('');
}

function _appendStep(msg, type = '') {
  const list = document.getElementById('video-steps-list');
  if (!list) return;
  const div  = document.createElement('div');
  div.className = `video-step${type === 'error' ? '' : ' done'}`;
  div.innerHTML = `<div class="step-icon"></div><span>${msg}</span>`;
  list.appendChild(div);
}

function _resetBtn(btn, label = 'Generate Today\'s Market Wrap') {
  if (!btn) return;
  btn.disabled = false;
  btn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg> ${label}`;
}
