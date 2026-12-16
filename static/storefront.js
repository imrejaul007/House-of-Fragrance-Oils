(()=>{const mobile=document.querySelector('.mobile-nav');if(mobile){const mq=matchMedia('(max-width:760px)');const setMode=()=>{mobile.open=!mq.matches};setMode();mq.addEventListener('change',setMode);const menus=[...document.querySelectorAll('.department-menu')];menus.forEach(m=>m.addEventListener('toggle',()=>{if(m.open)menus.filter(x=>x!==m).forEach(x=>x.open=false)}));document.addEventListener('click',e=>{if(!e.target.closest('.department-menu'))menus.forEach(m=>m.open=false)});document.addEventListener('keydown',e=>{if(e.key==='Escape'){const active=menus.find(m=>m.open);if(active){active.open=false;active.querySelector('summary').focus()}}})}const main=document.getElementById('main-product-image');if(main){document.querySelectorAll('.gallery-thumb').forEach(button=>button.addEventListener('click',()=>{main.srcset=button.dataset.srcset;main.src=button.dataset.image;main.alt=button.dataset.alt||''}))}})();
document.querySelectorAll('a.pack-question, a.pack-sample').forEach(link => {
  const quantity = link.closest('form').elements.quantity;
  function synchronize() {
    const url = new URL(link.href);
    url.searchParams.set('quantity', quantity.value);
    link.href = url.href;
  }
  quantity.addEventListener('input', synchronize);
  link.addEventListener('click', event => {
    if (!quantity.reportValidity()) event.preventDefault();
    else synchronize();
  });
});
document.querySelectorAll('.compare-form').forEach(form => {
  const key = 'house.compare.v1';
  const boxes = Array.from(form.querySelectorAll('input[type=checkbox][name=p]'));
  const status = form.querySelector('[role=status]');
  const clear = form.querySelector('.clear-compare');
  let selected = new Set();
  function update() {
    form.querySelectorAll('input[type=hidden][name=p]').forEach(input => input.remove());
    const outside = new Set(selected);
    for (const box of boxes) {
      box.checked = selected.has(box.value);
      box.disabled = !box.checked && selected.size >= 4;
      outside.delete(box.value);
    }
    for (const slug of outside) {
      const input = document.createElement('input');
      input.type = 'hidden';
      input.name = 'p';
      input.value = slug;
      form.append(input);
    }
    status.textContent = selected.size + ' of 4 selected' +
      (outside.size ? ' · ' + outside.size + ' from other pages' : '');
    clear.hidden = !selected.size;
    try { sessionStorage.setItem(key, JSON.stringify([...selected])); } catch {}
  }
  function restore() {
    try {
      const data = JSON.parse(sessionStorage.getItem(key) || '[]');
      if (Array.isArray(data)) selected = new Set(data.filter(v =>
        typeof v === 'string' && v.length > 0 && v.length <= 120).slice(0,4));
    } catch {}
    update();
  }
  boxes.forEach(box => box.addEventListener('change', () => {
    if (box.checked && selected.size < 4) selected.add(box.value);
    else selected.delete(box.value);
    update();
  }));
  clear.addEventListener('click', () => {
    selected.clear();
    update();
    form.querySelector('button').focus();
  });
  window.addEventListener('pageshow', restore);
  restore();
});
document.querySelectorAll('.choose-trials').forEach(form => {
  const status = form.querySelector('[role=status]');
  const count = () => form.querySelectorAll('input[name=member]:checked').length;
  form.addEventListener('change', () => status.textContent = count() + ' selected');
  form.addEventListener('submit', event => {
    if (!count()) {
      event.preventDefault();
      status.textContent = 'Select at least one candidate.';
      form.querySelector('input[name=member]').focus();
    }
  });
});
