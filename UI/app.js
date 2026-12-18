/* TaxSaathi front end: page switching, chat, and the four research pages.
   Every paragraph and page number shown here is looked up in /api/announcements. */

const YEARS = ['2025-26', '2024-25', '2023-24', '2022-23', '2021-22'];

const YEAR_INFO = {
  '2025-26': {
    date: '1 February 2025', file: 'bs2025_26.pdf',
    summary: 'New regime slabs now start above ₹4 lakh, and a rebate means no tax up to ₹12 lakh of normal income.',
    highlights: [['159', 'No tax up to ₹12 lakh of normal income'], ['158', 'Revised new regime slabs'], ['(iii)-1', 'Updated return window extended to 4 years']],
  },
  '2024-25': {
    date: '23 July 2024', file: 'bs2024_25.pdf',
    summary: 'Standard deduction raised to ₹75,000 and family pension deduction to ₹25,000. New regime slabs revised.',
    highlights: [['161', 'Standard deduction ₹75,000'], ['162', 'Revised new regime slabs']],
  },
  '2023-24': {
    date: '1 February 2023', file: 'bs2023_24.pdf',
    summary: 'New regime made the default, rebate limit raised to ₹7 lakh, and the highest surcharge cut to 25%.',
    highlights: [['146', 'Rebate limit raised to ₹7 lakh'], ['147', 'Five slabs, exemption limit ₹3 lakh'], ['149', 'Standard deduction extended to the new regime'], ['150', 'Highest surcharge cut to 25%'], ['151', 'Leave encashment exemption ₹25 lakh'], ['152', 'New regime becomes the default']],
  },
  '2022-23': {
    date: '1 February 2022', file: 'bs202223.pdf',
    summary: 'Updated return introduced, 30% tax on virtual digital assets, and NPS parity for state government employees.',
    highlights: [['121', 'Updated return'], ['128', 'NPS deduction parity for state employees'], ['131', '30% tax on virtual digital assets']],
  },
  '2021-22': {
    date: '1 February 2021', file: 'bs202122.pdf',
    summary: 'Filing relief for senior citizens aged 75 and above, and a shorter window for reopening assessments.',
    highlights: [['1', 'Filing relief for senior citizens (75+)'], ['2', 'Reassessment window cut to 3 years'], ['159', 'Faceless Income Tax Appellate Tribunal']],
  },
};

// Each cell is [text, paragraph/annexure number]. A missing year means nothing was announced.
const COMPARISON = [
  ['Basic exemption (new regime)', { '2023-24': ['₹3 lakh', '147'], '2024-25': ['₹3 lakh', '162'], '2025-26': ['₹4 lakh', '158'] }],
  ['No tax up to (rebate)', { '2023-24': ['₹7 lakh', '146'], '2025-26': ['₹12 lakh', '159'] }],
  ['Standard deduction (new regime)', { '2023-24': ['Extended to new regime', '149'], '2024-25': ['₹75,000', '161'] }],
  ['Family pension deduction (new regime)', { '2024-25': ['₹25,000', '161'] }],
  ['Highest surcharge (new regime)', { '2023-24': ['25%', '150'] }],
  ['Leave encashment exemption', { '2023-24': ['₹25 lakh', '151'] }],
  ['Updated return window', { '2022-23': ['Introduced', '121'], '2025-26': ['4 years', '(iii)-1'] }],
  ['Tax on virtual digital assets', { '2022-23': ['30%', '131'] }],
];

