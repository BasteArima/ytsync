Object.assign(libraryText.ru,{
  extra_filters:"Фильтры",
  watch_all:"Все видео",watch_resume:"Продолжить",watch_history:"История",watch_favorites:"Избранное",watch_queue:"Очередь",
  watch_settings:"Настройки просмотра",watch_save:"Сохранять историю и позицию",watch_auto:"Автоматически включать следующее видео",
  watch_clear:"Очистить историю",watch_clear_ask:"Удалить историю, позиции и отметки о просмотре из этого браузера? Избранное и очередь сохранятся.",
  watch_local:"Эти данные хранятся только в этом браузере. Отключение истории скрывает сохранённые позиции и приостанавливает запись.",
  watch_off:"Запись истории отключена",watch_warning:"Браузер не смог сохранить данные просмотра. После перезагрузки изменения могут пропасть.",
  watch_fav_add:"В избранное",watch_fav_del:"Убрать из избранного",watch_queue_add:"В очередь",watch_queue_del:"Убрать из очереди",
  watch_queue_clear:"Очистить очередь",watch_queue_ask:"Очистить очередь воспроизведения в этом браузере?",
  watch_start:"Смотреть очередь",watch_queue_hint:"Порядок воспроизведения задаётся стрелками. Фильтры меняют только вид списка.",
  watch_up:"Поднять в очереди",watch_down:"Опустить в очереди",watch_remove:"Убрать из истории",
  watch_done:"Просмотрено",watch_mark:"Отметить просмотренным",watch_undo:"Снять отметку",watch_restart:"С начала",
  watch_from:"С {time}",watch_next:"Далее в плейлисте",watch_next_queue:"Далее в очереди",
  watch_empty_resume:"Здесь появятся видео, которые вы начали смотреть и не закончили.",
  watch_empty_history:"История просмотра пока пуста.",watch_empty_favorites:"Нажмите на сердечко, чтобы добавить видео в избранное.",
  watch_empty_queue:"Добавьте видео в очередь с помощью кнопки со знаком плюса на обложке."
});
Object.assign(libraryText.en,{
  extra_filters:"Filters",
  watch_all:"All videos",watch_resume:"Continue",watch_history:"History",watch_favorites:"Favorites",watch_queue:"Queue",
  watch_settings:"Playback settings",watch_save:"Save history and playback position",watch_auto:"Play the next video automatically",
  watch_clear:"Clear history",watch_clear_ask:"Remove history, positions and watched marks from this browser? Favorites and queue will stay.",
  watch_local:"Stored only in this browser. Disabling history hides saved positions and stops recording new ones.",
  watch_off:"History is off",watch_warning:"Your browser could not save playback data. Changes may be lost on reload.",
  watch_fav_add:"Add to favorites",watch_fav_del:"Remove from favorites",watch_queue_add:"Add to queue",watch_queue_del:"Remove from queue",
  watch_queue_clear:"Clear queue",watch_queue_ask:"Clear the playback queue in this browser?",
  watch_start:"Play queue",watch_queue_hint:"Use the arrows to change playback order. Filters only change what you see.",
  watch_up:"Move up",watch_down:"Move down",watch_remove:"Remove from history",
  watch_done:"Watched",watch_mark:"Mark as watched",watch_undo:"Mark as unwatched",watch_restart:"Start over",
  watch_from:"From {time}",watch_next:"Next in playlist",watch_next_queue:"Next in queue",
  watch_empty_resume:"Videos you started but haven't finished will appear here.",
  watch_empty_history:"Your viewing history is empty.",watch_empty_favorites:"Click the heart on a video to save it to favorites.",
  watch_empty_queue:"Use the plus button on a thumbnail to add a video to the queue."
});

