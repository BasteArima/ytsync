Object.assign(libraryText.ru,{
  deep:"Полная проверка",deep_one:"Проверить файл",deep_all:"Проверить весь архив",deep_stop:"Остановить",
  deep_hint:"Читает видео и звук целиком. Может занять много часов. Проверить один файл можно из плеера.",
  deep_ask:"Запустить полную проверку всех файлов? Она нагружает процессор и диск. Проверку можно остановить.",
  deep_sent:"Проверка запущена. Результат появится на вкладке «Состояние».",
  deep_done:"Проверено целиком",last_scan:"Последний запуск",cancelled_scan:"Остановлено",busy:"Уже есть активное задание.",
  decode_error:"Ошибка декодирования",short_file:"Запись обрывается раньше конца",interrupted:"Проверка прервалась",
  prepare:"Подготовить копию",prepare_ask:"Загрузить новую копию и проверить её? Текущий файл останется на месте.",
  repair:"Восстановление",fetching:"Загрузка копии",verifying:"Ожидает или проходит проверку",ready:"Копия проверена",old_file:"Сейчас",new_file:"Новая копия",
  replace:"Заменить с резервной копией",dismiss:"Закрыть",reject:"Удалить новую копию",
  replace_ask:"Заменить этот файл проверенной копией? Исходный файл сохранится в .ytsync-repair.",
  replaced:"Файл заменён. Исходная копия",unavailable:"Не удалось скачать видео в исходном контейнере.",
  repair_error:"Проверьте свободное место, доступ к файлу и не изменился ли оригинал.",
  lower_quality:"Новая копия короче или имеет меньшее разрешение. Исходный файл сохранён.",
  link_action:"Объединить копию №{n}",link_ask:"Создать жёсткую ссылку? Оба имени останутся, но изменения содержимого и прав затронут оба файла. Независимой второй копии больше не будет.",
  linking:"Повторно проверяем обе копии…",linked:"Файлы объединены. Для нового отчёта сравните файлы ещё раз.",
  link_error:"Не удалось объединить файлы. Сравните их заново.",
  msg_limited:"YouTube ограничил запросы (HTTP 429)",cooldown_until:"Пауза до",
  jelly_url:"Адрес Jellyfin",jelly_prompt:"Адрес сервера Jellyfin для этого браузера. Оставьте пустым, чтобы скрыть ссылку.",
  find_jelly:"Найти в Jellyfin ↗",cache_clean:"Удалено старых превью за последнюю очистку"
});
Object.assign(libraryText.en,{
  deep:"Full scan",deep_one:"Check file",deep_all:"Scan all files",deep_stop:"Stop",
  deep_hint:"Decodes video and audio in full. This may take many hours. Check a single file from the player.",
  deep_ask:"Decode the entire archive? This uses CPU and disk. You can stop the scan.",
  deep_sent:"Scan started. See Health for the result.",
  deep_done:"Fully checked",last_scan:"Last scan",cancelled_scan:"Stopped",busy:"Another task is active.",
  decode_error:"Decoding error",short_file:"Recording ends early",interrupted:"Check interrupted",
  prepare:"Prepare copy",prepare_ask:"Download and verify a new copy? The current file stays in place.",
  repair:"Recovery",fetching:"Downloading",verifying:"Waiting for or running verification",ready:"Copy verified",old_file:"Current",new_file:"New copy",
  replace:"Replace and back up",dismiss:"Dismiss",reject:"Delete new copy",
  replace_ask:"Replace this file with the verified copy? The original will stay in .ytsync-repair.",
  replaced:"File replaced. Original saved to",unavailable:"Download in the original container failed.",
  repair_error:"Check free space, file access and whether the original has changed.",
  lower_quality:"New copy is shorter or has lower resolution. Original preserved.",
  link_action:"Link copy #{n}",link_ask:"Create a hard link? Both names will remain. Changes to content and permissions affect both files. This removes the independent second copy.",
  linking:"Checking both copies again…",linked:"Copies linked. Compare files again for an updated report.",
  link_error:"Could not link copies. Compare the files again.",
  msg_limited:"YouTube rate limit (HTTP 429)",cooldown_until:"Paused until",
  jelly_url:"Jellyfin URL",jelly_prompt:"Jellyfin server URL for this browser. Leave empty to hide the link.",
  find_jelly:"Find in Jellyfin ↗",cache_clean:"Old previews removed in the last cleanup"
});

