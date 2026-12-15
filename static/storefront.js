(()=>{const mobile=document.querySelector('.mobile-nav');if(mobile){const mq=matchMedia('(max-width:760px)');const setMode=()=>{mobile.open=!mq.matches};setMode();mq.addEventListener('change',setMode);const menus=[...document.querySelectorAll('.department-menu')];menus.forEach(m=>m.addEventListener('toggle',()=>{if(m.open)menus.filter(x=>x!==m).forEach(x=>x.open=false)}));document.addEventListener('click',e=>{if(!e.target.closest('.department-menu'))menus.forEach(m=>m.open=false)});document.addEventListener('keydown',e=>{if(e.key==='Escape'){const active=menus.find(m=>m.open);if(active){active.open=false;active.querySelector('summary').focus()}}})}const main=document.getElementById('main-product-image');if(main){document.querySelectorAll('.gallery-thumb').forEach(button=>button.addEventListener('click',()=>{main.srcset=button.dataset.srcset;main.src=button.dataset.image;main.alt=button.dataset.alt||''}))}})();
document.querySelectorAll('a.pack-question').forEach(link => {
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
  form.addEventListener('change', () => {
    const selected = form.querySelectorAll('input[name=p]:checked').length;
    form.querySelectorAll('input[name=p]:not(:checked)').forEach(box => box.disabled = selected >= 4);
  });
});
