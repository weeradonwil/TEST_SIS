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
});