// Bar charts of figures the speeches state. [axis label, value, value label, source year, source number]
// "Before" values are the earlier figure quoted in that same paragraph.
const CHARTS = [
  ['No tax up to this income (rebate)', [
    ['Before 2023–24', 5, '₹5 lakh', '2023-24', '146'],
    ['2023–24', 7, '₹7 lakh', '2023-24', '146'],
    ['2025–26', 12, '₹12 lakh', '2025-26', '159'],
  ]],
  ['Basic exemption, new regime', [
    ['Before 2023–24', 2.5, '₹2.5 lakh', '2023-24', '147'],
    ['2023–24', 3, '₹3 lakh', '2023-24', '147'],
    ['2025–26', 4, '₹4 lakh', '2025-26', '158'],
  ]],
  ['Standard deduction, new regime', [
    ['Before 2024–25', 50, '₹50,000', '2024-25', '161'],
    ['2024–25', 75, '₹75,000', '2024-25', '161'],
  ]],
];

const TOPICS = {
  slabs: ['Income Tax Slabs', 'stacked_bar_chart'],
  rebate: ['Rebate & No-Tax Limit', 'shield'],
  standard_deduction: ['Standard Deduction & Pension', 'receipt_long'],
  regime_comparison: ['Old and New Regime', 'swap_horiz'],
  tds_tcs: ['TDS and TCS', 'savings'],
  capital_gains: ['Capital Gains', 'trending_up'],
  filing_compliance: ['Filing & Compliance', 'fact_check'],
  surcharge: ['Surcharge', 'account_balance'],
  direct_tax_general: ['Other Direct Tax Changes', 'menu_book'],
};

