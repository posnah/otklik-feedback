'use strict';
const $=s=>document.querySelector(s), main=$('#main'), dlg=$('#dialog');
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const errorBox='<div class="error" role="alert"></div>';
const day=d=>new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,10);
let now=new Date(),start=new Date();
start.setDate(now.getDate()-29);
const filters={start:day(start),end:day(now),type:'all'};
let key='',page='',seq=0,notice='',records=[],profiles={},user=null;
let drafts={review:{},demo:{}};
try{key=sessionStorage.getItem('session')||''}catch{}
function header(){
 $('nav').hidden=user?.role==='manager';
 $('#profile').innerHTML=user?'<span>'+esc(user.name)+'</span><button>Выйти</button>':'<button>Войти</button>';
 $('#profile button').onclick=async()=>{
  if(!user)return signIn(render);
  try{await api('logout',{})}catch{}
  try{sessionStorage.removeItem('session')}catch{}
  drafts={review:{},demo:{}};user=null;key='';notice='';header();go('review');
 };
}
function go(next){if(page===next)render();else location.hash=next}
function modal(title,content,button,action,danger=false){
 dlg.innerHTML=`<form><h2 id="modalName">${title}</h2>${content}${errorBox}
 <div class="actions"><button type="submit" class="${danger?'danger':''}">${button}</button>
 <button class="light" type="button">Отмена</button></div></form>`;
 const form=dlg.querySelector('form');
 form.querySelector('[type=button]').onclick=()=>dlg.close();
 form.onsubmit=async e=>{
  e.preventDefault();
  const btn=form.querySelector('button');btn.disabled=true;
  try{
   const next=await action(form);
   if(form.isConnected){dlg.close();if(next)next()}
  }catch(err){form.querySelector('.error').textContent=err.message;btn.disabled=false}
 };
 dlg.showModal();
}
function signIn(next,register=false){
 modal(register?'Регистрация клиента':'Вход',`
 <label class="field">Логин<input name="login" required maxlength="40" autocomplete="username"></label>
 <label class="field">Пароль<input name="password" required type="password" minlength="6" maxlength="128" autocomplete="${register?'new-password':'current-password'}"></label>
 <p class="muted">${register?'Минимум 6 символов.':'Для клиентов и руководителя'}</p>`,
 register?'Зарегистрироваться':'Войти',async form=>{
 const data=Object.fromEntries(new FormData(form));
 const result=await api(register?'register':'login',data);
 key=result.token;user=result;
 try{sessionStorage.setItem('session',key)}catch{}
 header();
 return user.role==='manager'?()=>go('manager'):next;
 });
 const toggle=document.createElement('button');
 toggle.type='button';toggle.className='switch';toggle.textContent=register?'Уже есть аккаунт? Войти':'Создать аккаунт клиента';
 toggle.onclick=()=>{dlg.close();signIn(next,!register)};
 dlg.querySelector('form').append(toggle);
}

