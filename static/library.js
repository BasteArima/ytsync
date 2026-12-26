const libraryText = {
  ru:{
    tab_library:"Библиотека",tab_health:"Состояние",fill_folder:"Дополнить папку",fill_one:"Получить метаданные",
    lib_search:"Поиск по названию, автору или ID",all_folders:"Все папки",sort:"Сортировка",availability:"Доступность",
    duration_filter:"Длительность",resolution:"Разрешение",file_size:"Размер файла",reset_filters:"Сбросить",
    load_more:"Показать ещё",close_player:"Закрыть",local_file:"Скачать файл",play_error:"Браузер не смог воспроизвести файл. Скачайте его или откройте в Jellyfin.",
    recent_first:"Недавно добавлены",old_first:"Сначала старые",published_first:"По дате публикации",
    oldest_pub:"Сначала ранние публикации",heaviest:"Сначала крупные",longest:"Сначала длинные",
    listed:"В плейлисте",rescued:"Спасено",gone:"Вне плейлиста",local:"Локальные",unlinked:"Без ID",
    under5:"До 5 мин",medium_length:"5–30 мин",over30:"От 30 мин",short_size:"До 100 МБ",
    mid_size:"100 МБ – 1 ГБ",large_size:"От 1 ГБ",low_res:"Ниже 720p",check_file:"Проверить",
    no_results:"Ничего не найдено",estimated:"Для старых файлов дата добавления приблизительная.",
    fill_hint:"Выберите папку, чтобы дополнить метаданные, обложки и субтитры для старых видео.",
    ask_fill:"Получить данные с YouTube для «{name}»? Добавятся недостающие NFO, обложки и субтитры RU/EN. Видео и существующие файлы останутся без изменений.",
    fill_sent:"В очереди на дополнение — {n}. Ход выполнения виден во вкладке «Состояние».",
    added_date:"Добавлено",pub_date:"Опубликовано",no_video:"Нет видеодорожки",no_audio:"Нет звука",duration:"Нет длительности",unreadable:"Ошибка чтения",
    archive_check:"Проверка архива",verify_hint:"Проверяем заголовки, дорожки и длительность каждые 30 дней. Содержимое видео не меняется.",
    issues:"Требуют проверки",unmatched:"ID из archive.txt без привязки к файлу",unchecked_hint:"Возможны ручные совпадения. Проверьте файлы без ID перед повторной загрузкой.",
    audit_title:"Дубликаты",audit_run:"Сравнить файлы",audit_active:"Сравниваю",audit_intro:"Сравниваем файлы одинакового размера по SHA-256. Архив останется без изменений.",
    audit_same:"Точные совпадения",audit_saving:"Можно освободить",repeat_ids:"Повторяющиеся ID",skipped_files:"Пропущено при чтении",
    hardlinks:"Для одинаковых копий на одном диске можно использовать жёсткие ссылки после проверки. Разные версии одного ID не объединяются.",
    metadata_jobs:"Метаданные и Jellyfin",metadata_hint:"Дополнение идёт по одному видео между загрузками. Для старых файлов выберите папку в библиотеке.",
    cancel_fill:"Снять задания для старых файлов",last_check:"Успешная проверка",last_download:"Последняя загрузка",folder_label:"Папка",
    attempts:"Сбоев подряд",action_cookies:"Проверьте куки.",action_space:"Проверьте свободное место.",action_logs:"См. журнал.",
    action_format:"Проверьте формат и версию yt-dlp.",low_disk:"Свободное место приближается к резерву {n} ГБ."
  },
  en:{
    tab_library:"Library",tab_health:"Health",fill_folder:"Enrich folder",fill_one:"Fetch metadata",
    lib_search:"Search by title, channel or ID",all_folders:"All folders",sort:"Sort by",availability:"Availability",
    duration_filter:"Duration",resolution:"Resolution",file_size:"File size",reset_filters:"Reset",load_more:"Show more",
    close_player:"Close",local_file:"Download file",play_error:"Browser playback failed. Download the file or open it in Jellyfin.",
    recent_first:"Recently added",old_first:"Oldest added",published_first:"Newest published",oldest_pub:"Oldest published",
    heaviest:"Largest first",longest:"Longest first",listed:"In playlist",rescued:"Rescued",gone:"Left playlist",local:"Local",unlinked:"No ID",
    under5:"Under 5 min",medium_length:"5–30 min",over30:"30 min or more",short_size:"Under 100 MB",mid_size:"100 MB – 1 GB",
    large_size:"1 GB or more",low_res:"Below 720p",check_file:"Review",no_results:"No matches",
    estimated:"Date added is approximate for older files.",fill_hint:"Select a folder to fetch metadata, covers and subtitles for older videos.",
    ask_fill:"Fetch YouTube metadata for “{name}”? Only missing NFO, covers and RU/EN subtitles will be added. Existing files are preserved.",
    fill_sent:"Queued for enrichment: {n}. Track progress on the Health tab.",added_date:"Added",pub_date:"Published",
    no_video:"No video track",no_audio:"No audio",duration:"Missing duration",unreadable:"Read error",
    archive_check:"Archive health",verify_hint:"Headers, streams and duration are checked every 30 days. Videos are left untouched.",
    issues:"Needs review",unmatched:"Archive IDs without a linked file",unchecked_hint:"Check manually matched files without IDs before downloading again.",
    audit_title:"Duplicates",audit_run:"Compare files",audit_active:"Comparing",audit_intro:"Compares files of equal size using SHA-256. This is a read-only scan.",
    audit_same:"Exact matches",audit_saving:"Potential saving",repeat_ids:"Repeated IDs",skipped_files:"Read errors",
    hardlinks:"After review, identical copies on the same filesystem can use hard links. Different versions stay separate.",
    metadata_jobs:"Metadata and Jellyfin",metadata_hint:"One video at a time between downloads. Select a folder in Library to enrich older files.",
    cancel_fill:"Cancel pending backfill",last_check:"Successful check",last_download:"Last download",folder_label:"Folder",
    attempts:"Consecutive failures",action_cookies:"Check cookies.",action_space:"Check free disk space.",action_logs:"See log.",
    action_format:"Check the format and yt-dlp version.",low_disk:"Free space is approaching the {n} GB reserve."
  }
};

