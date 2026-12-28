(() => {
  const numeric = {
    pnl_trailing_min_gain_percent: 50,
    pnl_trailing_fee_bps: 5.5,
    pnl_trailing_slippage_bps: 2
  };
  const id = name => document.getElementById(name);

  function visibility() {
    const mode = id('pnl_trailing_close_scope')?.value || 'all';
    const gain = id('pnl_trailing_min_gain_percent');
    if (gain) gain.closest('label').hidden = mode !== 'gain_threshold';
    for (const name of ['pnl_trailing_fee_bps', 'pnl_trailing_slippage_bps']) {
      const input = id(name);
      if (input) input.closest('label').hidden = mode !== 'profitable';
    }
  }

  function changed() {
    const mode = id('pnl_trailing_close_scope');
    if (mode) formDraft.pnl_trailing_close_scope = mode.value;
    for (const name of Object.keys(numeric)) {
      const input = id(name);
      if (input) formDraft[name] = Number(input.value);
    }
    dirty = true;
    visibility();
    if (typeof syncSettingsSaveButtons === 'function') syncSettingsSaveButtons();
  }

  function mount() {
    const anchor = id('pnl_trailing_drop_dollars')?.closest('label');
    if (!anchor || id('pnl_trailing_close_scope')) return;
    const cfg = formDraft || {};
    const label = document.createElement('label');
    label.htmlFor = 'pnl_trailing_close_scope';
    label.append(document.createTextNode('Combined trailing: positions to close'));
    const select = document.createElement('select');
    select.id = label.htmlFor;
    for (const [value, text] of [
      ['all', 'Close all positions'],
      ['profitable', 'Close only profitable positions'],
      ['gain_threshold', 'Close only positions above minimum price gain']
    ]) {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = text;
      select.append(option);
    }
    select.value = cfg.pnl_trailing_close_scope || 'all';
    select.addEventListener('change', changed);
    label.append(select);

    const gain = field('Minimum favorable price gain (%)',
      'pnl_trailing_min_gain_percent',
      cfg.pnl_trailing_min_gain_percent ?? 50, 'number',
      {min: '0', max: '1000000', step: '0.1'});
    gain.title = 'Only positions strictly above this unleveraged price gain are selected. This closes the whole position, not a percentage of its quantity. Other exits remain active.';
    const fees = field('Estimated fees per side (basis points)',
      'pnl_trailing_fee_bps', cfg.pnl_trailing_fee_bps ?? 5.5,
      'number', {min: '0', max: '100', step: '0.1'});
    const slip = field('Estimated exit slippage (basis points)',
      'pnl_trailing_slippage_bps', cfg.pnl_trailing_slippage_bps ?? 2,
      'number', {min: '0', max: '100', step: '0.1'});
    fees.title = 'Used to estimate whether a position is profitable after costs; actual execution can differ.';
    for (const element of [gain, fees, slip]) {
      element.querySelector('input').addEventListener('input', changed);
    }
    anchor.after(label, gain, fees, slip);
    visibility();
  }

  const originalCollect = collect;
  collect = function(...args) {
    const cfg = originalCollect.apply(this, args);
    cfg.pnl_trailing_close_scope =
      id('pnl_trailing_close_scope')?.value || cfg.pnl_trailing_close_scope || 'all';
    for (const [name, fallback] of Object.entries(numeric)) {
      cfg[name] = id(name) ? Number(id(name).value) : (cfg[name] ?? fallback);
    }
    return cfg;
  };
  const originalRender = renderSettings;
  renderSettings = function(...args) {
    const result = originalRender.apply(this, args);
    mount();
    if (typeof syncSettingsSaveButtons === 'function') syncSettingsSaveButtons();
    return result;
  };
  mount();
})();