const TITLES = {
  ask: 'Ask TaxSaathi',
  years: 'Explore Budget Years',
  compare: 'Compare Tax Changes',
  topics: 'Explore Tax Topics',
  library: 'Budget Source Library',
  tutorials: 'Watch Tutorial',
  calculator: 'Income Tax Calculator',
  profile: 'Profile & Settings',
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const label = (year) => year.replace('-', '–');
const icon = (name, extra = '') => `<span class="material-symbols-outlined ${extra}" aria-hidden="true">${name}</span>`;
const pdfUrl = (file, page) => `/api/pdfs/${encodeURIComponent(file)}#page=${Number(page) || 1}`;
const trim = (text, words) => {
  const parts = String(text).split(/\s+/);
  return parts.length > words ? `${parts.slice(0, words).join(' ')} …` : text;
};

let announcements = [];
const find = (year, number) => announcements.find((a) => a.budget_year === year && a.paragraph_number === number);
const cite = (item) => `<a class="ref" href="${pdfUrl(item.source_filename, item.pdf_page_number)}" target="_blank" rel="noopener">${esc(item.reference)}, p. ${esc(item.pdf_page_number)}</a>`;

function announcementCard(item, title) {
  const long = String(item.announcement).split(/\s+/).length > 55;
  return `<article class="card entry">
    <div class="entry-head">${title ? `<h3>${esc(title)}</h3>` : ''}${cite(item)}</div>
    <p>${esc(trim(item.announcement, 55))}</p>
    ${long ? `<details><summary class="toggle">Read the full text ${icon('expand_more', 'chevron')}</summary><p class="mt-2">${esc(item.announcement)}</p></details>` : ''}
  </article>`;
}

const highlightCards = (year) => YEAR_INFO[year].highlights
  .map(([number, title]) => { const item = find(year, number); return item ? announcementCard(item, title) : ''; })
  .join('');

/* ---------- Page switching ----------
   #years is a list page; #years/2023-24 and #years/2023-24/rebate are pages of their own.
   #topics/<topic> and #library/<year> work the same way. */
const DETAIL_SECTIONS = ['years', 'topics', 'library'];
const scrollSpots = {}; // where each page was scrolled to, restored when you go back up to it
let loadState = 'loading';
let currentHash = null;

function showView() {
  const [first, key, sub] = location.hash.slice(1).split('/');
  const section = TITLES[first] ? first : 'ask';
  const isDetail = Boolean(key) && DETAIL_SECTIONS.includes(section);

  let page = null;
  if (isDetail) {
    page = detailPage(section, key, sub);
    if (!page) { location.replace(`#${section}`); return; } // unknown year or topic
  }

  const hash = location.hash.slice(1);
  const previous = currentHash;
  const open = $('[data-view]:not(.hidden)');
  if (previous !== null && previous !== hash && open) scrollSpots[previous] = open.scrollTop;
  currentHash = hash;

  const name = isDetail ? 'detail' : section;
  $$('[data-view]').forEach((view) => view.classList.toggle('hidden', view.dataset.view !== name));
  $$('[data-nav]').forEach((link) => {
    if (link.dataset.nav === section) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  document.body.dataset.page = section;
  $('#page-title').textContent = TITLES[section];
  document.title = `${page ? `${page.name} — ` : ''}${TITLES[section]} — TaxSaathi`;
  document.body.classList.remove('drawer-open');

  if (page) $('#detail').innerHTML = page.html;
  const view = $(`[data-view="${name}"]`);
  const goingUp = previous !== null && previous.startsWith(`${hash}/`);
  if (previous !== hash && name !== 'ask') view.scrollTop = goingUp ? scrollSpots[hash] || 0 : 0;
  if (page && previous !== null) $('#detail h1')?.focus({ preventScroll: true });
}

// Breadcrumbs plus a back link. Each step is [text, hash]; the last one is the current page.
function trail(steps) {
  const [backText, backHash] = steps[steps.length - 2];
  return `<div class="trail">
    <a class="chip" href="#${backHash}">${icon('arrow_back', 'text-[16px]')}Back to ${backText}</a>
    <nav aria-label="Breadcrumb"><ol class="crumbs">${steps.map(([text, hash], i) => (i === steps.length - 1
      ? `<li aria-current="page">${text}</li>`
      : `<li><a href="#${hash}">${text}</a></li>`)).join('')}</ol></nav>
  </div>`;
}

const heading = (title, intro, action = '') => `<div class="detail-head">
  <div><h1 class="page-title" tabindex="-1">${title}</h1><p class="page-intro">${intro}</p></div>${action}
</div>`;
const pdfButton = (year, text) => `<a href="/api/pdfs/${YEAR_INFO[year].file}" target="_blank" rel="noopener" class="btn-primary">${icon('picture_as_pdf', 'text-[17px]')}${text}</a>`;
const entriesOf = (year, topic) => announcements
  .filter((a) => (!year || a.budget_year === year) && (!topic || a.tax_category === topic))
  .sort((a, b) => a.pdf_page_number - b.pdf_page_number);
const count = (number, word) => `${number} ${number === 1 ? word.replace(/ies$/, 'y') : word}`;

// Returns { name, html } for a detail page, or null if the address names nothing.
function detailPage(section, key, sub) {
  const isTopic = section === 'topics';
  if (!Object.hasOwn(isTopic ? TOPICS : YEAR_INFO, key)) return null;
  if (sub && (section !== 'years' || !Object.hasOwn(TOPICS, sub))) return null;

  const name = isTopic ? TOPICS[key][0] : `Budget ${label(key)}`;
  if (loadState !== 'ready') {
    const message = loadState === 'loading' ? 'Loading the announcements…' : 'Could not load the announcements. Please refresh the page.';
    return { name, html: `${trail([[TITLES[section], section], [name]])}<p class="page-intro" role="status">${message}</p>` };
  }

  if (isTopic) {
    const rows = entriesOf(null, key);
    const years = YEARS.filter((year) => rows.some((a) => a.budget_year === year));
    return {
      name,
      html: `${trail([[TITLES.topics, 'topics'], [name]])}
        ${heading(name, `${count(rows.length, 'entries')} in ${years.length} of 5 budgets. Topics are assigned automatically from keywords, so check the source text.`)}
        ${years.map((year) => `<section class="year-group">
          <h2>Budget ${label(year)}</h2>
          <div class="stack">${rows.filter((a) => a.budget_year === year).map((item) => announcementCard(item)).join('')}</div>
        </section>`).join('') || '<p class="page-intro">No announcements found for this topic.</p>'}`,
    };
  }

  if (sub) { // one topic within one budget
    const topic = TOPICS[sub][0];
    const rows = entriesOf(key, sub);
    return {
      name: `${topic}, ${label(key)}`,
      html: `${trail([[TITLES.years, 'years'], [name, `years/${key}`], [topic]])}
        ${heading(`${topic} in Budget ${label(key)}`, `${count(rows.length, 'entries')}, in the order they appear in the speech.`, pdfButton(key, 'Open speech PDF'))}
        <div class="stack">${rows.map((item) => announcementCard(item)).join('') || '<p class="page-intro">No announcements found for this topic in this budget.</p>'}</div>
        <p><a class="chip" href="#topics/${sub}">${icon('category', 'text-[16px]')}See this topic across all budgets</a></p>`,
    };
  }

  if (section === 'library') {
    return {
      name,
      html: `${trail([[TITLES.library, 'library'], [name]])}
        <section class="panel doc">
          <div class="cover" aria-hidden="true"><small>Union Budget</small><b>${label(key)}</b></div>
          <div class="min-w-0">
            <h1 class="page-title" tabindex="-1">${name} speech</h1>
            <p>Delivered by the Finance Minister on ${YEAR_INFO[key].date}</p>
            <p>${YEAR_INFO[key].file}</p>
            <div class="doc-actions">${pdfButton(key, 'Preview PDF')}<a class="chip" href="#years/${key}">All ${entriesOf(key).length} entries by topic</a></div>
          </div>
        </section>
        <h2 class="section-title">Key excerpts</h2>
        <div class="entry-grid">${highlightCards(key)}</div>`,
    };
  }

  const rows = entriesOf(key);
  return {
    name,
    html: `${trail([[TITLES.years, 'years'], [name]])}
      ${heading(`Union Budget ${label(key)}`, `Presented ${YEAR_INFO[key].date}. ${YEAR_INFO[key].summary}`, pdfButton(key, 'Open speech PDF'))}
      <h2 class="section-title">Key announcements</h2>
      <div class="entry-grid">${highlightCards(key)}</div>
      <h2 class="section-title">All ${rows.length} entries, by topic</h2>
      <div class="topic-grid">${Object.entries(TOPICS).map(([topic, [title, symbol]]) => {
        const total = rows.filter((a) => a.tax_category === topic).length;
        return total ? `<a class="card topic-card" href="#years/${key}/${topic}">${icon(symbol, 'tile')}<span><b>${title}</b><small>${count(total, 'entries')}</small></span></a>` : '';
      }).join('')}</div>`,
  };
}

/* ---------- Chat ---------- */
let lastQuestion = null; // the topic being discussed
let turns = []; // recent turns, so "explain it more simply" works
const FOLLOW_UPS = ['Explain more simply', 'Give me an example', 'Summarise this', 'Explain step by step', 'Compare with previous years'];
let conversationId = null; // the saved conversation being shown
let busy = false;
let chatId = 0; // changes on "New chat", so a late reply is ignored
// Shorter on phones, where the long hint would wrap and be cut off.
const narrow = window.matchMedia('(max-width: 560px)');
const placeholder = () => (narrow.matches ? 'Ask about the Budget…' : 'Ask about slabs, rebates, deductions, TDS…');

function renderMarkdown(text) {
  if (!window.marked || !window.DOMPurify) return `<p class="whitespace-pre-wrap">${esc(text)}</p>`;
  const html = DOMPurify.sanitize(marked.parse(text, { gfm: true, breaks: false }), { FORBID_TAGS: ['img', 'style', 'form'] });
  return html.replace(/<table>/g, '<div class="table-scroll"><table>').replace(/<\/table>/g, '</table></div>');
}

function renderAnswer(reply, data) {
  const sources = data.sources || [];
  const [body, ...notice] = String(data.answer || 'No answer was returned.').split(/\n---\n/);
  const numbers = new Set(sources.map((s) => s.number));
  const html = renderMarkdown(body).replace(/\[(\d{1,3})\]/g, (match, n) => (numbers.has(Number(n)) ? `<button type="button" class="cite" data-cite="${n}" aria-label="Show source ${n}">${n}</button>` : match));

  const items = sources.map((s) => `<li class="source" data-source="${s.number}">
      <span class="cite">${s.number}</span>
      <div class="min-w-0">
        <a href="${pdfUrl(s.source_filename, s.pdf_page_number)}" target="_blank" rel="noopener">Budget ${esc(label(s.budget_year))}, ${esc(s.reference)}, Page ${esc(s.pdf_page_number)}</a>
        ${s.excerpt ? `<details><summary class="toggle">Passage ${icon('expand_more', 'chevron')}</summary><p>${esc(s.excerpt)}</p></details>` : ''}
      </div>
    </li>`).join('');

  reply.innerHTML = `<div class="answer">${html}</div>
    <div class="reply-actions">
      <button type="button" class="chip" data-copy>${icon('content_copy', 'text-[16px]')}<span class="copy-label">Copy</span></button>
      ${data.calculation ? `<button type="button" class="chip" data-open-calculator>${icon('calculate', 'text-[16px]')}Open in Income Tax Calculator</button>` : ''}
      ${items ? `<details class="sources"><summary class="chip">${icon('menu_book', 'text-[16px]')}Sources (${sources.length}) ${icon('expand_more', 'chevron')}</summary><ul>${items}</ul></details>` : ''}
    </div>
    ${notice.length ? `<div class="note">${renderMarkdown(notice.join('\n'))}</div>` : ''}
    ${data.status === 'ok' ? `<div class="follow-ups" role="group" aria-label="Follow-up suggestions">${FOLLOW_UPS.map((text) => `<button type="button" class="chip" data-follow="${text}">${text}</button>`).join('')}</div>` : ''}`;
  $('[data-open-calculator]', reply)?.addEventListener('click', () => {
    try { sessionStorage.setItem('taxsaathi-calc-prefill', JSON.stringify(data.calculation)); } catch (error) { /* storage blocked */ }
    location.hash = 'calculator';
  });
  $$('[data-follow]', reply).forEach((button) => button.addEventListener('click', () => ask(t(button.dataset.follow))));

  const copy = $('[data-copy]', reply);
  const copyLabel = $('.copy-label', copy);
  copy.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText($('.answer', reply).innerText);
      copyLabel.textContent = 'Copied';
    } catch (error) {
      copyLabel.textContent = 'Could not copy';
    }
    setTimeout(() => { copyLabel.textContent = 'Copy'; }, 1500);
  });

  // A citation number in the text opens the source list and highlights that source.
  $$('[data-cite]', reply).forEach((button) => button.addEventListener('click', () => {
    const details = $('.sources', reply);
    const source = $(`[data-source="${button.dataset.cite}"]`, reply);
    if (!details || !source) return;
    details.open = true;
    source.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    source.classList.add('flash');
    setTimeout(() => source.classList.remove('flash'), 1600);
  }));
}

