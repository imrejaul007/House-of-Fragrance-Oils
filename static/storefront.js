(()=>{const mobile=document.querySelector('.mobile-nav');if(mobile){const mq=matchMedia('(max-width:760px)');const setMode=()=>{mobile.open=!mq.matches};setMode();mq.addEventListener('change',setMode);const menus=[...document.querySelectorAll('.department-menu')];menus.forEach(m=>m.addEventListener('toggle',()=>{if(m.open)menus.filter(x=>x!==m).forEach(x=>x.open=false)}));document.addEventListener('click',e=>{if(!e.target.closest('.department-menu'))menus.forEach(m=>m.open=false)});document.addEventListener('keydown',e=>{if(e.key==='Escape'){const active=menus.find(m=>m.open);if(active){active.open=false;active.querySelector('summary').focus()}else if(mq.matches && mobile.open && mobile.contains(e.target)){mobile.open=false;mobile.querySelector('summary').focus()}}})}const main=document.getElementById('main-product-image');if(main){document.querySelectorAll('.gallery-thumb').forEach(button=>button.addEventListener('click',()=>{main.srcset=button.dataset.srcset;main.src=button.dataset.image;main.alt=button.dataset.alt||''}))}})();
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
document.querySelectorAll('.compare-form').forEach(wrapper => {
  const form = wrapper.querySelector('form.compare-tray');
  const key = 'house.compare.v1';
  const boxes = Array.from(wrapper.querySelectorAll('input[type=checkbox][name=p]'));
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

/* Native search form remains functional with JavaScript disabled. The dropdown
   is a list of ordinary links, not a custom selection/combobox widget. */
document.querySelectorAll('.header-search').forEach(wrapper => {
  const form = wrapper.querySelector('form.global-search');
  const input = form.querySelector('input[name=q]');
  const panel = wrapper.querySelector('.search-suggestions');
  const status = panel.querySelector('[role=status]');
  const list = panel.querySelector('ul');
  let timer, controller, serial = 0;

  function close() {
    serial += 1;
    clearTimeout(timer);
    timer = null;
    if (controller) controller.abort();
    controller = null;
    panel.hidden = true;
    list.replaceChildren();
    status.textContent = '';
  }

  function addLink(label, href, kind) {
    const row = document.createElement('li');
    const link = document.createElement('a');
    link.href = href;
    const name = document.createElement('span');
    name.textContent = label;
    link.append(name);
    if (kind) {
      const type = document.createElement('small');
      type.textContent = kind;
      link.append(type);
    }
    row.append(link);
    list.append(row);
  }

  function render(items, query) {
    list.replaceChildren();
    let count = 0;
    for (const item of items.slice(0, 10)) {
      if (!item || typeof item.name !== 'string' || typeof item.url !== 'string'
          || !/^\/(products|collections|projects|learn)\//.test(item.url)) continue;
      const url = new URL(item.url, location.origin);
      if (url.origin !== location.origin) continue;
      addLink(item.name, url.pathname, item.kind);
      count++;
    }
    status.textContent = count ? count + ' suggestions' : 'No quick matches. Try the full catalog search.';
    addLink('Search the full catalog', '/shop/?' + new URLSearchParams({q: query}), '');
    panel.hidden = false;
  }

  input.addEventListener('input', event => {
    close();
    if (event.isComposing) return;
    const query = input.value.trim();
    if (query.length < 2 || query.split(/\s+/).length > 8) return;
    const requestSerial = serial;
    timer = setTimeout(async () => {
      controller = new AbortController();
      try {
        const response = await fetch('/api/storefront/suggestions?' + new URLSearchParams({q: query}),
          {signal: controller.signal, headers: {Accept: 'application/json'}});
        if (!response.ok) throw new Error('Search unavailable');
        const data = await response.json();
        if (requestSerial !== serial || input.value.trim() !== query ||
            !wrapper.contains(document.activeElement)) return;
        render(Array.isArray(data.items) ? data.items : [], query);
      } catch (error) {
        // Normal form submission remains the fallback; never show stale data.
        if (requestSerial === serial) panel.hidden = true;
      }
    }, 220);
  });
  input.addEventListener('compositionend', () => input.dispatchEvent(new Event('input')));
  input.addEventListener('keydown', event => {
    if (event.key === 'ArrowDown' && !panel.hidden && list.querySelector('a')) {
      event.preventDefault();
      list.querySelector('a').focus();
    }
  });
  wrapper.addEventListener('keydown', event => {
    if (!panel.hidden && !event.altKey && !event.ctrlKey && !event.metaKey &&
        ['ArrowUp', 'ArrowDown', 'Home', 'End'].includes(event.key)) {
      const links = Array.from(list.querySelectorAll('a'));
      const index = links.indexOf(event.target.closest('a'));
      if (index >= 0) {
        event.preventDefault();
        const next = {ArrowUp: index - 1, ArrowDown: index + 1,
                      Home: 0, End: links.length - 1}[event.key];
        (next < 0 ? input : links[Math.min(next, links.length - 1)]).focus();
      }
    }
    if (event.key === 'Escape' && (!panel.hidden || controller)) {
      event.preventDefault();
      // Move focus before removing the link so focusout cannot remove it twice.
      input.focus();
      close();
    }
  });
  wrapper.addEventListener('focusout', event => {
    if ((!panel.hidden || controller || timer) && !wrapper.contains(event.relatedTarget)) close();
  });
  document.addEventListener('pointerdown', event => {
    if (!wrapper.contains(event.target)) close();
  });
  form.addEventListener('submit', close);
});

/* Retain direct links to pack artwork without JavaScript. */
document.querySelectorAll('.pack-previews').forEach(nav => {
  const gallery = nav.closest('.product-gallery')
  const image = gallery.querySelector('.gallery-primary img')
  const caption = gallery.querySelector('.art-label')
  if (!image || !caption) return
  const choices = Array.from(nav.querySelectorAll('a[data-caption]'))
  nav.addEventListener('keydown', event => {
    const index = choices.indexOf(event.target.closest('a'))
    if (index < 0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return
    const forward = getComputedStyle(nav).direction === 'rtl' ? -1 : 1
    const next = {ArrowLeft: index - forward, ArrowRight: index + forward,
                  Home: 0, End: choices.length - 1}[event.key]
    if (!Number.isInteger(next)) return
    event.preventDefault()
    const choice = choices[(next + choices.length) % choices.length]
    choice.focus()
    choice.click()
  })
  caption.setAttribute('aria-live', 'polite')
  nav.addEventListener('click', event => {
    const choice = event.target.closest('a[data-caption]')
    if (!choice || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button !== 0) return
    event.preventDefault()
    nav.querySelector('[aria-current]')?.removeAttribute('aria-current')
    choice.setAttribute('aria-current', 'true')
    image.src = choice.href
    image.alt = choice.dataset.caption
    caption.textContent = 'Packaging illustration · ' + choice.textContent
  })
})

// Keep the bottle preview and the matching order row in sync without adding a pack.
document.querySelectorAll('.pack-previews').forEach(nav => {
  const detail = nav.closest('.product-detail-layout')
  if (!detail) return
  const rows = Array.from(detail.querySelectorAll('.variant-row[data-pack]'))
  const jump = detail.querySelector('.pack-focus')
  if (!jump) return
  const select = choice => {
    const selected = choice && rows.find(row => row.dataset.pack === choice.dataset.pack)
    rows.forEach(row => row.classList.toggle('previewed', row === selected))
    jump.hidden = !selected
    if (!selected) {
      jump.removeAttribute('href')
      return
    }
    if (!selected.id) selected.id = 'order-pack-' + selected.dataset.pack
    jump.href = '#' + selected.id
    jump.textContent = 'Go to ' + choice.textContent + ' pack ↓'
  }
  select(nav.querySelector('[aria-current]'))
  nav.addEventListener('click', () => select(nav.querySelector('[aria-current]')))
})

// Artwork links still open the original asset if dialogs are unavailable.
if (typeof HTMLDialogElement !== 'undefined') {
  const dialog = document.createElement('dialog')
  dialog.className = 'art-view'
  dialog.setAttribute('aria-label', 'Packaging preview')
  const close = document.createElement('button')
  close.type = 'button'
  close.textContent = '×'
  close.setAttribute('aria-label', document.documentElement.lang === 'ar' ? 'إغلاق' : 'Close')
  const image = document.createElement('img')
  dialog.append(close, image)
  close.onclick = () => dialog.close()
  dialog.onclick = event => { if (event.target === dialog) dialog.close() }
  document.addEventListener('click', event => {
    const link = event.target.closest('.house-tiles figure > a')
    if (!link || event.ctrlKey || event.shiftKey || event.metaKey || event.altKey || event.button !== 0) return
    event.preventDefault()
    image.alt = link.querySelector('img').alt
    dialog.setAttribute('aria-label', image.alt)
    image.src = link.href
    if (!dialog.isConnected) document.body.append(dialog)
    dialog.showModal()
  })
}
