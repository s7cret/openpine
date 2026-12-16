/* The workspace owns drafts. The SQLite library owns named immutable revisions. */
(() => {
  const shell = window.opShell;
  const byId = id => document.getElementById(id);
  const source = byId('source'), area = byId('op-saved'), actions = byId('op-file-actions');
  const path = '/api/scripts';
  const list = () => api(path);
  const read = (id,revision) => api(path+'/'+encodeURIComponent(id)+(revision?'?revision='+revision:''));
  const baseline = new WeakMap(), pending = new WeakSet(), resolving = new WeakSet();
  let tabs=[], generation=0, items=[];

  function node(tag,text,cls) {
    const n=document.createElement(tag);
    if(text!=null)n.textContent=text;
    if(cls)n.className=cls;
    return n;
  }
  function button(label,fn,cls,title) {
    const b=node('button',label,cls);
    b.type='button';
    if(title)b.title=title;
    b.onclick=()=>shell.guard(fn);
    return b;
  }
  function version(code) {
    return 'v'+(code.match(/^\s*\/\/@version\s*=\s*(\d{1,2})\b/m)?.[1]||1);
  }
  function dirty(doc) {
    return !doc.script || doc.script.name!==doc.name ||
      baseline.get(doc)!==(doc===shell.current()?source.value:doc.text);
  }
  function paint() {
    const current=shell.current();
    if(!current)return;
    const buttons=byId('op-docs').querySelectorAll('button[aria-pressed]');
    tabs.forEach((doc,i)=>{
      const b=buttons[i];
      if(!b)return;
      const changed=dirty(doc);
      b.classList.toggle('op-unsaved',changed);
      b.title=doc.name+(changed?' · Есть несохранённые изменения':' · Сохранено');
    });
    badge.textContent=version(source.value);
    status.textContent=pending.has(current)?'Запись…':dirty(current)?'● Изменён':'✓ Сохранён';
    status.classList.toggle('op-unsaved',dirty(current));
    status.title=current.script?'Версия '+current.script.revision+' · '+current.script.name:'Черновик';
    saveButton.disabled=asButton.disabled=pending.has(current);
  }
  async function restoreBaseline(doc) {
    const file=doc.script;
    if(!file || baseline.has(doc))return;
    // Workspace metadata carries only a digest, never another full source copy.
    const text=doc.text;
    const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
    if(file===doc.script && !baseline.has(doc)) {
      if(Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('')===file.hash) {
        baseline.set(doc,text);
      } else {
        const previous=await read(file.id,file.revision).catch(()=>null);
        if(previous && file===doc.script)baseline.set(doc,previous.code);
      }
      paint();
    }
  }
  function decorate(all) {
    tabs=all;
    paint();
    for(const doc of all) {
      if(!doc.script || baseline.has(doc) || resolving.has(doc))continue;
      resolving.add(doc);
      restoreBaseline(doc).catch(()=>{}).finally(()=>resolving.delete(doc));
    }
  }
  function download(name,code) {
    const a=node('a');
    a.href=URL.createObjectURL(new Blob([code],{type:'text/plain;charset=utf-8'}));
    a.download=/\.pine$/i.test(name)?name:name+'.pine';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }
  function attach(doc,head,code) {
    const {id,revision,name,hash}=head;
    doc.script={id,revision,name,hash};
    baseline.set(doc,code);
    doc.name=name;
    if(doc===shell.current() && sourceName!==name) {
      sourceName=name;
      byId('source-name').textContent=name;
      sourceChanged();
    }
    shell.refresh();
    shell.persist();
  }
  async function open(id,revision) {
    const file=await read(id,revision);
    const index=tabs.findIndex(d=>d.script?.id===id && d.script.revision===file.revision &&
        !dirty(d) && baseline.get(d)===file.code);
    if(index>=0) {
      await shell.activate(index);
      shell.dock('editor');
    } else {
      await shell.addTab(file.name,file.code);
      attach(shell.current(),file,file.code);
    }
    window.opIDE?.editor()?.focus();
    return file;
  }
  async function remove(file) {
    if(!confirm('Удалить «'+file.name+'» и все его версии? Открытые вкладки останутся черновиками.'))return;
    try {
      await api(path,{action:'delete',id:file.id,revision:file.revision});
      for(const doc of tabs)if(doc.script?.id===file.id) {
        delete doc.script;
        baseline.delete(doc);
      }
      shell.persist();
      paint();
      shell.msg('Удалён · '+file.name);
      window.dispatchEvent(new Event('op-scripts'));
    } finally {await refresh();}
  }

  const dialog=node('dialog',null,'op-script-dialog');
  dialog.id='op-script-dialog';
  const form=node('form'),title=node('h2','Сохранить скрипт');
  title.id='op-script-title';
  dialog.setAttribute('aria-labelledby',title.id);
  const label=node('label','Имя скрипта'),input=node('input');
  input.required=true;input.maxLength=100;input.placeholder='Моя стратегия';input.autocomplete='off';
  label.append(input);
  const hint=node('small','Расширение .pine добавится автоматически. Скрипт хранится в локальной базе OpenPine.');
  const warning=node('div',null,'op-script-warning');
  warning.setAttribute('role','alert');
  const buttons=node('div',null,'op-script-buttons');
  const submit=node('button','Сохранить','op-file-primary');
  submit.type='submit';
  const cancel=button('Отмена',()=>dialog.close());
  buttons.append(cancel,submit);
  form.append(title,label,hint,warning,buttons);
  dialog.append(form);document.body.append(dialog);
  dialog.oncancel=e=>{if(submit.disabled)e.preventDefault();};
  let target;
  function saveAs(doc,message='') {
    target=doc;
    warning.textContent=message;
    input.value=doc.name.replace(/\.pine$/i,'');
    if(!dialog.open)dialog.showModal();
    input.focus();input.select();
  }
  async function store(doc,name,current,ask=false) {
    if(pending.has(doc))return;
    const code=doc===shell.current()?source.value:doc.text;
    const write=old=>api(path,{action:'save',code,name:old?.name||name,
      id:old?.id??null,revision:old?.revision??null});
    let head;
    pending.add(doc);
    paint();
    try {
      try {head=await write(current);}
      catch(error) {
        const other=error.response?.current;
        if(!ask || error.status!==409 || !other)throw error;
        if(!confirm('Заменить «'+other.name+'»? Текущая версия '+other.revision+' останется в истории.'))return;
        head=await write(other);
      }
      attach(doc,head,code);
      if(dialog.open)dialog.close();
      shell.msg('Сохранено · '+head.name+' · версия '+head.revision);
      window.dispatchEvent(new Event('op-scripts'));
      if(!area.hidden)await refresh();
    } finally {
      pending.delete(doc);
      paint();
    }
  }
  form.onsubmit=async e=>{
    e.preventDefault();
    warning.textContent='';
    if(!input.value.trim()){warning.textContent='Укажите имя скрипта';return;}
    submit.disabled=cancel.disabled=input.disabled=true;
    try {await store(target,input.value.trim(),null,true);}
    catch(error){warning.textContent=error.message;}
    finally {submit.disabled=cancel.disabled=input.disabled=false;}
  };
  async function save(as=false) {
    const doc=shell.current();
    if(!doc||pending.has(doc))return;
    if(as || !doc.script || doc.script.name!==doc.name)return saveAs(doc);
    try {await store(doc,doc.name,doc.script);}
    catch(error){
      if(error.status!==409)throw error;
      saveAs(doc,error.message);
    }
  }
  const badge=node('span',null,'op-pine-badge'),status=node('span',null,'op-file-state');
  status.setAttribute('role','status');
  const saveButton=button('Сохранить',()=>save(),'op-file-primary','Сохранить · Ctrl+S');
  const asButton=button('Сохранить как…',()=>save(true),null,'Сохранить как… · Ctrl+Shift+S');
  const create=()=>shell.action('new');
  actions.append(badge,status,
    button('↓ .pine',()=>download(shell.current().name,source.value),null,'Скачать текущий текст'),
    asButton,saveButton);
  source.addEventListener('input',paint);
  document.addEventListener('keydown',e=>{
    if(!document.body.classList.contains('terminal-on') || !shell.current() ||
       !(e.ctrlKey||e.metaKey) || e.altKey || e.code!=='KeyS' && e.key.toLowerCase()!=='s')return;
    e.preventDefault();e.stopImmediatePropagation();
    if(document.querySelector('dialog[open]'))return;
    if(!e.repeat)shell.guard(()=>save(e.shiftKey));
  },true);

  const toolbar=node('div',null,'op-script-tools');
  const search=node('input'); search.type='search'; search.placeholder='Поиск по названию';
  search.setAttribute('aria-label','Поиск скрипта');
  const count=node('small'), container=node('div');
  toolbar.append(search,count,button('Обновить',refresh),button('+ Новый',create,'op-file-primary'));
  area.append(toolbar,container);
  const format=new Intl.DateTimeFormat('ru',{dateStyle:'short',timeStyle:'short'});
  function render() {
    container.replaceChildren();
    const q=search.value.trim().toLocaleLowerCase();
    const matches=items.filter(file=>file.name.toLocaleLowerCase().includes(q));
    count.textContent='В OpenPine · '+matches.length+' из '+items.length;
    if(!matches.length) {
      container.append(node('p',items.length?'Совпадений нет.':'Здесь появятся ваши скрипты. Откройте редактор и нажмите Ctrl+S.'));
      if(!items.length)container.append(button('Перейти в редактор',()=>shell.dock('editor')));
    }
    for(const file of matches) {
      const row=node('div',null,'op-script-row');
      const title=button(file.name,()=>open(file.id),'op-script-name',file.name);
      const revision=node('input');
      revision.type='number';revision.min=1;revision.max=file.revision;revision.value=file.revision;
      revision.setAttribute('aria-label','Версия · '+file.name);
      revision.title='Выберите номер версии для открытия или скачивания';
      const selected=()=>{
        if(!revision.value || !revision.checkValidity())throw Error('Выберите версию от 1 до '+file.revision);
        return Number(revision.value);
      };
      const label=node('label','Версия ');
      label.append(revision);
      row.append(title,node('span','v'+file.version,'op-pine-badge'),node('small',format.format(file.at)),label,
        button('Открыть',()=>open(file.id,selected()),'op-file-primary'),
        button('↓ .pine',async()=>download(file.name,(await read(file.id,selected())).code)),
        button('Удалить',()=>remove(file),'op-file-delete'));
      container.append(row);
    }
  }
  async function refresh() {
    const current=++generation;
    count.textContent='Загрузка…';
    try {
      const data=await list();
      if(current===generation){items=data;render();}
    } catch(error){
      if(current===generation){container.replaceChildren();count.textContent=error.message;}
    }
  }
  search.oninput=render;
  if(!window.opUI?.docked) new MutationObserver(()=>{if(!area.hidden)refresh();})
    .observe(area,{attributes:true,attributeFilter:['hidden']});
  window.addEventListener('focus',()=>{if(!area.hidden)refresh();});
  window.opScripts={list,read,open,save,decorate,dirty,refresh};
  if(shell.current())decorate(shell.state().tabs);
  if(!area.hidden)refresh();
})();