async function api(path,data,manager=false){
 const headers=key?{'X-Session':key}:{};
 const opt={headers,cache:'no-store',signal:AbortSignal.timeout(9000)};
 if(data){headers['Content-Type']='application/json';opt.method='POST';opt.body=JSON.stringify(data)}
 let response,text;
 try{response=await fetch('/api/v1/'+path,opt);text=await response.text()}
 catch{throw Error('Сервер не отвечает. Повторите попытку через минуту.')}
 let value;
 try{value=JSON.parse(text)}catch{throw Error('Не удалось прочитать ответ сервера. Повторите попытку.')}
 if(!response.ok)throw Object.assign(Error(value.error||'Ошибка сервера.'),{status:response.status});
 return value;
}
function rating(score,comment){
 return `<fieldset><legend>Ваша оценка</legend><div class="rating">
 ${[1,2,3,4,5].map(n=>`<label><input required name="rating" type="radio" value="${n}" ${score===n?'checked':''}><span>${n}</span></label>`).join('')}
 </div><div class="row muted"><span>Очень плохо</span><span>Отлично</span></div></fieldset>
 <div class="field"><label for="comment">Комментарий <small>(необязательно)</small></label>
 <textarea id="comment" name="comment" maxlength="500" rows="3" placeholder="Что понравилось или что можно улучшить?">${esc(comment)}</textarea></div>`;
}
async function review(v){
 const demo=page==='demo',d=drafts[page],section=page;
 const step=demo&&!d.completed;
 const services=await api('services');
 if(v!==seq)return;
 main.innerHTML=`<div class="box"><h1>${demo?'Тестовое оказание услуги':'Оставить отзыв'}</h1>
 ${demo?`<p class="demo">${step?'Шаг 1 из 2. Выберите услугу и подтвердите получение.':'Шаг 2 из 2. Оцените услугу.'} Отзыв получит отметку «Демо».</p>`:
 '<p class="muted">Как вы оцениваете обслуживание?</p>'}
 <form id="review"><label class="field">Услуга<select name="service" required ${demo&&!step?'disabled':''}>
 <option value="">Выберите из списка</option>${services.map(s=>`<option value="${s.id}" ${d.serviceId===s.id?'selected':''}>${esc(s.name)}</option>`).join('')}</select></label>
 ${demo&&!step?'<p class="muted">Услуга оказана · <a href="#" id="back" class="link">Изменить выбор</a></p>':
 `<label class="check"><input name="confirmService" type="checkbox" required ${d.completed?'checked':''}>Услуга оказана</label>`}
 ${step?'':rating(d.rating,d.comment)}${errorBox}
 <button class="submit">${step?'Перейти к оценке':demo?'Отправить тестовый отзыв':'Отправить отзыв'}</button>
 </form></div><div class="try"><a class="link" href="${demo?'#review':'#demo'}">${demo?'Вернуться к обычному отзыву':'Тестовое оказание услуги'}</a></div>`;
 if($('#back'))$('#back').onclick=e=>{e.preventDefault();d.completed=false;render()};
 const form=$('#review'),f=form.elements;
 function capture(){
  d.serviceId=+f.service.value;
  if(f.confirmService)d.completed=f.confirmService.checked;
  if(!step){d.rating=+f.rating.value;d.comment=f.comment.value}
 }
 form.oninput=()=>{capture();d.requestId=null;form.querySelector('.error').textContent=''};
 form.onsubmit=e=>{
  e.preventDefault();capture();
  if(step)return render();
  if(!user)return signIn(submit);
  submit();
 };
 async function submit(){
  if(!form.isConnected)return;
  d.requestId??=crypto.randomUUID();
  const controls=[...f].filter(x=>!x.disabled);controls.forEach(x=>x.disabled=true);
  let duplicate=false;
  try{await api('feedback',{...d,demo,author:user.name})}
  catch(e){
   if(e.status!==409){form.querySelector('.error').textContent=e.message;controls.forEach(x=>x.disabled=false);return}
   duplicate=true;
  }
  drafts[section]={};
  if(!form.isConnected)return;
  main.innerHTML=`<div class="box"><h1>${duplicate?'Отзыв уже сохранён':demo?'Тестовый отзыв сохранён':'Спасибо за отзыв!'}</h1>
  <p>${duplicate?'Повторная запись не создана.':'В разделе «Мои отзывы» можно изменить оценку и прочитать ответ руководителя.'}</p>
  <div class="actions"><a class="button" href="#mine">Мои отзывы</a><button class="light">Оставить ещё один</button></div></div>`;
  $('main button').onclick=render;
 }
}
function cards(rows,manager){
 records=rows;
 return rows.map(r=>{
  const [date,time]=r.created_at.split('T');
  return `<article data-id="${r.id}"><div class="row"><h2>${esc(r.name)} ${r.demo?'<span class="badge">Демо</span>':''}</h2>
  <span class="score">★ ${r.rating} из 5</span></div>
  <p class="muted">${manager?esc(r.author||'Без имени')+' · ':''}${date.split('-').reverse().join('.')} ${(time||'').slice(0,5)}${r.edited?' · Изменено':''}</p>
  <p>${esc(r.comment)||'<small>Без комментария</small>'}</p>
  ${r.reply?`<div class="answer"><b>Ответ руководителя</b><p>${esc(r.reply)}</p></div>`:''}
  <div class="actions">${manager?`<button data-action="reply">${r.reply?'Изменить ответ':'Ответить'}</button>
  ${r.reply?'<button class="light" data-action="clear">Удалить ответ</button>':''}`:'<button class="light" data-action="edit">Редактировать</button>'}
  <button class="red" data-action="delete">${manager?'Удалить отзыв':'Удалить'}</button></div></article>`;
 }).join('');
}
main.addEventListener('click',e=>{
 const action=e.target.dataset.action;
 if(!action)return;
 const r=records.find(item=>item.id===+e.target.closest('article').dataset.id);
 const manager=page==='manager',id=r.id;
 async function save(path,data,msg){
  await api(path,{id,...data},manager);
  return ()=>{notice=msg;render()};
 }
 if(action==='edit')modal('Редактировать отзыв','<p>'+esc(r.name)+'</p>'+rating(r.rating,r.comment),'Сохранить',f=>
   save('edit',{rating:+f.elements.rating.value,comment:f.elements.comment.value},'Изменения сохранены.'));
 if(action==='reply')modal('Ответ руководителя',`<p>${esc(r.comment)||esc(r.name)}</p><label class="field">Ваш ответ<textarea required name="reply" maxlength="1000" rows="4">${esc(r.reply)}</textarea></label>`,'Сохранить ответ',f=>
   save('reply',{reply:f.elements.reply.value},'Ответ сохранён. Клиент увидит его в разделе «Мои отзывы».'));
 if(action==='clear')modal('Удалить ответ?','<p>Сам отзыв останется в списке.</p>','Удалить ответ',()=>save('reply',{reply:null},'Ответ удалён.'),true);
 if(action==='delete')modal('Удалить отзыв?',`<p>${esc(r.name)} · ${r.rating} из 5</p><p>Отзыв и ответ на него исчезнут из списка и сводки. Отменить удаление нельзя.</p>`,'Удалить отзыв',()=>save('delete',{},'Отзыв удалён.'),true);
});
function status(){
 const html=notice?'<p role="status" class="ok">'+esc(notice)+'</p>':'';
 notice='';return html;
}
async function mine(v){
 if(!user){
  main.innerHTML='<div class="box"><h1>Мои отзывы</h1><p>Войдите, чтобы посмотреть свои оценки и ответы руководителя.</p><button class="submit">Войти</button></div>';
  $('main button').onclick=()=>signIn(render);return;
 }
 const rows=await api('mine');
 if(v!==seq)return;
 main.innerHTML=`<div class="row"><h1>Мои отзывы (${rows.length})</h1><button class="light small" id="refresh">Обновить</button></div>
 ${status()}${rows.length?cards(rows,false):'<p>У вас пока нет отзывов.</p>'}
 <div class="actions"><a class="button" href="#review">Оставить отзыв</a></div>`;
 $('#refresh').onclick=render;
}
async function dashboard(v){
 main.innerHTML=`<div class="box"><div class="row"><h1>Качество обслуживания</h1></div>
 <form class="filters"><label>С<input type="date" name="start" required></label><label>По<input type="date" name="end" required></label>
 <label>Отзывы<select name="type"><option value="all">Все</option><option value="real">Обычные</option><option value="demo">Тестовые</option></select></label>
 <button>Показать</button></form>${errorBox}</div><div id="results" aria-live="polite">Загрузка…</div>`;

 const form=$('.filters');
 for(const k in filters)form.elements[k].value=filters[k];
 form.onsubmit=e=>{e.preventDefault();Object.assign(filters,Object.fromEntries(new FormData(form)));render()};
 let d;
 try{d=await api('analytics/summary?'+new URLSearchParams(filters),null,true)}
 catch(e){
  if(v!==seq)return;
  if(e.status===403){key='';user=null;header();go('review');return}
  $('#results').textContent='';$('.error').textContent=e.message;return;
 }
 if(v!==seq)return;
 $('#results').innerHTML=`<div class="stats"><div>Всего отзывов<strong>${d.count}</strong></div>
 <div>Средняя оценка<strong>${d.average?.toLocaleString('ru-RU')??'—'}</strong></div>
 <div><b>Оценки</b>${d.scores.map((n,i)=>`<div class="line"><span>${i+1} ★</span><div class="track"><i style="width:${100*n/(d.count||1)}%"></i></div><span>${n}</span></div>`).reverse().join('')}</div></div>
 <h2>Отзывы клиентов</h2>${status()}${d.count?cards(d.reviews,true):'<p>За этот период отзывов нет.</p>'}`;
}
async function render(){
 const v=++seq;
 if(dlg.open)dlg.close();
 page=user?.role==='manager'?'manager':location.hash.slice(1);
 if(page==='manager' && user?.role!=='manager')page='review';
 if(!['mine','demo','manager'].includes(page))page='review';
 main.className=page==='manager'?'wide':'';
 for(const a of document.querySelectorAll('nav a'))a.classList.toggle('active',a.hash==='#'+(page==='demo'?'review':page));
 main.textContent='Загрузка…';
 try{
  if(page==='mine')await mine(v);
  else if(page==='manager')await dashboard(v);
  else await review(v);
 }catch(e){
  if(v!==seq)return;
  main.innerHTML='<div class="box">'+errorBox+'<button class="submit">Повторить</button></div>';
  $('.error').textContent=e.message;$('main button').onclick=render;
 }
}
window.addEventListener('hashchange',()=>{notice='';render()});
async function boot(){
 if(key){
  try{const u=await api('me');if(u.role)user=u;else key=''}catch{}
 }
 header();render();
}
boot();
