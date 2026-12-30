(() => {
  const presets=window.THOTHRebuildPresets;
  const MACD='macd_daily_open_thursday';
  const id=name=>document.getElementById(name);
  const ownIds=['macd_fast','macd_slow','macd_signal',
    'macd_daily_open_filter','rebuild_macd_schedule_enabled'];

  function populate() {
    const select=id('strategyLogic');
    if (!select) return;
    let group=[...select.querySelectorAll('optgroup')]
      .find(element=>/custom|combined/i.test(element.label));
    if (!group) {
      group=document.createElement('optgroup');
      group.label='Custom Strategies';
      select.append(group);
    }
    for (const [key,preset] of Object.entries(presets)) {
      let option=[...select.options].find(element=>element.value===key);
      if (!option) {
        option=document.createElement('option');
        option.value=key;
      }
      option.textContent=preset.name;
      group.append(option);
    }
    if (formDraft && presets[formDraft.strategy]) select.value=formDraft.strategy;
  }

  function describe() {
    if (id('strategyLogic')?.value === 'ob_strength_1h_standalone') {
      const description=id('strategyDescription');
      if(description) description.textContent='OB Strength 1h · All week (168 hours) · OB-only entries. Defaults: $50 market value per position, maximum 10 positions, $1 stop, per-coin trailing $2 activation / $0.10 giveback. Settings and coin selections remain editable. Open positions remain managed outside entry hours.';
      return;
    }

    const element=id('strategyDescription');
    const key=id('strategyLogic')?.value;
    if (!element || !presets[key]) return;
    if (key===MACD) {
      const cfg=formDraft;
      element.textContent=`Completed ${cfg.timeframe}m MACD ${cfg.macd_fast}/${cfg.macd_slow}/${cfg.macd_signal}; UTC daily-open permission ${cfg.macd_daily_open_filter?'enabled':'disabled'}; ${cfg.entry_profile?.schedule_enabled?'Thursday entries, New York time':'weekly entry restriction disabled'}. Opposite MACD exits remain monitored outside entry hours. Defaults and coin selections can be edited before saving.`;
    } else {
      element.textContent='OB Strength 1h · strict 72 New York entry hours/week · OB-only entries. Tested defaults: $100 market value per position, maximum 50 positions, $0.50 stop, per-coin trailing $2 activation / $0.10 giveback. Risk settings and coin selections remain editable. Open positions remain managed outside entry hours.';
    }
  }

  function changed() {
    for (const name of ['macd_fast','macd_slow','macd_signal']) {
      if (id(name)) formDraft[name]=Number(id(name).value);
    }
    if (id('macd_daily_open_filter'))
      formDraft.macd_daily_open_filter=id('macd_daily_open_filter').checked;
    if (id('rebuild_macd_schedule_enabled')) {
      formDraft.entry_profile={...formDraft.entry_profile,
        schedule_enabled:id('rebuild_macd_schedule_enabled').checked};
    }
    dirty=true;
    describe();
    if (typeof syncSettingsSaveButtons==='function') syncSettingsSaveButtons();
  }

  function choose(key) {
    if(key==='ob_strength_1h_standalone' && Array.isArray(formDraft?.symbols)){
      presets[key].symbols=[...formDraft.symbols];
    }

    const preset=presets[key];
    if (!preset) return;
    const previous=collect();
    const lists=structuredClone(previous.saved_symbol_lists||{});
    lists.crypto_ob_all50_candidates=[...preset.symbols];
    const draft={...previous,...structuredClone(preset.settings),
      symbols:[...preset.symbols],saved_symbol_lists:lists,
      active_symbol_list:'crypto_ob_all50_candidates'};
    try {
      renderSettingsDraft(draft);
    } catch (error) {
      if (typeof message==='function')
        message('Could not apply strategy draft: '+error.message);
      throw error;
    }
  }

  function mount() {
    populate();
    for (const name of ownIds) id(name)?.closest('label')?.remove();
    id('rebuildRestoreDefaults')?.remove();
    const key=id('strategyLogic')?.value;
    if (!presets[key]) return;
    const anchor=id('strategyTf')?.closest('label') ||
      id('strategyLogic')?.closest('label');
    if (!anchor) return;
    const elements=[];
    if (key===MACD) {
      for (const [label,name] of [
        ['MACD fast EMA period','macd_fast'],
        ['MACD slow EMA period','macd_slow'],
        ['MACD signal EMA period','macd_signal']]) {
        const element=field(label,name,formDraft[name],'number',
          {min:name==='macd_slow'?'2':'1',max:'500',step:'1'});
        element.querySelector('input').addEventListener('input',changed);
        elements.push(element);
      }
      const daily=field('UTC daily-open permission','macd_daily_open_filter',
        formDraft.macd_daily_open_filter,'checkbox');
      const schedule=field('Thursday entry schedule (New York)',
        'rebuild_macd_schedule_enabled',
        formDraft.entry_profile?.schedule_enabled??true,'checkbox');
      for (const element of [daily,schedule]) {
        element.querySelector('input').addEventListener('change',changed);
        elements.push(element);
      }
    }
    const restore=document.createElement('button');
    restore.type='button';
    restore.id='rebuildRestoreDefaults';
    restore.textContent='Restore tested strategy defaults';
    restore.title='Updates the draft and default coin selection; save settings to apply.';
    restore.addEventListener('click',()=>choose(id('strategyLogic').value));
    elements.push(restore);
    anchor.after(...elements);
    describe();
  }

  const previousCollect=collect;
  collect=function(...args) {
    const cfg=previousCollect.apply(this,args);
    if (cfg.strategy===MACD) {
      for (const name of ['macd_fast','macd_slow','macd_signal'])
        if (id(name)) cfg[name]=Number(id(name).value);
      if (id('macd_daily_open_filter'))
        cfg.macd_daily_open_filter=id('macd_daily_open_filter').checked;
      if (id('rebuild_macd_schedule_enabled'))
        cfg.entry_profile={...cfg.entry_profile,
          schedule_enabled:id('rebuild_macd_schedule_enabled').checked};
    }
    return cfg;
  };
  const previousRender=renderSettings;
  renderSettings=function(...args) {
    const result=previousRender.apply(this,args);
    mount();
    if (typeof syncSettingsSaveButtons==='function') syncSettingsSaveButtons();
    return result;
  };
  const previousDescription=renderStrategyDescription;
  renderStrategyDescription=function(...args) {
    const result=previousDescription.apply(this,args);
    describe();
    return result;
  };
  document.addEventListener('change',event=>{
    if (event.target.id!=='strategyLogic' || !presets[event.target.value]) return;
    const selected=event.target.value;
    queueMicrotask(()=>choose(selected));
  });
  populate();
  if (id('strategyTf')) mount();
})();


// Keep the retired profile available for saved state, not for new selection.
(()=>{
  function hideRetiredOBProfile(){
    const select=document.getElementById('strategyLogic');
    if(!select)return;
    let option=[...select.options].find(o=>o.value==='ob_strength_1h_60h');
    if(!option){
      option=document.createElement('option');
      option.value='ob_strength_1h_60h';
      option.textContent='OB Strength 1h';
      select.append(option);
    }
    option.hidden=true;
    option.disabled=true;
  }
  const previous=renderSettings;
  renderSettings=function(...args){
    const result=previous(...args);
    hideRetiredOBProfile();
    return result;
  };
  hideRetiredOBProfile();
})();