let watchView="all", watchData, watchSession, queueItems=[];
const watchIcons={
  favorites:'<path d="M20.5 5.7a5.4 5.4 0 0 0-7.7 0l-.8.8-.8-.8a5.45 5.45 0 0 0-7.7 7.7l8.5 8 8.5-8a5.45 5.45 0 0 0 0-7.7Z"/>',
  queue:'<path d="M3 5h14M3 10h14M3 15h7M17 13v8M13 17h8"/>',
  queued:'<path d="M3 5h14M3 10h14M3 15h6M13 17l3 3 6-7"/>',
  done:'<path d="m4 12 5 5L20 6"/>',
  next:'<path d="m6 5 10 7-10 7zM19 5v14"/>',
  remove:'<path d="M6 6l12 12M6 18 18 6"/>',
  up:'<path d="m5 14 7-7 7 7"/>',down:'<path d="m5 10 7 7 7-7"/>',
  restart:'<path d="M3 11a9 9 0 1 1 2 7M3 4v7h7"/>'
};
function watchIcon(name){
  return `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${watchIcons[name]}</svg>`;
}
function watchButton(action,label,icon,text="",pressed=null,disabled=false){
  return `<button type="button" class="sm watch-btn" data-watch="${action}" title="${t(label)}" aria-label="${t(label)}"
    ${pressed===null?"":`aria-pressed="${pressed}"`} ${disabled?"disabled":""}>${watchIcon(icon)}${text}</button>`;
}
function watchLists(key){
  const favorite=watchData.favorites.includes(key), queued=watchData.queue.includes(key);
  return watchButton("favorites",favorite?"watch_fav_del":"watch_fav_add","favorites","",favorite)
    +watchButton("queue",queued?"watch_queue_del":"watch_queue_add",queued?"queued":"queue","",queued);
}
function watchProgress(v){
  const r=watchData.get(v.key);
  if(!r)return "";
  if(r.done)return `<span class="watch-done">${watchIcon("done")}${t("watch_done")}</span>`;
  const duration=r.duration||v.seconds;
  return duration?`<span class="watch-track"><span style="width:${Math.min(100,100*r.seconds/duration)}%"></span></span>`:"";
}
function watchCaption(v){
  const r=watchData.get(v.key);
  const parts=[];
  if(r&&!r.done)parts.push(t("watch_from",{time:clockLabel(r.seconds)}));
  if(r&&watchView==="history")parts.push(dt(r.at));
  return parts.length?`<small class="watch-time">${esc(parts.join(" · "))}</small>`:"";
}
function watchTileActions(v){
  const i=queueItems.indexOf(v);
  let actions=`<div class="tile-tools">${watchLists(v.key)}</div>`;
  if(["history","resume"].includes(watchView))
    actions+=watchButton("remove","watch_remove","remove",t("watch_remove"));
  if(watchView==="queue")
    actions+=`<div class="queue-order"><span class="mono">${i+1}</span>
      ${watchButton("up","watch_up","up","",null,i<=0)}
      ${watchButton("down","watch_down","down","",null,i===queueItems.length-1)}</div>`;
  return actions;
}

function watchFilter(hits){
  const db=watchData, byKey=new Map(videos.map(v=>[v.key,v]));
  const history=videos.filter(v=>db.get(v.key)).sort((a,b)=>db.get(b.key).at-db.get(a.key).at);
  queueItems=db.queue.map(key=>byKey.get(key)).filter(Boolean);
  const views={all:hits};
  if(db.enabled){
    views.resume=history.filter(v=>!db.get(v.key).done);
    views.history=history;
  }
  views.favorites=db.favorites.map(k=>byKey.get(k)).filter(Boolean).reverse();
  views.queue=queueItems;
  if(!views[watchView])watchView="all";
  $("#watchViews").innerHTML=Object.entries(views).map(([name,list])=>
    `<button data-view="${name}" aria-pressed="${watchView===name}">${t("watch_"+name)}${name!=="all"&&list.length?` <span>${list.length}</span>`:""}</button>`).join("");
  $("#watchSave").checked=db.enabled;
  $("#watchAuto").checked=db.auto;
  $("#watchClear").disabled=!db.count;
  $("#libSort").hidden=watchView!=="all";
  const context=$("#watchContext"), list=views[watchView];
  context.hidden=false;
  context.dataset.empty=String(watchView!=="all"&&!list.length);
  if(watchView!=="all"&&!list.length)context.textContent=t("watch_empty_"+watchView);
  else if(watchView==="queue"){
    context.innerHTML=`<button class="sm primary" id="queuePlay">${t("watch_start")}</button>
      <button class="sm" id="queueClear">${t("watch_queue_clear")}</button><span>${t("watch_queue_hint")}</span>`;
    $("#queuePlay").onclick=()=>showMovie(queueItems[0],true);
    $("#queueClear").onclick=()=>{if(confirm(t("watch_queue_ask"))){db.option("queue",[]);drawLibrary();}};
  }else if(!db.enabled)context.textContent=t("watch_off");
  else context.hidden=true;
  const keys=new Set(hits.map(v=>v.key));
  return list.filter(v=>keys.has(v.key));
}

