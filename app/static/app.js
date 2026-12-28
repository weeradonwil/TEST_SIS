document.addEventListener('DOMContentLoaded',()=>{
  const b=document.getElementById('menuToggle');
  if(b)b.addEventListener('click',()=>document.querySelector('.sidebar')?.classList.toggle('open'));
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
