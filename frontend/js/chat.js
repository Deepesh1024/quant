/**
 * chat.js — Market ChatGPT
 * SSE streaming: event: step | token | done | error
 */

let _isStreaming   = false;
let _portfolioData = null;

window.sendChatMessage = async function () {
  if (_isStreaming) return;
  const input = document.getElementById('chat-input');
  const q     = input.value.trim();
  if (!q) return;
  input.value = '';
  input.style.height = 'auto';
  await _chat(q);
};

window.chatKeydown = function (e) {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); window.sendChatMessage(); }
};

window.sendSuggestion = async function (q) { await _chat(q); };

// ── Main chat function ────────────────────────────────────────────────────────
async function _chat(question) {
  if (_isStreaming) return;
  _isStreaming = true;
  document.getElementById('chat-send-btn').disabled = true;

  _appendBubble('user', question);
  const typingId = 'typing-' + Date.now();
  _appendTyping(typingId);

  try {
    const res = await fetch(`${window.API}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, portfolio: _portfolioData }),
    });
    if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

    document.getElementById(typingId)?.remove();
    const { bodyEl } = _createAssistantBubble();

    // Step loader lives inside bubble, disappears when first token arrives
    const loaderEl = document.createElement('div');
    loaderEl.className = 'step-loader';
    bodyEl.appendChild(loaderEl);

    const answerEl = document.createElement('div');

    const reader = res.body.getReader();
    const dec    = new TextDecoder();
    let buffer = '', steps = [], answer = '', currentEvent = 'message', done = false;

    while (!done) {
      const { done: sd, value } = await reader.read();
      if (sd) break;
      buffer += dec.decode(value, { stream: true });

      let nl;
      while ((nl = buffer.indexOf('\n')) !== -1) {
        const line = buffer.slice(0, nl).replace(/\r$/, '');
        buffer = buffer.slice(nl + 1);

        if (line.startsWith('event:')) {
          currentEvent = line.slice(6).trim();

        } else if (line.startsWith('data:')) {
          const data = line.slice(5).trim();
          if (!data) continue;

          if (currentEvent === 'step') {
            steps.push(data);
            loaderEl.innerHTML = steps.map((s, i) => {
              const cls = i < steps.length - 1 ? 'done' : 'active';
              return `<div class="step-loader-row ${cls}"><span class="step-loader-dot"></span><span>${s}</span></div>`;
            }).join('');
            _scrollToBottom();

          } else if (currentEvent === 'token') {
            if (!answerEl.parentNode) {
              // Collapse loader → answer
              loaderEl.innerHTML = steps.map(s =>
                `<div class="step-loader-row done"><span class="step-loader-dot"></span><span>${s}</span></div>`
              ).join('');
              setTimeout(() => loaderEl.remove(), 500);
              bodyEl.appendChild(answerEl);
            }
            answer += data;
            answerEl.innerHTML = `<div class="stream-text">${_escapeHtml(answer)}<span class="streaming-cursor"></span></div>`;
            _scrollToBottom();

          } else if (currentEvent === 'error') {
            loaderEl.remove();
            if (!answerEl.parentNode) bodyEl.appendChild(answerEl);
            answerEl.innerHTML = `<p class="md-error">${data}</p>`;
            _scrollToBottom();

          } else if (currentEvent === 'done') {
            loaderEl.remove();
            if (!answerEl.parentNode) bodyEl.appendChild(answerEl);
            answerEl.innerHTML = _mdToHtml(answer.trim());
            bodyEl.insertAdjacentHTML('beforeend',
              `<div class="source-badges"><span class="source-badge">NSE Data</span><span class="source-badge">GPT-OSS 120B</span><span class="source-badge">Neuro-Symbolic AI</span></div>`
            );
            _scrollToBottom();
            done = true;
            break;
          }

          currentEvent = 'message';
        }
      }
    }

    // Stream ended without done event
    if (answer && !done) {
      loaderEl.remove();
      if (!answerEl.parentNode) bodyEl.appendChild(answerEl);
      answerEl.innerHTML = _mdToHtml(answer.trim());
      _scrollToBottom();
    }

  } catch (e) {
    document.getElementById(typingId)?.remove();
    _appendBubble('assistant', `Error: ${e.message} — Make sure the server is running.`);
  }

  _isStreaming = false;
  document.getElementById('chat-send-btn').disabled = false;
  document.getElementById('chat-input').focus();
}

// ── Portfolio upload ──────────────────────────────────────────────────────────
window.uploadPortfolio = async function (input) {
  const file = input.files[0];
  if (!file) return;
  const label = document.getElementById('upload-label');
  const zone  = document.getElementById('portfolio-upload');
  label.textContent = 'Uploading…';
  try {
    const fd = new FormData();
    fd.append('file', file);
    const res  = await fetch(`${window.API}/api/portfolio/analyze`, { method: 'POST', body: fd });
    const data = await res.json();
    if (res.ok) {
      _portfolioData = data;
      zone.classList.add('active');
      label.textContent = `✓ ${file.name}`;
      await _chat('Analyse my portfolio — give P&L breakdown, concentration risk, and top recommendations.');
    } else {
      label.textContent = `Error: ${data.detail || 'Upload failed'}`;
    }
  } catch (e) {
    label.textContent = `Error: ${e.message}`;
  }
};

// ── DOM helpers ───────────────────────────────────────────────────────────────
function _appendBubble(role, text) {
  const msgs = document.getElementById('chat-messages');
  const div  = document.createElement('div');
  div.className = `chat-bubble ${role}`;
  div.innerHTML = `
    <div class="bubble-avatar">${role === 'user' ? 'You' : 'AI'}</div>
    <div class="bubble-body">${role === 'user' ? `<p>${_escapeHtml(text)}</p>` : _mdToHtml(text)}</div>`;
  msgs.appendChild(div);
  _scrollToBottom();
}

function _createAssistantBubble() {
  const msgs     = document.getElementById('chat-messages');
  const bubbleEl = document.createElement('div');
  bubbleEl.className = 'chat-bubble assistant';
  const bodyEl = document.createElement('div');
  bodyEl.className = 'bubble-body';
  bubbleEl.innerHTML = '<div class="bubble-avatar">AI</div>';
  bubbleEl.appendChild(bodyEl);
  msgs.appendChild(bubbleEl);
  _scrollToBottom();
  return { bubbleEl, bodyEl };
}

function _appendTyping(id) {
  const msgs = document.getElementById('chat-messages');
  const div  = document.createElement('div');
  div.className = 'chat-bubble assistant';
  div.id = id;
  div.innerHTML = `
    <div class="bubble-avatar">AI</div>
    <div class="bubble-body"><div class="typing-dots"><span></span><span></span><span></span></div></div>`;
  msgs.appendChild(div);
  _scrollToBottom();
}

function _scrollToBottom() {
  const msgs = document.getElementById('chat-messages');
  msgs.scrollTop = msgs.scrollHeight;
}

function _escapeHtml(t) {
  return (t||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// ════════════════════════════════════════════════════════════════════════════
// MARKDOWN PARSER
// The AI output often has inline --- separators and ## headings mid-line.
// Step 0: pre-normalise those into proper newline-separated markdown.
// ════════════════════════════════════════════════════════════════════════════
function _mdToHtml(rawText) {
  if (!rawText) return '';

  // ── Normalise ────────────────────────────────────────────────────────────
  let text = rawText
    .replace(/\r\n/g, '\n').replace(/\r/g, '\n')
    // AI sometimes uses || as row separator
    .replace(/\|\|/g, '|\n|')
    // Expand inline ---## but NOT inside table rows (not preceded/followed by |)
    .replace(/([^|\n])\s*---\s*(#{1,3}\s)/g, '$1\n\n---\n\n$2')
    // Any inline --- not surrounded by | (table sep) and not already on own line
    .replace(/([^|\n\-])\s*---\s*([^|\n\-])/g, '$1\n\n---\n\n$2')
    // Inline ## heading mid-line (not inside tables)
    .replace(/([^|\n])(#{2,3}\s)/g, '$1\n\n$2')
    .trim();

  const lines = text.split('\n');
  const out   = [];
  let i = 0;

  while (i < lines.length) {
    const raw  = lines[i];
    const line = raw.trimEnd();

    // ── H2 ("## Heading") ─────────────────────────────────────────────────
    const h2 = line.match(/^##\s+(.*)/);
    if (h2) { out.push(`<div class="md-h2">${_inline(h2[1])}</div>`); i++; continue; }

    // ── H3 ("### Heading") ────────────────────────────────────────────────
    const h3 = line.match(/^###\s+(.*)/);
    if (h3) { out.push(`<div class="md-h3">${_inline(h3[1])}</div>`); i++; continue; }

    // ── H1 ("# Heading") ─────────────────────────────────────────────────
    const h1 = line.match(/^#\s+(.*)/);
    if (h1) { out.push(`<div class="md-h1">${_inline(h1[1])}</div>`); i++; continue; }

    // ── HR ────────────────────────────────────────────────────────────────
    if (/^-{3,}\s*$/.test(line)) { out.push('<hr class="md-hr">'); i++; continue; }

    // ── Table (row starts with |) ─────────────────────────────────────────
    if (line.trim().startsWith('|')) {
      const tbl = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) { tbl.push(lines[i]); i++; }
      out.push(_renderTable(tbl));
      continue;
    }

    // ── Unordered list ────────────────────────────────────────────────────
    if (/^[-*•]\s/.test(line)) {
      const items = [];
      while (i < lines.length && /^[-*•]\s/.test(lines[i])) {
        items.push(`<li>${_inline(lines[i].replace(/^[-*•]\s+/, ''))}</li>`);
        i++;
      }
      out.push(`<ul class="md-ul">${items.join('')}</ul>`);
      continue;
    }

    // ── Ordered list ──────────────────────────────────────────────────────
    if (/^\d+[.)]\s/.test(line)) {
      const items = [];
      while (i < lines.length && /^\d+[.)]\s/.test(lines[i])) {
        items.push(`<li>${_inline(lines[i].replace(/^\d+[.)]\s+/, ''))}</li>`);
        i++;
      }
      out.push(`<ol class="md-ol">${items.join('')}</ol>`);
      continue;
    }

    // ── Signal / Verdict callout ──────────────────────────────────────────
    if (/^(Signal|Verdict|Overall|Recommendation|Target Price)\b/.test(line)) {
      const block = [];
      while (i < lines.length && lines[i].trim() !== '') { block.push(_inline(lines[i])); i++; }
      out.push(`<div class="md-verdict">${block.join('<br>')}</div>`);
      continue;
    }

    // ── Blank line ────────────────────────────────────────────────────────
    if (line.trim() === '') { out.push('<div class="md-gap"></div>'); i++; continue; }

    // ── Plain paragraph ───────────────────────────────────────────────────
    out.push(`<p class="md-p">${_inline(line)}</p>`);
    i++;
  }

  return out.join('');
}

// ── Inline elements ───────────────────────────────────────────────────────────
function _inline(text) {
  if (!text) return '';
  return text
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/(?<!\w)\*([^*\n]+?)\*/g, '<em>$1</em>')
    .replace(/`([^`]+)`/g, '<code class="md-code">$1</code>')
    .replace(/\[([^\]]+)\]/g, '<span class="src-badge">$1</span>')
    .replace(/【([^】]+)】/g, '<span class="src-badge">$1</span>');
}

// ── Table renderer ────────────────────────────────────────────────────────────
function _renderTable(tableLines) {
  // Remove separator lines like |---|---|
  const rows = tableLines.filter(l => !/^\|\s*[-|: ]+\s*\|?\s*$/.test(l) && l.trim() !== '');
  if (!rows.length) return '';

  const parseRow = l => l.split('|').slice(1, -1).map(c => c.trim());

  const [headerRow, ...bodyRows] = rows;
  const headers = parseRow(headerRow);

  const ths = headers.map(h => `<th>${_inline(h)}</th>`).join('');
  const trs = bodyRows.map(row => {
    const cells = parseRow(row);
    while (cells.length < headers.length) cells.push('');
    return `<tr>${cells.slice(0, headers.length).map(c => `<td>${_inline(c)}</td>`).join('')}</tr>`;
  }).join('');

  return `<div class="md-table-wrap"><table class="md-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table></div>`;
}

// ── Auto resize textarea ──────────────────────────────────────────────────────
document.getElementById('chat-input').addEventListener('input', function () {
  this.style.height = 'auto';
  this.style.height = Math.min(this.scrollHeight, 120) + 'px';
});