function playerActions(){
  const v=activeMovie, db=watchData, r=db.get(v.key), next=db.next(v,videos);
  const mark=r?.done?"watch_undo":"watch_mark";
  $("#watchActions").innerHTML=watchLists(v.key)
    +(db.enabled?watchButton("done",mark,"done",t("watch_done"),!!r?.done):"")
    +(r&&!r.done?watchButton("restart","watch_restart","restart",t("watch_restart")):"");
  const label=db.queue.includes(v.key)?"watch_next_queue":"watch_next";
  $("#watchNext").innerHTML=next?`<button data-watch="next">${watchIcon("next")}
    <span>${t(label)}</span><b>${esc(next.title)}</b></button>`:"";
  $("#watchNext").hidden=!next;
}
function watchAction(action,v){
  const key=v.key,db=watchData;
  switch(action){
    case "queue":case "favorites":db.toggle(action,key);break;
    case "up":case "down":{
      const target=queueItems[queueItems.indexOf(v)+(action==="up"?-1:1)];
      if(target)db.move(key,target.key);
      break;
    }
    case "done":
      // Discard pending time updates when clearing a mark. A new play can
      // start tracking again, even if the same dialog is still open.
      if(db.get(key)?.done){
        db.remove(key);
        watchSession.started=false;
        watchSession.manual=false;
      }else{
        db.save(key,0,$("#movie").duration,true);
        watchSession.manual=true;
      }
      break;
    case "restart":
      db.remove(key);
      watchSession.manual=false;
      watchSession.started=false;
      $("#movie").currentTime=0;
      $("#movie").play().catch(()=>{});
      break;
    case "remove":db.remove(key);break;
    case "next":{
      const next=db.next(v,videos);
      if(next)showMovie(next,true);
      return;
    }
  }
  if(activeMovie)playerActions();
  else{
    drawLibrary();
    document.querySelector(`.watch-tile[data-key="${key}"] [data-watch="${action}"]`)?.focus({preventScroll:true});
  }
}
function saveWatch(force=false){
  const s=watchSession;
  if(!s||!s.started||s.manual||!watchData.enabled)return;
  const m=s.movie;
  if(m.ended||m.error||!m.currentTime||(!force&&Date.now()-s.saved<5000))return;
  s.saved=Date.now();
  watchData.save(s.key,m.currentTime,m.duration);
}
function openWatch(v,m){
  const key=v.key, s=watchSession={key,movie:m,started:false,manual:false,saved:0};
  playerActions();
  m.onerror=()=>{if(watchSession===s)$("#playbackError").hidden=false;};
  m.onloadedmetadata=()=>{
    if(watchSession!==s||s.manual)return;
    const r=watchData.get(key);
    if(r?.seconds>0 && (!Number.isFinite(m.duration)||r.seconds<m.duration))m.currentTime=r.seconds;
  };
  m.onplaying=()=>{
    if(watchSession!==s)return;
    s.started=true;
    s.saved=0;
  };
  m.ontimeupdate=()=>{if(watchSession===s)saveWatch();};
  m.onpause=m.onseeked=()=>{if(watchSession===s)saveWatch(true);};
  m.onended=()=>{
    if(watchSession!==s||!$("#player").open)return;
    if(!s.manual&&s.started)watchData.save(key,0,m.duration,true);
    s.started=s.manual=false;
    const next=watchData.next(v,videos);
    if(watchData.auto&&next)showMovie(next,true);
    else playerActions();
  };
}
function closeWatch(){
  saveWatch(true);
  watchSession=null;
  activeMovie=null;
  // Detach the element so delayed media events cannot affect the next file.
  const movie=$("#movie"), fresh=movie.cloneNode(false);
  fresh.removeAttribute("src");
  fresh.removeAttribute("poster");
  movie.pause();
  movie.replaceWith(fresh);
  movie.removeAttribute("src");
  movie.replaceChildren();
  movie.load();
}
function bindWatch(){
  watchData=watchStore(()=>localStorage,()=>{
    $("#watchWarning").hidden=$("#watchPlayerWarning").hidden=false;
  });
  $("#watchViews").onclick=e=>{
    const button=e.target.closest("[data-view]");
    if(!button)return;
    watchView=button.dataset.view;
    libraryLimit=36;
    drawLibrary();
    $(`[data-view="${watchView}"]`).focus({preventScroll:true});
  };
  $("#watchSettings").onclick=()=>{
    const options=$("#watchOptions");
    options.hidden=!options.hidden;
    $("#watchSettings").setAttribute("aria-expanded",String(!options.hidden));
  };
  $("#watchSave").onchange=e=>{watchData.option("enabled",e.target.checked);drawLibrary();};
  $("#watchAuto").onchange=e=>watchData.option("auto",e.target.checked);
  $("#watchClear").onclick=()=>{
    if(confirm(t("watch_clear_ask"))){watchData.clear();drawLibrary();}
  };
  $("#watchActions").onclick=$("#watchNext").onclick=e=>{
    const button=e.target.closest("[data-watch]");
    if(button)watchAction(button.dataset.watch,activeMovie);
  };
  window.addEventListener("pagehide",()=>saveWatch(true));
  document.addEventListener("visibilitychange",()=>{if(document.hidden)saveWatch(true);});
  window.addEventListener("storage",e=>{
    if(!watchData.sync(e.key))return;
    if(activeMovie){
      if(!watchData.get(activeMovie.key)&&$("#movie").paused)watchSession.started=false;
      playerActions();
    }else if(!$('[data-p="library"]').hidden)drawLibrary();
  });
}