// Grow the box with the text and enable Send only when there is something to send.
function syncInput() {
  const input = $('#chat-input');
  input.style.height = 'auto';
  if (input.scrollHeight) input.style.height = `${input.scrollHeight}px`;
  $('#ask-button').disabled = busy || !input.value.trim();
}

// One question bubble and the empty answer under it.
function addExchange(query) {
  const bubble = document.createElement('div');
  bubble.className = 'msg-user';
  bubble.innerHTML = `<div>${esc(query)}</div>`;
  const message = document.createElement('article');
  message.className = 'msg-bot';
  message.innerHTML = `<div class="reply"><div class="thinking" role="status" aria-label="TaxSaathi is thinking">
      <p>TaxSaathi is thinking…</p>
      <span style="width:92%"></span><span style="width:78%"></span><span style="width:55%"></span>
    </div></div>`;
  $$('.follow-ups').forEach((row) => row.remove()); // suggestions belong to the latest answer
  $('#thread').append(bubble, message);
  $('#chat').classList.add('has-messages');
  $('#chat-input').placeholder = 'Ask a follow-up question…';
  return { bubble, reply: $('.reply', message) };
}

// Keeps what the next question needs. Greetings and clarifying questions count, so "yes" makes sense.
function remember(query, data) {
  if (data.status === 'ok') lastQuestion = data.topic || query;
  if (data.status === 'api_error' || data.status === 'config_error') return;
  const answer = String(data.answer).split(/\n---\n/)[0];
  const kept = answer.length > 850 ? `${answer.slice(0, 600)} … ${answer.slice(-250)}` : answer;
  turns = [...turns, { question: query, answer: kept, topic: lastQuestion || '' }].slice(-4);
}

