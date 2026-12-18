// Income Tax Calculator: the form, the results, the What-If simulator and the PDF. Every figure comes from /api/tax (the Python engine).
// Nothing typed here is stored: it lives in this page until you leave it.
(() => {
  const root = $('#calc-root');
  const form = $('#calc-form');
  const out = $('#calc-results');
  const tr = (text) => (window.t ? window.t(text) : text);
  const fill = (template, ...values) => values.reduce((text, value, i) => text.replaceAll(`{${i}}`, value), tr(template));
  const money = (n) => `${n < 0 ? '-' : ''}₹${new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(Math.abs(Math.round(n)))}`;
  const percent = (n) => `${new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 }).format(n)}%`;

  // [field, label, note]. "old" marks fields that only count in the Old Tax Regime.
  const GROUPS = [
    { id: 'salary', title: 'Salary', open: true, fields: [
      ['basic', 'Basic salary (with dearness allowance)'], ['hra', 'HRA received'], ['special_allowance', 'Special allowances'],
      ['other_salary', 'Other salary components'], ['bonus', 'Annual bonus and incentives (yearly)'],
    ] },
    { id: 'other', title: 'Other income', open: true, fields: [
      ['other_income', 'Other income, such as interest (yearly)'], ['savings_interest', 'Bank interest (yearly)'],
    ] },
    { id: 'house', title: 'House, rent and loans', fields: [
      ['rent_paid', 'Rent you pay (yearly)', 'old'], ['home_loan_interest_self', 'Home loan interest, house you live in (yearly)', 'old'],
      ['rental_income', 'Rent you receive (yearly)'], ['municipal_tax', 'Municipal tax paid on that house (yearly)'], ['let_out_interest', 'Home loan interest, rented-out house (yearly)'],
    ] },
    { id: 'savings', title: 'Savings and deductions', fields: [
      ['housing_principal', 'Housing loan principal repaid', 'old'], ['ppf', 'PPF investment', 'old'], ['lic', 'LIC premiums', 'old'],
      ['other_80c', 'Other eligible savings (ELSS, EPF, tuition fees)', 'old'], ['nps_self', 'Your own NPS contribution', 'old'], ['employer_nps', 'Employer NPS contribution'],
      ['health_self', 'Health insurance: you and family', 'old'], ['health_parents', 'Health insurance: parents', 'old'], ['education_loan_interest', 'Education loan interest', 'old'],
      ['donations', 'Eligible donation deduction (after the donation’s own rule)', 'old'], ['other_deductions', 'Other legal deductions (not checked by TaxSaathi)', 'old'], ['professional_tax', 'Professional tax paid', 'old'],
    ] },
    { id: 'gains', title: 'Business and capital gains', fields: [
      ['business_income', 'Business or professional income (net profit)'], ['stcg_111a', 'Short-term gain on listed shares or equity funds', 'gains'], ['ltcg_112a', 'Long-term gain on listed shares or equity funds', 'gains'],
    ] },
    { id: 'paid', title: 'Tax already paid', open: true, fields: [['tds', 'TDS already deducted'], ['advance_tax', 'Advance tax already paid']] },
  ];
  const MONEY_FIELDS = GROUPS.flatMap((g) => g.fields.map((f) => f[0]));
  const FLAGS = [['metro', 'I live in a metro city (Delhi, Mumbai, Kolkata, Chennai)'], ['govt_employee', 'I work for the government'], ['parents_senior', 'My parents are senior citizens']];
  const REASONS = {
    ok: 'Counted', capped: 'Reduced to the legal limit', needs_old_regime: 'Not available in the New Tax Regime', not_for_nri: 'Not available to non-residents',
    check_conditions: 'Counted as you entered it. Check the conditions and keep proof.', limited_by_income: 'Limited to your income',
  };
  const NAMES = {
    '80c': 'Savings and loan-principal deduction', '80ccd1b': 'Extra pension (NPS) deduction', '80ccd2': 'Employer pension (NPS) contribution',
    '80d_self': 'Health insurance: you and family', '80d_parents': 'Health insurance: parents', '80e': 'Education loan interest', '80g': 'Donations',
    other: 'Other deductions (not checked)', '80tta': 'Savings-account interest deduction', '80ttb': 'Senior citizens’ interest deduction',
  };
  const REGIME = { new: 'New Tax Regime', old: 'Old Tax Regime' };

  let meta = null;
  let result = null;
  let payload = null;
  let shown = 'new';
  let timer = null;

  const el = (html) => { const box = document.createElement('div'); box.innerHTML = html.trim(); return box.firstElementChild; };
  const esc2 = (text) => String(text).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  async function api(path, body) {
    let response;
    try {
      response = await fetch(path, { method: body ? 'POST' : 'GET', headers: body ? { 'Content-Type': 'application/json' } : {}, body: body && JSON.stringify(body) });
    } catch (error) {
      throw new Error('Cannot reach the server. Check your connection.');
    }
    if (response.status === 401) { location.reload(); throw new Error('Please log in to continue.'); }
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check what you entered and try again.');
    }
    return response;
  }

  // ---------- The form ----------
  function buildForm() {
    const open = form.querySelector('details[data-open]') ? [...form.querySelectorAll('details')].map((d) => d.open) : null;
    const keep = readRaw();
    const years = meta.years.map((y) => `<option value="${y.key}">${esc2(tr(y.key === '2026-27' ? 'Tax Year' : 'FY'))} ${y.key}</option>`).join('');
    const sel = (name, label, options) => `<label class="auth-field"><span>${label}</span><span class="auth-input"><select name="${name}">${options.map(([v, text]) => `<option value="${v}">${esc2(tr(text))}</option>`).join('')}</select></span></label>`;
    form.innerHTML = `
      <h2 class="section-title">Your details</h2>
      <div class="calc-grid">
        <label class="auth-field"><span>Tax year</span><span class="auth-input"><select name="tax_year">${years}</select></span><small id="calc-year-note" class="calc-hint"></small></label>
        ${sel('age_category', tr('Age category'), [['below60', 'Below 60 years'], ['60to79', '60 to 79 years'], ['80plus', '80 years or more']])}
        ${sel('residency', tr('Residential status'), [['resident', 'Resident in India'], ['non_resident', 'Non-resident']])}
        ${sel('salary_period', tr('Salary amounts are'), [['annual', 'Yearly'], ['monthly', 'Monthly']])}
      </div>
      <details class="calc-explain"><summary class="toggle">CTC, gross salary and taxable income are different things</summary>
        <p>CTC is what your employer spends on you. Gross salary is what is paid to you: basic, HRA, allowances and bonus. Taxable income is what is left after the exemptions and deductions that apply. Enter your pay components below, not your CTC.</p>
      </details>
      ${GROUPS.map((g) => `<details class="calc-group" data-group="${g.id}"${g.open ? ' open' : ''}><summary class="section-title">${g.title}</summary>
        <div class="calc-grid">${g.fields.map(([name, label, tag]) => `<label class="auth-field" data-field="${name}"${tag === 'gains' ? ' data-gains' : ''}>
          <span>${label}${tag === 'old' ? ` <em class="calc-tag">${tr('Old regime only')}</em>` : ''}</span>
          <span class="auth-input"><input type="text" inputmode="decimal" name="${name}" autocomplete="off" placeholder="0"></span><small class="calc-error" role="alert"></small></label>`).join('')}
        ${g.id === 'house' ? `<label class="calc-check"><input type="checkbox" name="metro"><span>${FLAGS[0][1]}</span></label>` : ''}
        ${g.id === 'savings' ? `<label class="calc-check"><input type="checkbox" name="govt_employee"><span>${FLAGS[1][1]}</span></label><label class="calc-check"><input type="checkbox" name="parents_senior"><span>${FLAGS[2][1]}</span></label>` : ''}
        </div></details>`).join('')}
      <div class="calc-actions"><button type="submit" class="btn-primary"><span class="material-symbols-outlined" aria-hidden="true">calculate</span>Calculate my tax</button><button type="button" id="calc-reset" class="chip">Reset</button></div>
      <p id="calc-message" class="form-note" role="alert"></p>`;
    if (open) [...form.querySelectorAll('details.calc-group')].forEach((d, i) => { d.open = open[i + 0] ?? d.open; });
    Object.entries(keep).forEach(([name, value]) => { const input = form.elements[name]; if (input) input.type === 'checkbox' ? (input.checked = !!value) : (input.value = value); });
    syncYear();
    $('#calc-reset').addEventListener('click', () => { form.reset(); out.hidden = true; $('#calc-message').textContent = ''; syncYear(); });
  }

  function syncYear() {
    const year = meta.years.find((y) => y.key === form.elements.tax_year.value) || meta.years[0];
    $$('[data-gains]', form).forEach((field) => { field.hidden = !year.gains; });
    const labels = { official: 'Rules read on the Income Tax Department website', secondary: 'Rules checked against published tax guides only', provisional: 'Provisional: not yet read in the Income-tax Act, 2025' };
    $('#calc-year-note').textContent = `${tr(year.act === 'Income-tax Act, 2025' ? 'Income-tax Act, 2025' : 'Income-tax Act, 1961')} · ${tr(labels[year.verification])}`;
    form.elements.salary_period.disabled = false;
  }

  function readRaw() {
    const values = {};
    if (!form.elements) return values;
    [...form.elements].forEach((input) => { if (input.name) values[input.name] = input.type === 'checkbox' ? input.checked : input.value; });
    return values;
  }

  function parse(text) {
    const clean = String(text || '').replace(/[,\s₹]/g, '');
    if (clean === '') return 0;
    return /^\d+(\.\d{1,2})?$/.test(clean) ? Number(clean) : NaN;
  }

  function collect() {
    let bad = false;
    const data = {};
    $$('.calc-error', form).forEach((e) => { e.textContent = ''; });
    ['tax_year', 'age_category', 'residency', 'salary_period'].forEach((name) => { data[name] = form.elements[name].value; });
    ['metro', 'govt_employee', 'parents_senior'].forEach((name) => { data[name] = form.elements[name].checked; });
    MONEY_FIELDS.forEach((name) => {
      const value = parse(form.elements[name].value);
      const note = form.elements[name].closest('label').querySelector('.calc-error');
      if (Number.isNaN(value)) { note.textContent = tr('Enter a positive number, without letters or a minus sign.'); bad = true; } else data[name] = value;
    });
    if (!bad && (data.basic + data.hra + data.special_allowance + data.other_salary + data.bonus + data.other_income + data.savings_interest + data.rental_income + data.business_income + data.stcg_111a + data.ltcg_112a) === 0) {
      $('#calc-message').textContent = tr('Enter at least one income amount to calculate.'); $('#calc-message').dataset.kind = 'error'; return null;
    }
    $('#calc-message').textContent = '';
    if (bad) { $('#calc-message').textContent = tr('Please correct the highlighted amounts.'); $('#calc-message').dataset.kind = 'error'; return null; }
    const year = meta.years.find((y) => y.key === data.tax_year);
    if (!year.gains) { data.stcg_111a = 0; data.ltcg_112a = 0; }
    return data;
  }

  async function calculate(event) {
    event?.preventDefault();
    const data = collect();
    if (!data) return;
    const button = $('button[type=submit]', form);
    button.disabled = true;
    try {
      result = await (await api('/api/tax/calculate', data)).json();
      payload = data;
      shown = result.better === 'old' ? 'old' : 'new';
      renderResults(true);
    } catch (error) {
      $('#calc-message').textContent = tr(error.message); $('#calc-message').dataset.kind = 'error';
    } finally { button.disabled = false; }
  }

  // ---------- The results ----------
  const exempt = (r) => r.exemptions.hra + r.exemptions.standard_deduction + r.exemptions.professional_tax + r.exemptions.home_loan_interest_self;
  const insightText = (item) => fill(item.template, ...item.params.map((p) => p.split(', ').map((x) => tr(x)).join(', ')));

  function compareTable() {
    const n = result.new; const o = result.old;
    const rows = [
      ['Gross annual income', (r) => money(r.gross_income)], ['Exemptions and standard deduction', (r) => money(exempt(r))], ['Eligible deductions', (r) => money(r.deductions_total)],
      ['Taxable income', (r) => money(r.taxable_income)], ['Income tax before rebate', (r) => money(r.tax_before_rebate)], ['Rebate', (r) => money(r.rebate)],
      ['Marginal relief', (r) => money(r.marginal_relief_rebate + r.marginal_relief_surcharge)], ['Surcharge', (r) => money(r.surcharge)], ['Health and Education Cess', (r) => money(r.cess)],
      ['Total estimated tax', (r) => money(r.total_tax), 'total'], ['TDS already paid', (r) => money(r.tds)], ['Advance tax already paid', (r) => money(r.advance_tax)],
      ['Remaining tax to pay (minus: excess paid)', (r) => money(r.balance), 'total'], ['Effective tax rate', (r) => percent(r.effective_rate)],
    ];
    const cls = (r) => (result.better === r ? 'is-better' : '');
    return `<div class="table-scroll"><table class="calc-table"><thead><tr><th></th><th class="${cls('new')}">${tr(REGIME.new)}${result.better === 'new' ? ` <span class="calc-badge">${tr('Lower tax')}</span>` : ''}</th><th class="${cls('old')}">${tr(REGIME.old)}${result.better === 'old' ? ` <span class="calc-badge">${tr('Lower tax')}</span>` : ''}</th></tr></thead>
      <tbody>${rows.map(([label, f, kind]) => `<tr class="${kind || ''}"><th scope="row">${tr(label)}</th><td class="${cls('new')}">${f(n)}</td><td class="${cls('old')}">${f(o)}</td></tr>`).join('')}</tbody></table></div>`;
  }

  function barChart() {
    const top = Math.max(result.new.total_tax, result.old.total_tax, 1);
    const bar = (key, color) => `<div class="calc-bar-row"><span class="calc-bar-label">${tr(REGIME[key])}</span><span class="calc-bar-track"><span class="calc-bar ${color}" style="width:${Math.max(2, (result[key].total_tax / top) * 100)}%"></span></span><strong>${money(result[key].total_tax)}</strong></div>`;
    return `<div class="calc-chart" role="img" aria-label="${esc2(`${tr(REGIME.new)} ${money(result.new.total_tax)}, ${tr(REGIME.old)} ${money(result.old.total_tax)}`)}">${bar('new', 'b-blue')}${bar('old', 'b-saffron')}</div>`;
  }

  function slabChart(r) {
    const rows = r.slabs;
    const top = Math.max(...rows.map((s) => s.tax), 1);
    if (!rows.length) return `<p class="calc-hint">${tr('No taxable income, so there is nothing to split into slabs.')}</p>`;
    return `<div class="calc-chart">${rows.map((s) => `<div class="calc-bar-row"><span class="calc-bar-label">${s.to === null ? fill('Above {0}', money(s.from)) : `${money(s.from)} - ${money(s.to)}`} · ${percent(s.rate * 100)}</span>
      <span class="calc-bar-track"><span class="calc-bar b-blue" style="width:${s.tax ? Math.max(2, (s.tax / top) * 100) : 0}%"></span></span><strong>${money(s.tax)}</strong></div>`).join('')}</div>`;
  }

  function deductionsTable() {
    const lines = result.old.deductions;
    if (!lines.length) return `<p class="calc-hint">${tr('You did not enter any deductions.')}</p>`;
    return `<div class="table-scroll"><table class="calc-table"><thead><tr><th>${tr('Deduction')}</th><th>${tr('You entered')}</th><th>${tr('Counted')}</th><th>${tr('Note')}</th></tr></thead><tbody>${lines.map((d) => `<tr><th scope="row">${tr(NAMES[d.key] || d.key)}</th><td>${money(d.claimed)}</td><td>${money(d.allowed)}</td><td>${tr(REASONS[d.reason] || d.reason)}</td></tr>`).join('')}</tbody></table></div>`;
  }

  function sourcesBlock() {
    const r = result.rules;
    const badge = { official: 'Official source', secondary: 'Published guides only', provisional: 'Provisional' }[r.verification];
    return `<p><strong>${tr(r.act === 'Income-tax Act, 2025' ? 'Income-tax Act, 2025' : 'Income-tax Act, 1961')}</strong> · <span class="calc-badge ${r.verification}">${tr(badge)}</span> · ${fill('Checked on {0}', r.verified_on)}</p>
      <ul>${r.sources.map((s) => `<li><a href="${esc2(s.url)}" target="_blank" rel="noopener">${esc2(s.url)}</a></li>`).join('')}</ul>
      ${r.verification !== 'official' ? `<p class="calc-hint">${tr(r.verification === 'provisional' ? 'These Tax Year 2026-27 figures follow the previous year’s published rates and were not read in the Income-tax Act, 2025 itself.' : 'Part of this year’s rules was checked against published tax guides only, not the Department’s own page.')}</p>` : ''}`;
  }

  function renderResults(scroll) {
    if (!result) return;
    const r = result[shown];
    const better = result.better;
    const lead = better === 'same' ? fill('Both regimes give the same estimated tax of {0}.', money(result.new.total_tax))
      : fill('If you choose the {0}, your estimated tax is {1}. Under the {2} it is {3}. Based on the information entered, the {0} results in an estimated saving of {4}.',
        tr(REGIME[better]), money(result[better].total_tax), tr(REGIME[better === 'new' ? 'old' : 'new']), money(result[better === 'new' ? 'old' : 'new'].total_tax), money(result.saving));
    const kpi = (label, value, hint) => `<div class="calc-kpi"><span>${tr(label)}</span><strong>${value}</strong>${hint ? `<small>${hint}</small>` : ''}</div>`;
    out.innerHTML = `
      <div class="panel calc-lead"><p class="calc-lead-text">${lead}</p><p class="calc-hint">${tr(result.estimate_note)}</p></div>
      <div class="calc-switch" role="group" aria-label="${tr('Show details for')}">
        ${['new', 'old'].map((k) => `<button type="button" class="chip" data-show="${k}" aria-pressed="${shown === k}">${tr(REGIME[k])}</button>`).join('')}
      </div>
      <div class="calc-kpis">
        ${kpi('Estimated total tax', money(r.total_tax), tr(REGIME[shown]))}${kpi('About per month', money(r.monthly_tax))}${kpi('Taxable income', money(r.taxable_income))}
        ${kpi('Effective tax rate', percent(r.effective_rate))}${kpi('Estimated saving by the cheaper regime', money(result.saving), better === 'same' ? '' : tr(REGIME[better]))}
        ${kpi(r.balance < 0 ? 'Excess tax paid' : 'Remaining tax to pay', money(Math.abs(r.balance)), r.tds || r.advance_tax ? fill('TDS {0}, advance tax {1}', money(r.tds), money(r.advance_tax)) : tr('No TDS entered'))}
      </div>
      <div class="panel"><h2 class="section-title">${tr('Old and New Tax Regime side by side')}</h2>${compareTable()}</div>
      <div class="calc-two">
        <div class="panel"><h2 class="section-title">${tr('Estimated tax by regime')}</h2>${barChart()}</div>
        <div class="panel"><h2 class="section-title">${fill('Tax by slab: {0}', tr(REGIME[shown]))}</h2>${slabChart(r)}</div>
      </div>
      <div class="panel"><h2 class="section-title">${tr('Deductions counted in the Old Tax Regime')}</h2>${deductionsTable()}</div>
      <div class="panel"><h2 class="section-title">${tr('Personalized Tax Insights')}</h2><ul class="calc-insights">${result.insights.map((i) => `<li>${insightText(i)}</li>`).join('')}</ul>
        <p class="calc-hint">${tr('These are explanations of your figures, not advice to buy anything. Check each condition before you claim a deduction.')}</p></div>
      <div class="panel" id="calc-whatif"><h2 class="section-title">${tr('What-If Tax Simulator')}</h2><p class="calc-hint">${tr('Change a number and see the estimate move. Your form above is not changed.')}</p><div id="calc-whatif-body"></div></div>
      <div class="panel"><h2 class="section-title">${tr('Rules used and where they come from')}</h2>${sourcesBlock()}</div>
      <div class="calc-actions"><button type="button" id="calc-pdf" class="btn-primary"><span class="material-symbols-outlined" aria-hidden="true">picture_as_pdf</span>${tr('Download PDF summary')}</button></div>
      <p class="disclaimer">${tr(result.consult)}</p>`;
    out.hidden = false;
    $$('[data-show]', out).forEach((b) => b.addEventListener('click', () => { shown = b.dataset.show; renderResults(false); }));
    $('#calc-pdf').addEventListener('click', downloadPdf);
    buildWhatIf();
    if (scroll) out.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  async function downloadPdf() {
    const button = $('#calc-pdf');
    button.disabled = true;
    try {
      const blob = await (await api('/api/tax/pdf', payload)).blob();
      const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: 'taxsaathi-tax-estimate.pdf' });
      document.body.append(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 4000);
    } catch (error) { alert(tr(error.message)); } finally { button.disabled = false; }
  }

  // ---------- What-If ----------
  const WHATIF = [
    ['salary', 'Annual gross salary becomes'], ['extra_80c', 'Extra eligible savings (80C-type) of'], ['rent_paid', 'Yearly rent you pay becomes'], ['hra', 'Yearly HRA received becomes'],
    ['extra_rental', 'Extra yearly rent received'], ['extra_bonus', 'Extra yearly bonus'], ['extra_nps', 'Extra own NPS contribution of'],
  ];
  const k = () => (payload.salary_period === 'monthly' ? 12 : 1);
  const grossSalary = () => (payload.basic + payload.hra + payload.special_allowance + payload.other_salary) * k() + payload.bonus;

  function buildWhatIf() {
    const body = $('#calc-whatif-body');
    body.innerHTML = `<div class="calc-grid">${WHATIF.map(([name, label]) => `<label class="auth-field"><span>${tr(label)}</span><span class="auth-input"><input type="text" inputmode="decimal" data-whatif="${name}" placeholder="${name === 'salary' ? money(grossSalary()) : name === 'rent_paid' ? money(payload.rent_paid) : name === 'hra' ? money(payload.hra * k()) : '0'}"></span></label>`).join('')}</div>
      <div id="calc-whatif-out" aria-live="polite"></div>`;
    $$('[data-whatif]', body).forEach((input) => input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(runWhatIf, 350); }));
  }

  async function runWhatIf() {
    const values = {};
    let any = false;
    $$('[data-whatif]', out).forEach((input) => { const v = parse(input.value); if (input.value.trim() !== '' && !Number.isNaN(v)) { values[input.dataset.whatif] = v; any = true; } });
    const box = $('#calc-whatif-out');
    if (!any) { box.innerHTML = ''; return; }
    const s = { ...payload };
    const notes = [];
    if ('salary' in values) { s.basic = Math.max(0, payload.basic + (values.salary - grossSalary()) / k()); notes.push(fill('Annual gross salary changed from {0} to {1}; the difference is added to basic pay.', money(grossSalary()), money(values.salary))); }
    if ('hra' in values) { s.hra = values.hra / k(); notes.push(fill('Yearly HRA changed from {0} to {1}.', money(payload.hra * k()), money(values.hra))); }
    if ('rent_paid' in values) { s.rent_paid = values.rent_paid; notes.push(fill('Yearly rent changed from {0} to {1}.', money(payload.rent_paid), money(values.rent_paid))); }
    if ('extra_80c' in values) { s.other_80c = payload.other_80c + values.extra_80c; notes.push(fill('{0} more in savings that qualify for the deduction, counted only up to the legal limit and only in the Old Tax Regime.', money(values.extra_80c))); }
    if ('extra_nps' in values) { s.nps_self = payload.nps_self + values.extra_nps; notes.push(fill('{0} more in your own NPS contribution, counted only up to its limit and only in the Old Tax Regime.', money(values.extra_nps))); }
    if ('extra_rental' in values) { s.rental_income = payload.rental_income + values.extra_rental; notes.push(fill('{0} more rent received, taxed after the standard 30% reduction.', money(values.extra_rental))); }
    if ('extra_bonus' in values) { s.bonus = payload.bonus + values.extra_bonus; notes.push(fill('{0} more bonus.', money(values.extra_bonus))); }
    try {
      const next = await (await api('/api/tax/calculate', s)).json();
      const row = (key) => { const change = next[key].total_tax - result[key].total_tax; return `<tr><th scope="row">${tr(REGIME[key])}</th><td>${money(result[key].total_tax)}</td><td>${money(next[key].total_tax)}</td><td class="${change > 0 ? 'up' : change < 0 ? 'down' : ''}">${change === 0 ? tr('No change') : `${change > 0 ? '+' : '-'}${money(Math.abs(change))}`}</td></tr>`; };
      const best = next.better === 'same' ? tr('Both regimes now cost the same.') : fill('After these changes the {0} is cheaper by {1}.', tr(REGIME[next.better]), money(next.saving));
      box.innerHTML = `<div class="table-scroll"><table class="calc-table"><thead><tr><th></th><th>${tr('Now')}</th><th>${tr('After the change')}</th><th>${tr('Change')}</th></tr></thead><tbody>${row('new')}${row('old')}</tbody></table></div>
        <p class="calc-lead-text">${best}</p><p class="calc-hint"><strong>${tr('Assumptions in this simulation')}</strong></p><ul>${notes.map((n) => `<li>${n}</li>`).join('')}<li>${tr('Everything else stays as you entered it. This is an estimate, not a guaranteed saving.')}</li></ul>`;
    } catch (error) { box.innerHTML = `<p class="form-note" data-kind="error">${tr(error.message)}</p>`; }
  }

  // ---------- Start ----------
  function prefill() {
    let data = null;
    try { data = JSON.parse(sessionStorage.getItem('taxsaathi-calc-prefill') || 'null'); sessionStorage.removeItem('taxsaathi-calc-prefill'); } catch (error) { /* none */ }
    if (!data) return false;
    Object.entries(data).forEach(([name, value]) => {
      const input = form.elements[name];
      if (!input) return;
      if (input.type === 'checkbox') input.checked = !!value; else input.value = name.match(/^(tax_year|age_category|residency|salary_period)$/) ? value : String(value);
    });
    syncYear();
    $$('details.calc-group', form).forEach((d) => { d.open = d.open || [...d.querySelectorAll('input[type=text]')].some((i) => i.value); });
    form.requestSubmit();
    return true;
  }

  async function start() {
    try { meta = await (await api('/api/tax/years')).json(); } catch (error) { return; }
    buildForm();
    form.elements.tax_year.value = meta.default;
    syncYear();
    form.addEventListener('submit', calculate);
    form.addEventListener('change', (event) => { if (event.target.name === 'tax_year') syncYear(); });
    form.addEventListener('input', () => { /* nothing is saved while typing */ });
    prefill();
  }

  window.addEventListener('hashchange', () => { if (location.hash === '#calculator' && meta) prefill(); });
  window.addEventListener('languagechange-taxsaathi', () => { if (meta) { const current = readRaw(); buildForm(); Object.entries(current).forEach(([n, v]) => { const i = form.elements[n]; if (i) i.type === 'checkbox' ? (i.checked = !!v) : (i.value = v); }); syncYear(); renderResults(false); } });
  // Wait until signed in: the calculator needs the account session.
  const wait = setInterval(() => { if (!document.body.classList.contains('signed-out') && !document.body.classList.contains('auth-pending')) { clearInterval(wait); start(); } }, 400);
})();
