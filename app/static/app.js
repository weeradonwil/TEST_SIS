document.addEventListener('DOMContentLoaded',()=>{
  const toggle=document.getElementById('menuToggle');
  const sidebar=document.getElementById('sidebar');
  const menu=document.getElementById('profileMenu');
  if(toggle && sidebar && menu){
    const showSidebar=open=>{
      sidebar.classList.toggle('open',open);
      toggle.setAttribute('aria-expanded',String(open));
    };
    toggle.addEventListener('click',()=>showSidebar(!sidebar.classList.contains('open')));
    document.addEventListener('click',event=>{
      if(!menu.contains(event.target) || event.target.closest('a'))menu.open=false;
      if(!toggle.contains(event.target) && (!sidebar.contains(event.target) || event.target.closest('a')))showSidebar(false);
    });
    document.addEventListener('keydown',event=>{
      if(event.key!=='Escape')return;
      if(menu.open){menu.open=false; menu.querySelector('summary').focus();}
      if(sidebar.classList.contains('open')){showSidebar(false);toggle.focus();}
    });
  }
  const live=document.getElementById('dashboardLive');
  if(!live)return;
  const refresh=async()=>{
    try{
      const response=await fetch('/dashboard/metrics',{headers:{'Accept':'application/json'},credentials:'same-origin'});
      if(!response.ok)throw new Error('metrics unavailable');
      const metrics=await response.json();
      document.querySelectorAll('[data-metric]').forEach(node=>{
        const key=node.dataset.metric;
        if(key==='sales')node.textContent='฿'+Number(metrics.sales||0).toLocaleString('th-TH',{minimumFractionDigits:2,maximumFractionDigits:2});
        else if(metrics[key]!==undefined)node.textContent=metrics[key].toLocaleString('th-TH');
      });
      const completed=document.querySelector('[data-metric-sub="completed_orders"]');
      if(completed)completed.textContent=Number(metrics.completed_orders||0).toLocaleString('th-TH');
      const recentBody=document.getElementById('recentOrders');
      if(recentBody&&Array.isArray(metrics.recent)){
        const rows=metrics.recent.map(order=>{
          const row=document.createElement('tr');
          const number=document.createElement('td');
          const strong=document.createElement('strong');
          strong.textContent=order.order_no;
          number.append(strong);
          const status=document.createElement('td');
          const badge=document.createElement('span');
          badge.className='badge text-bg-light';
          badge.textContent=order.status;
          status.append(badge);
          const total=document.createElement('td');
          total.textContent='฿'+Number(order.total||0).toLocaleString('th-TH',{minimumFractionDigits:2,maximumFractionDigits:2});
          const created=document.createElement('td');
          created.textContent=order.created_at;
          row.append(number,status,total,created);
          return row;
        });
        recentBody.replaceChildren(...rows);
      }
      live.classList.remove('is-error');
    }catch(error){live.classList.add('is-error');}
  };
  window.setInterval(refresh,30000);
});