const currentConversation = () => conversationId;

// Shows a saved conversation again, with its sources, ready for follow-up questions.
function openConversation(saved) {
  newChat();
  conversationId = saved.id;
  saved.messages.forEach((entry) => {
    const { reply } = addExchange(entry.question);
    renderAnswer(reply, entry);
    remember(entry.question, entry);
  });
  syncInput();
  const scroller = $('#scroller');
  const questions = $$('.msg-user', scroller);
  const latest = questions[questions.length - 1];
  requestAnimationFrame(() => {
    if (latest) scroller.scrollTop += latest.getBoundingClientRect().top - scroller.getBoundingClientRect().top - 16;
  });
}

async function ask(question) {
  const query = question.trim();
  if (!query || busy) return;
  busy = true;
  const id = chatId;

  const { bubble, reply } = addExchange(query);
  $('#chat-input').value = '';
  syncInput();
  // Put the new question at the top so the answer reads from its start.
  const scroller = $('#scroller');
  scroller.scrollTo({ top: scroller.scrollTop + bubble.getBoundingClientRect().top - scroller.getBoundingClientRect().top - 16, behavior: 'smooth' });

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, language: currentLanguage(), conversation_id: conversationId, session_context: turns.length ? { last_query: lastQuestion, history: turns } : null }),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    if (id !== chatId) {
      window.refreshHistory?.(); // saved to the conversation it was asked in
      return;
    }
    renderAnswer(reply, data);
    remember(query, data);
    if (data.conversation_id) conversationId = data.conversation_id;
    window.refreshHistory?.();
  } catch (error) {
    if (id !== chatId) return;
    reply.innerHTML = '<p class="error-text">TaxSaathi could not be reached. Please check your connection and try again.</p>';
    $('#chat-input').value = query;
  } finally {
    if (id === chatId) {
      busy = false;
      syncInput();
    }
  }
}