function jellyServer(){
  try{return localStorage.getItem("ytsync-jellyfin") ?? `http://${location.hostname}:8096`;}
  catch(e){return "";}
}
function jellyBase(value){
  if(!value)return "";
  const u=new URL(value);
  if(!["https:","http:"].includes(u.protocol)||u.username||u.password)throw Error(t("e_generic"));
  return u.origin+u.pathname.replace(/(\/web)?\/?$/,"");
}
function jellyLink(v){
  const a=$("#jellyfin"), base=jellyBase(jellyServer());
  a.hidden=!base;
  a.href=base?base+"/web/#/search?query="+encodeURIComponent(v.title):"";
}
function preserveAction(action,data){
  return api("/api/preserve/"+action,{method:data?"POST":"DELETE",
    headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
}
document.querySelector("#checkOne").onclick=async()=>{
  try{
    await preserveAction("scan",{key:activeMovie.key});
    $("#movieNotice").textContent=t("deep_sent");
  }catch(e){$("#movieNotice").textContent=t(e.message);}
};
function actionBtn(action,label=action,attr=""){
  return `<button class="sm" data-preserve="${action}" ${attr}>${t(label)}</button>`;
}
function repairReport(job){
  if(!job?.state)return "";
  const info=(a,n)=>esc([a[0]?a[0]+"×"+a[1]:"—",a[2],a[3],a[4]?Math.round(a[4])+" s":"",volume(n)].filter(Boolean).join(" · "));
  const ready=job.state==="ready";
  return `<div class="health-files"><b>${t("repair")}</b> · ${esc(job.path)}
    <p>${t(job.state)} ${esc(job.backup)}</p>
    ${ready?`${t("old_file")} · ${info(job.before,job.size)}<br>
      ${t("new_file")} · ${info(job.after,job.candidate[0])}<p>${actionBtn("replace")}</p>`:""}
    ${["fetching","verifying"].includes(job.state)?"":actionBtn("dismiss",ready?"reject":"dismiss")}</div>`;
}
function preserveReport(p,total){
  const s=p.scan,job=p.repair;
  return `<div class="deep-check">
    <div class="health-head"><b>${t("deep")}</b>
      ${s.running?actionBtn("stop","deep_stop"):actionBtn("all","deep_all",total?"":"disabled")}</div>
    <p class="hint">${t("deep_hint")}</p>
    <span class="chip">${t("deep_done")} · ${p.checked} / ${total}</span>
    ${s.total?`<span class="chip ${s.failed?"warn":""}">${t(s.cancelled?"cancelled_scan":"last_scan")} · ${s.done}/${s.total} · ${t("failed")} ${s.failed}</span>`:""}
    ${s.current?`<div class="health-files">${esc(s.current)}</div>`:""}
    ${!s.running&&s.at?`<p class="hint">${s.total===1?esc(s.last)+" · ":""}${dt(s.at*1000)}</p>`:""}
    ${repairReport(job)}
    ${p.issues.map(i=>`<div class="health-files">${esc(i.path)} · <b>${t(i.issue)}</b>
       ${i.vid&&i.issue!=="interrupted"&&!job?.state?actionBtn("prepare","prepare",`data-key="${i.key}"`):""}</div>`).join("")}
    ${p.previews?`<p class="hint">${t("cache_clean")} · ${p.previews.removed}</p>`:""}
    </div>`;
}
function duplicateRow(g,index,busy){
  return `<b>${volume(g.size)} × ${g.paths.length} · ${t("audit_saving")} ${volume(g.saving)}</b><br>
   ${g.paths.map((path,i)=>(i+1)+". "+esc(path)).join("<br>")}
   ${busy?"":(g.pairs||[]).map((pair,j)=>`<p><button class="sm" data-preserve="link" data-index="${index}" data-pair="${j}">${t("link_action",{n:g.paths.indexOf(pair[1])+1})}</button></p>`).join("")}`;
}
function bindPreserve(p,a){
  document.querySelectorAll("[data-preserve]").forEach(b=>b.onclick=async()=>{
    b.disabled=true;
    try{
      switch(b.dataset.preserve){
        case "server":{
          const value=prompt(t("jelly_prompt"),jellyServer());
          if(value!==null)localStorage.setItem("ytsync-jellyfin",jellyBase(value.trim()));
          return;
        }
        case "all":
          if(!confirm(t("deep_ask")))return;
          await preserveAction("scan",{all:true});break;
        case "stop":await preserveAction("scan");break;
        case "prepare":
          if(!confirm(t("prepare_ask")))return;
          await preserveAction("prepare",{key:b.dataset.key});break;
        case "replace":
        case "dismiss":
          if(b.dataset.preserve==="replace"&&!confirm(t("replace_ask")+"\n"+p.repair.path))return;
          await preserveAction("review",{token:p.repair.token,action:b.dataset.preserve});break;
        case "link":{
          const g=a.groups[b.dataset.index],[source,target]=g.pairs[b.dataset.pair];
          if(!confirm(t("link_ask")+"\n\n"+source+"\n"+target+"\nSHA-256 "+g.sha256))return;
          await preserveAction("link",{at:a.at,source,target,sha:g.sha256,confirm:true});break;
        }
      }
      await loadHealth();
    }catch(e){$("#healthError").textContent=t(e.message);}
    finally{b.disabled=false;}
  });
}
