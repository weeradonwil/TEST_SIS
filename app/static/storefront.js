document.addEventListener('DOMContentLoaded',()=>{
  const toggle=document.getElementById('siteMenuToggle');
  const nav=document.getElementById('siteNavigation');
  if(toggle&&nav)toggle.addEventListener('click',()=>nav.classList.toggle('open'));
  const items=document.getElementById('quoteItems');
  const add=document.getElementById('addQuoteItem');
  const form=document.getElementById('quoteForm');
  if(!items||!add)return;
  const updateMax=row=>{
    const select=row.querySelector('select[name="product_id"]');
    const quantity=row.querySelector('input[name="quantity"]');
    const stock=Number(select.selectedOptions[0]?.dataset.stock||0);
    quantity.max=stock||9999;
    if(stock&&Number(quantity.value)>stock)quantity.value=stock;
  };
  items.querySelectorAll('.quote-item').forEach(updateMax);
  items.addEventListener('change',event=>{
    if(event.target.matches('select[name="product_id"]'))updateMax(event.target.closest('.quote-item'));
  });
  const syncRemoveButtons=()=>{
    const rows=[...items.querySelectorAll('.quote-item')];
    rows.forEach(row=>row.querySelector('.remove-quote-item').disabled=rows.length===1);
  };
  add.addEventListener('click',()=>{
    if(items.querySelectorAll('.quote-item').length>=20)return;
    const row=items.querySelector('.quote-item').cloneNode(true);
    row.querySelector('select').value='';
    row.querySelector('input[type="number"]').value='1';
    updateMax(row);
    items.append(row);
    syncRemoveButtons();
  });
  items.addEventListener('click',event=>{
    if(event.target.closest('.remove-quote-item')){
      event.target.closest('.quote-item').remove();
      syncRemoveButtons();
    }
  });
  if(form)form.addEventListener('submit',()=>{
    const submit=form.querySelector('button[type="submit"]');
    if(submit){submit.disabled=true;submit.textContent='กำลังส่งคำขอ…';}
  });
});