function newChat() {
  chatId += 1;
  busy = false;
  lastQuestion = null;
  turns = [];
  conversationId = null;
  window.markHistory?.();
  $('#thread').innerHTML = '';
  $('#chat').classList.remove('has-messages');
  $('#chat-input').value = '';
  $('#chat-input').placeholder = placeholder();
  location.hash = 'ask';
  document.body.classList.remove('drawer-open');
  syncInput();
}

/* ---------- Explore Budget Years ---------- */
function renderYears() {
  $('#year-cards').innerHTML = YEARS.map((year, i) => `<a href="#years/${year}" class="card year-card rise" style="--i:${i}">
      <b>${label(year)}</b>
      <small>Presented ${YEAR_INFO[year].date}</small>
      <span class="summary">${YEAR_INFO[year].summary}</span>
      <span class="count">${announcements.filter((a) => a.budget_year === year).length} tax entries</span>
    </a>`).join('');
}

/* ---------- Compare Tax Changes ---------- */
const compareYears = new Set(['2023-24', '2024-25', '2025-26']);

function renderCharts() {
  $('#compare-charts').innerHTML = CHARTS.map(([title, points], i) => {
    const max = Math.max(...points.map((p) => p[1]));
    return `<figure class="card chart rise" style="--i:${i}">
      <figcaption><h3>${title}</h3></figcaption>
      <div class="bars">${points.map(([when, value, text], n) => `<div class="bar-col" title="${when}: ${text}">
          <span class="bar-value">${text}</span>
          <div class="bar ${n === points.length - 1 ? 'latest' : ''}" style="height:${(value / max) * 78}%"></div>
        </div>`).join('')}</div>
      <div class="bar-labels">${points.map(([when, , , year, number]) => {
        const item = find(year, number);
        return item ? `<a href="${pdfUrl(item.source_filename, item.pdf_page_number)}" target="_blank" rel="noopener" title="${esc(item.reference)}, page ${esc(item.pdf_page_number)}">${when}</a>` : `<span>${when}</span>`;
      }).join('')}</div>
    </figure>`;
  }).join('');
}