let videos=[], libraryLimit=36, activeMovie=null, healthTimer, reportSignature="";
const filterChoices = {
  libSort:["recent_first","old_first","published_first","oldest_pub","heaviest","longest"],
  libStatus:["availability","listed","rescued","gone","local","unlinked","check_file"],
  libDuration:["duration_filter","under5","medium_length","over30"],
  libQuality:["resolution","low_res","720p","1080p","1440p","2160p+"],
  libSize:["file_size","short_size","mid_size","large_size"]
};
function choices(id, options) {
  const box=$("#"+id), old=box.value;
  box.innerHTML=options.map(([value,name])=>`<option value="${esc(value)}">${esc(name)}</option>`).join("");
  if(options.some(([value])=>value===old)) box.value=old;
}
function libraryLanguage(){
  $("#watchSettings").setAttribute("aria-label",t("watch_settings"));
  for(const [id,keys] of Object.entries(filterChoices)) choices(id,keys.map((k,i)=>[i?k:"",t(k)]));
  libraryFolders();
  reportSignature="";
  if(!$('[data-p="library"]').hidden) drawLibrary();
  if(!$('[data-p="health"]').hidden) loadHealth();
}
function libraryFolders(){
  choices("libFolder",[["",t("all_folders")],...[...new Set(videos.map(v=>v.folder))].sort().map(f=>[f,f])]);
}
function openLibraryTab(tab) {
  clearTimeout(healthTimer);
  if(tab==="library") loadLibrary();
  if(tab==="health") loadHealth();
}
async function loadLibrary(){
  $("#libNotice").classList.remove("lib-tip");
  $("#libNotice").textContent=t("loading");
  try{
    videos=(await api("/api/library")).items;
    libraryFolders();
    drawLibrary();
  }catch(e){ $("#libNotice").textContent=e.message; }
}
function quality(v){
  const n=Math.min(v.width||0,v.height||0);
  return !n?"":n>=2160?"2160p+":n>=1440?"1440p":n>=1080?"1080p":n>=720?"720p":"low_res";
}
function clockLabel(seconds){
  if(!seconds) return "—";
  const n=Math.round(seconds), pad=x=>String(x).padStart(2,"0");
  return (n>=3600?Math.floor(n/3600)+":":"")+pad(Math.floor(n/60)%60)+":"+pad(n%60);
}
function drawLibrary(){
  const q=$("#libSearch").value.trim().toLowerCase(), folder=$("#libFolder").value;
  const status=$("#libStatus").value, duration=$("#libDuration").value, size=$("#libSize").value;
  const res=$("#libQuality").value, order=$("#libSort").value;
  $("#libFill").disabled=!folder;
  for(const el of document.querySelectorAll(".lib-filters select")) el.classList.toggle("chosen",!!el.value);
  const count=document.querySelectorAll("#extraFilters .chosen").length;
  $("#filterToggle").textContent=t("extra_filters")+(count?" · "+count:"");
  let hits=videos.filter(v=>{
    if(folder && folder!==v.folder) return false;
    if(q && ![v.title,v.author,v.id].some(x=>x && x.toLowerCase().includes(q))) return false;
    if(status && !(status==="unlinked"?!v.id:status==="check_file"?v.issue:v.status===status)) return false;
    if(duration && (!v.seconds || duration!==(v.seconds<300?"under5":v.seconds<1800?"medium_length":"over30"))) return false;
    if(size && size!==(v.size<1e8?"short_size":v.size<1e9?"mid_size":"large_size")) return false;
    return !res || res===quality(v);
  });
  hits.sort((a,b)=>{
    if(order==="longest") return b.seconds-a.seconds;
    if(order==="heaviest") return b.size-a.size;
    if(order==="published_first" || order==="oldest_pub"){
      if(!a.published || !b.published) return Number(!!b.published)-Number(!!a.published);
      return a.published.localeCompare(b.published)*(order==="oldest_pub"?1:-1);
    }
    return (a.added-b.added)*(order==="old_first"?1:-1);
  });
  hits=watchFilter(hits);
  $("#libCount").textContent=hits.length+" / "+videos.length;
  $("#libNotice").textContent=watchView==="all"?(!folder?t("fill_hint")+" ":"")+t("estimated"):"";
  $("#libNotice").classList.add("lib-tip");
  $("#libGrid").innerHTML=hits.slice(0,libraryLimit).map(v=>{
    const tag=v.issue?"check_file":v.status==="rescued"?"rescued":"";
    return `<div class="watch-tile" data-key="${v.key}"><button type="button" class="tile" data-key="${v.key}">
      <span class="still"><img src="/api/library/${v.key}/preview" loading="lazy" decoding="async" alt="">
      ${tag?`<i class="tag ${v.issue?"check":"saved"}">${t(tag)}</i>`:""}<i>${clockLabel(v.seconds)}</i>${watchProgress(v)}</span>
      <b title="${esc(v.title)}">${esc(v.title)}</b>
      <small>${esc(v.author||v.folder)}${v.author?" · "+esc(v.folder):""}</small>
      <small>${esc(v.width?Math.min(v.width,v.height)+"p":v.fmt)} · ${volume(v.size)}${v.published?" · "+esc(v.published):""}</small>
      ${watchCaption(v)}</button>${watchTileActions(v)}</div>`;
  }).join("")||($("#watchContext").dataset.empty==="true"?"":`<div class="empty">${t("no_results")}</div>`);
  $("#libMore").hidden=hits.length<=libraryLimit;
}
async function showMovie(v,play=false){
  if(activeMovie)closeWatch();
  const base="/api/library/"+v.key, movie=$("#movie");
  activeMovie=v;
  jellyLink(v);
  $("#movieTitle").textContent=v.title;
  if(!$("#player").open)$("#player").showModal();
  $("#player").scrollTop=0;
  $("#playbackError").hidden=true;
  $("#movieNotice").textContent="";
  $("#movieDescription").textContent="";
  $("#movieMeta").textContent="";
  $("#original").hidden=!v.id;
  $("#original").href=v.id?"https://youtu.be/"+encodeURIComponent(v.id):"";
  $("#localFile").href=base+"/video?download=1";
  $("#libOne").hidden=!v.id;
  openWatch(v,movie);
  movie.poster=base+"/preview";
  movie.src=base+"/video";
  if(play)movie.play().catch(()=>{});
  try{
    const detail=await api(base);
    if(activeMovie!==v || !movie.isConnected) return;
    const channel=detail.channel && /^UC[\w-]{22}$/.test(detail.channel)
      ? `<a target="_blank" rel="noopener noreferrer" href="https://www.youtube.com/channel/${detail.channel}">${esc(v.author||detail.channel)} ↗</a>` : esc(v.author);
    $("#movieMeta").innerHTML=`<b>${channel}</b> ${esc(v.folder)} · ${t(v.status)} · ${v.fmt} · ${volume(v.size)}
      ${v.width?` · ${v.width}×${v.height} · ${esc(v.video)} / ${esc(v.audio)}`:""}${detail.nfo?" · NFO":""}
      <br>${t("added_date")} ${v.estimated?"≈ ":""}${new Date(v.added*1000).toLocaleDateString(loc())}
      ${v.published?" · "+t("pub_date")+" "+esc(v.published):""}`;
    $("#movieDescription").textContent=detail.description||detail.file;
    for(const lang of detail.tracks){
      const track=document.createElement("track");
      track.kind="subtitles"; track.srclang=lang; track.label=lang; track.src=base+"/sub/"+lang;
      movie.append(track);
    }
  }catch(e){if(movie.isConnected)$("#movieNotice").textContent=e.message;}
}
async function enrich(item){
  const name=item?item.title:$("#libFolder").value;
  if(!name||!confirm(t("ask_fill",{name})))return;
  const target=$(item?"#movieNotice":"#libNotice");
  target.classList.remove("lib-tip");
  try{
    const r=await api("/api/library/metadata",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify(item?{key:item.key}:{folder:name})});
    target.textContent=t("fill_sent",{n:r.count});
  }catch(e){target.textContent=e.message;}
}
function showAlerts(s){
  const messages=(s.alerts||[]).map(a=>`${a.folder} · ${t("attempts")} — ${a.attempts}. ${t("action_"+a.action)}`);
  if(s.cooldown)messages.unshift(t("msg_limited")+". "+t("cooldown_until")+" "+dt(s.cooldown*1000));
  const reserve=s.config.min_free_gb;
  if(s.space_ok && reserve>0 && s.disk.free_gb<reserve*1.25) messages.push(t("low_disk",{n:reserve}));
  if(messages.length) $("#warn").innerHTML+=messages.map(m=>`<div class="banner">${esc(m)}</div>`).join("");
}
async function loadHealth(){
  clearTimeout(healthTimer);
  try{
    const h=await api("/api/maintenance"), a=h.audit, j=h.jobs;
    $("#healthError").textContent="";
    const preservation=await api("/api/preserve");
    const sig=JSON.stringify([h,preservation,lang]);
    if(sig!==reportSignature){
      reportSignature=sig;
      const opened=[...document.querySelectorAll("#healthReport details[open]")].map(x=>x.dataset.id);
      const group=(key,items)=>items.length?`<details data-id="${key}" ${opened.includes(key)?"open":""}>
        <summary>${t(key)} · ${items.length}</summary>${items.map(i=>`<div class="health-files">${i}</div>`).join("")}</details>`:"";
      const r=h.progress;
      const missing=Object.entries(h.missing).map(([name,ids])=>esc(name)+" · "+esc(ids.join(", ")));
      $("#healthReport").innerHTML=`
       <div class="card">
         <div class="health-head"><h3>${t("archive_check")}</h3><strong>${h.checked} / ${h.total}</strong></div>
         <div class="prog"><i style="width:${Math.min(100,h.checked*100/Math.max(1,h.total))}%"></i></div>
         <p class="hint">${t("verify_hint")} ${h.last?dt(h.last*1000):""}</p>
         ${preserveReport(preservation,h.total)}
         ${group("unmatched",missing)}
         ${missing.length?`<p class="hint">${t("unchecked_hint")}</p>`:""}
       </div>
       <div class="card">
         <div class="health-head"><h3>${t("audit_title")}</h3>
         <button id="auditRun" ${h.running?"disabled":""}>${h.running?t("audit_active")+" "+(r.checked||0)+"/"+(r.total||0):t("audit_run")}</button></div>
         <p class="hint">${t("audit_intro")}</p>
         ${a?`<strong>${t("audit_saving")} · ${volume(a.saving)}</strong>
         <span class="hint"> · ${dt(a.at)} · ${t("audit_same")} — ${a.groups.length}</span>
         ${group("audit_same",a.groups.map((g,i)=>duplicateRow(g,i,h.running)))}
         ${group("repeat_ids",Object.entries(a.repeated).map(([id,paths])=>`<b>${esc(id)}</b><br>${paths.map(esc).join("<br>")}`))}
         ${group("skipped_files",a.skipped.map(esc))}
         <p class="hint">${t("hardlinks")}</p>`:""}
         ${preservation.links?`<p class="hint">${t(preservation.links)}</p>`:""}
       </div>
       <div class="card">
         <div class="health-head"><h3>${t("metadata_jobs")}</h3>
         <button id="jellySettings" class="sm" data-preserve="server">${t("jelly_url")}</button>
         ${j.queued?`<button id="cancelFill">${t("cancel_fill")}</button>`:""}</div>
         <p class="hint">${t("metadata_hint")}</p>
         <span class="chip">${t("queued")} · ${(j.new||0)+(j.queued||0)}</span>
         <span class="chip ok">${t("done")} · ${j.done||0}</span>
         <span class="chip ${j.failed?"warn":""}">${t("failed")} · ${j.failed||0}</span>
       </div>
       <div class="scroll"><table><thead><tr><th>${t("folder_label")}</th><th>${t("last_check")}</th><th>${t("last_download")}</th></tr></thead>
       <tbody>${h.runs.map(x=>`<tr><td>${esc(x.folder)}</td><td>${dt(x.checked)}</td><td>${dt(x.download)}</td></tr>`).join("")}</tbody></table></div>`;
      bindPreserve(preservation,a);
    }
  }catch(e){ $("#healthError").textContent=e.message; }
  clearTimeout(healthTimer);
  if(!$('[data-p="health"]').hidden)healthTimer=setTimeout(loadHealth,5000);
}
function bindLibrary(){
  bindWatch();
  libraryLanguage();
  $("#libSearch").oninput=()=>{libraryLimit=36;drawLibrary();};
  for(const name of ["libFolder",...Object.keys(filterChoices)]) $("#"+name).onchange=$("#libSearch").oninput;
  $("#libReload").onclick=loadLibrary;
  $("#filterToggle").onclick=e=>{
    const b=e.currentTarget;
    b.setAttribute("aria-expanded",String(b.getAttribute("aria-expanded")!=="true"));
  };
  $("#libReset").onclick=()=>{
    for(const name of ["libSearch","libFolder",...Object.keys(filterChoices)]) $("#"+name).value="";
    libraryLimit=36;drawLibrary();
  };
  $("#libMore").onclick=()=>{libraryLimit+=36;drawLibrary();};
  $("#libGrid").onclick=e=>{
    const button=e.target.closest("[data-key]");
    if(!button)return;
    const item=videos.find(v=>v.key===button.dataset.key);
    const action=e.target.closest("[data-watch]");
    if(action)watchAction(action.dataset.watch,item);
    else showMovie(item);
  };
  $("#movieClose").onclick=()=>$("#player").close();
  $("#player").onclose=()=>{
    if($("#player").open)return;
    const key=activeMovie?.key;
    closeWatch();
    drawLibrary();
    if(key)document.querySelector(`.tile[data-key="${key}"]`)?.focus({preventScroll:true});
  };
  $("#libFill").onclick=()=>enrich(null);
  $("#libOne").onclick=()=>enrich(activeMovie);
  $("#healthRefresh").onclick=loadHealth;
  $("#healthReport").onclick=async e=>{
    if(!["auditRun","cancelFill"].includes(e.target.id))return;
    e.target.disabled=true;
    try{
      if(e.target.id==="auditRun")await api("/api/maintenance/audit",{method:"POST"});
      else await api("/api/library/metadata",{method:"DELETE"});
      reportSignature="";
      await loadHealth();
    }catch(err){$("#healthError").textContent=err.message; e.target.disabled=false;}
  };
}