function renderTable() {
  const years = [...YEARS].reverse().filter((year) => compareYears.has(year));
  if (years.length < 2) {
    $('#compare-table').innerHTML = '<p class="table-note">Select at least two budget years to compare.</p>';
    return;
  }
  const rows = COMPARISON.filter(([, cells]) => years.some((year) => cells[year]));
  $('#compare-table').innerHTML = `<table>
    <thead><tr><th scope="col">Tax provision</th>${years.map((year) => `<th scope="col">Budget ${label(year)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(([name, cells]) => {
      const latest = [...years].reverse().find((year) => cells[year]);
      return `<tr><th scope="row">${name}</th>${years.map((year) => {
        if (!cells[year]) return `<td data-year="Budget ${label(year)}"><span class="none">—</span></td>`;
        const [text, number] = cells[year];
        const item = find(year, number);
        return `<td data-year="Budget ${label(year)}" class="${year === latest ? 'latest' : ''}"><div><span class="value">${text}</span>${item ? cite(item) : ''}</div></td>`;
      }).join('')}</tr>`;
    }).join('')}</tbody></table>
    <p class="table-note">Saffron marks the most recent announcement among the selected years. “—” means this table records no new announcement; an earlier rule may still apply.</p>`;
}

function renderCompare() {
  renderCharts();
  $('#compare-chips').innerHTML = [...YEARS].reverse().map((year) => `<button type="button" class="chip" data-compare="${year}" aria-pressed="${compareYears.has(year)}">${label(year)}</button>`).join('');
  $$('[data-compare]').forEach((button) => button.addEventListener('click', () => {
    const year = button.dataset.compare;
    if (compareYears.has(year)) compareYears.delete(year);
    else compareYears.add(year);
    button.setAttribute('aria-pressed', compareYears.has(year));
    renderTable();
  }));
  renderTable();
}

/* ---------- Explore Tax Topics ---------- */
function renderTopics() {
  $('#topic-cards').innerHTML = Object.entries(TOPICS).map(([key, [name, symbol]], i) => {
    const rows = announcements.filter((a) => a.tax_category === key);
    return `<a href="#topics/${key}" class="card topic-card rise" style="--i:${i}">
      ${icon(symbol, 'tile')}
      <span><b>${name}</b><small>${rows.length} entries in ${new Set(rows.map((a) => a.budget_year)).size} of 5 budgets</small></span>
    </a>`;
  }).join('');
}

/* ---------- Budget Source Library ---------- */
function renderLibrary() {
  // The title link covers the whole card; the PDF button sits above it.
  $('#library-cards').innerHTML = YEARS.map((year, i) => `<article class="card doc doc-link rise" style="--i:${i}">
      <div class="cover" aria-hidden="true"><small>Union Budget</small><b>${label(year)}</b></div>
      <div class="min-w-0">
        <h2><a class="stretched" href="#library/${year}">Budget ${label(year)} speech</a></h2>
        <p>Delivered by the Finance Minister on ${YEAR_INFO[year].date}</p>
        <p>${YEAR_INFO[year].file}</p>
        <div class="doc-actions">
          <a href="/api/pdfs/${YEAR_INFO[year].file}" target="_blank" rel="noopener" class="btn-primary above">${icon('picture_as_pdf', 'text-[17px]')}Preview PDF</a>
          <a href="#library/${year}" class="chip above">Key excerpts</a>
        </div>
      </div>
    </article>`).join('');
}

/* ---------- Light and dark ---------- */
const THEME_KEY = 'taxsaathi-theme';

function paintTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $$('[data-theme-choice]').forEach((button) => button.setAttribute('aria-pressed', button.dataset.themeChoice === theme));
  $$('img.logo').forEach((img) => { img.src = theme === 'dark' ? '/static/logo-dark.png' : '/static/logo.png'; });
  $('meta[name="theme-color"]').content = theme === 'dark' ? '#0A182B' : '#F7F5EF';
}

function changeTheme(theme) {
  if (theme === document.documentElement.dataset.theme) return;
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (document.startViewTransition && !still && document.visibilityState === 'visible') {
    document.body.classList.add('theme-swapping');
    const transition = document.startViewTransition(() => paintTheme(theme));
    transition.ready.catch(() => {}); // the browser may skip the animation; the theme still changes
    transition.finished.finally(() => document.body.classList.remove('theme-swapping'));
  } else {
    document.body.classList.add('theme-fading');
    paintTheme(theme);
    setTimeout(() => document.body.classList.remove('theme-fading'), 600);
  }
}

/* ---------- Start ---------- */
async function loadAnnouncements() {
  try {
    const response = await fetch('/api/announcements');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    announcements = (await response.json()).announcements;
    renderYears();
    renderCompare();
    renderTopics();
    renderLibrary();
    loadState = 'ready';
  } catch (error) {
    loadState = 'failed';
    ['#year-cards', '#compare-table', '#topic-cards', '#library-cards'].forEach((id) => {
      $(id).innerHTML = '<p class="error-text">Could not load the announcements. Please refresh the page.</p>';
    });
  }
  if (location.hash.includes('/')) showView(); // opened directly on a detail page
}

window.addEventListener('hashchange', showView);
showView();

$('#ask-form').addEventListener('submit', (event) => {
  event.preventDefault();
  ask($('#chat-input').value);
});
$('#chat-input').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    ask(event.target.value);
  }
});
$('#chat-input').addEventListener('input', syncInput);
$$('[data-prompt]').forEach((button) => button.addEventListener('click', () => {
  location.hash = 'ask';
  ask(t(button.dataset.prompt));
}));
$$('[data-new-chat]').forEach((button) => button.addEventListener('click', newChat));

const isDesktop = () => window.matchMedia('(min-width: 900px)').matches;
$('#close-sidebar').addEventListener('click', () => {
  if (isDesktop()) document.body.classList.add('sidebar-closed');
  else document.body.classList.remove('drawer-open');
});
$('.open-sidebar').addEventListener('click', () => {
  if (isDesktop()) document.body.classList.remove('sidebar-closed');
  else document.body.classList.add('drawer-open');
});
$('#backdrop').addEventListener('click', () => document.body.classList.remove('drawer-open'));
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') document.body.classList.remove('drawer-open');
});

$('#chat-input').placeholder = placeholder();
narrow.addEventListener('change', () => {
  if (!$('#chat').classList.contains('has-messages')) $('#chat-input').placeholder = placeholder();
});

paintTheme(document.documentElement.dataset.theme);
$$('[data-theme-choice]').forEach((button) => button.addEventListener('click', () => {
  try { localStorage.setItem(THEME_KEY, button.dataset.themeChoice); } catch (error) { /* storage blocked */ }
  changeTheme(button.dataset.themeChoice);
}));

setTimeout(() => document.body.classList.remove('booting'), 2400);
loadAnnouncements();
