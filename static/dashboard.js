const dashboardText = {
  ru: {
    archive:"Видео в архиве", rescued_total:"Спасено", length:"Длительность",
    hours:"ч", minutes:"мин", month:"Загрузки за 30 дней", free:"Свободно на диске",
    show_stats:"Объём по папкам и крупные файлы", big:"Пять самых больших видео",
    folder_size:"Объём видео", total_of:"из", working:"Считаю", unknown:"без длительности",
    disk_est:"До заполнения примерно {n} дн.", sampling:"Прогноз после недели наблюдений",
    steady:"Нет устойчивого роста", inbox:"Inbox · отдельно", recent:"Загрузки по ссылке",
    get_video:"Скачать", link_hint:"Вставьте ссылку на видео YouTube", destination:"Папка для скачивания",
    bad_link:"Нужна ссылка на одно видео YouTube или Shorts.", bad_folder:"Выберите доступную папку.",
    duplicate:"Этот ролик уже стоит в очереди.", already_saved:"Видео уже есть в выбранной папке.",
    direct_ok:"В очереди · {id} → {folder}", queued:"В очереди", done:"Скачано", failed:"Ошибка",
    cancelled:"Отменено", again:"Повторить", cfg_interval:"Проверять новые видео",
    interval_hint:"От полуночи по времени сервера. Загрузки в тихие часы ждут в очереди.",
    every_h:"поиск каждые {n} ч", saved_cfg:"Сохранено", stage_check:"поиск новых",
    log_check:"проверка новых видео в {h}:00, плейлистов в очереди — {n}",
    schedule_hint:"Укажите часы от 0 до 23 через запятую. Пустое поле отключает соответствующее расписание.",
    sync_job:"синхронизация", chart_date:"{date} · скачано {n}", available:"доступно",
  },
  en: {
    archive:"Archived videos", rescued_total:"Rescued", length:"Duration", hours:"h", minutes:"min",
    month:"Downloads in 30 days", free:"Free disk space", show_stats:"Storage by folder and largest videos",
    big:"Five largest videos", folder_size:"Video storage", total_of:"of", working:"Measuring",
    unknown:"missing duration", disk_est:"Full in about {n} days", sampling:"Forecast after one week",
    steady:"No sustained growth", inbox:"Inbox · standalone", recent:"Link downloads",
    get_video:"Download", link_hint:"Paste a YouTube video URL", destination:"Download folder",
    bad_link:"Enter a YouTube video or Shorts link.", bad_folder:"Select a valid folder.",
    duplicate:"Already in the queue.", already_saved:"Already saved in this folder.",
    direct_ok:"Queued · {id} → {folder}", queued:"Queued", done:"Downloaded", failed:"Failed",
    cancelled:"Cancelled", again:"Retry", cfg_interval:"Check for new videos",
    interval_hint:"From midnight in server time. Downloads wait until quiet hours end.",
    every_h:"check every {n} h", saved_cfg:"Saved", stage_check:"checking for new videos",
    log_check:"checking for new videos at {h}:00, {n} playlists queued",
    schedule_hint:"Enter hours from 0 to 23, separated by commas. Leave blank to disable a schedule.",
    sync_job:"sync", chart_date:"{date} · {n} downloaded", available:"available",
  }
};

function volume(bytes) {
  if (bytes == null) return "—";
  const n = bytes >= 1e12 ? 3 : bytes >= 1e9 ? 2 : 1;
  return (bytes / (1000 ** (n+1))).toLocaleString(loc(), {maximumFractionDigits:n===3 ? 2 : 1})
    + " " + ["","MB","GB","TB"][n];
}

let overviewAt = 0, lastData, lastFolders, lastLinks, lastMetrics;
function metrics(s, data) {
  const d = s.disk;
  const rescued = s.playlists.reduce((n,p) => n+p.rescued, 0);
  const signature = JSON.stringify([lang, data, d, rescued]);
  if (signature === lastMetrics) return;
  lastMetrics = signature;
  const max = Math.max(1,...data.daily.map(x => x[1]));
  const total = data.daily.reduce((sum,x)=>sum+x[1],0);
  const label = ([date,n]) => t("chart_date", {date:new Date(date+"T12:00:00").toLocaleDateString(loc()),n});
  const bars = data.daily.map(pair => `<i title="${esc(label(pair))}" style="height:${Math.max(8,100*pair[1]/max)}%" class="${pair[1]?"filled":""}"></i>`).join("");
  const forecast = data.days_left != null ? t("disk_est",{n:data.days_left})
    : t(data.history_days < 8 ? "sampling" : "steady");
  const duration = data.measured ? `${Math.floor(data.seconds/3600)} ${t("hours")} ${Math.floor(data.seconds/60)%60} ${t("minutes")}` : "—";
  const measure = data.processed < data.files ? `${t("working")} · ${data.processed}/${data.files}`
    : data.files > data.measured ? `${data.files-data.measured} ${t("unknown")}` : "";
  $("#metrics").innerHTML = `
    <div><span>${t("archive")}</span><strong>${data.files}</strong>
      <small>${volume(data.bytes)} · ${t("rescued_total")} ${rescued}</small></div>
    <div><span>${t("length")}</span><strong>${duration}</strong>
      <small>${measure || (data.seconds/86400).toLocaleString(loc(),{maximumFractionDigits:1})+(lang==="ru"?" сут.":" days")}</small></div>
    <div><span>${t("month")}</span><strong>${total}</strong>
      <div class="bars" role="img" aria-label="${esc(data.daily.map(label).join(', '))}">${bars}</div></div>
    <div><span>${t("free")}</span><strong>${volume(d.free_gb == null ? null : d.free_gb*1e9)} <em>${t("total_of")} ${volume(d.total_gb == null ? null : d.total_gb*1e9)}</em></strong>
      <div class="storage"><i style="width:${d.used_pct||0}%"></i></div>
      <small>${d.used_pct ?? "—"}% · ${forecast}</small></div>`;
  const rank = ([name,size]) => `<div class="rank"><span title="${esc(name)}">${esc(name)}</span><b>${volume(size)}</b></div>`;
  $("#rankings").innerHTML = `<div><b>${t("folder_size")}</b>${data.folders.map(rank).join("")}</div>
    <div><b>${t("big")}</b>${data.largest.map(rank).join("")}</div>`;
}

function renderDashboard(s) {
  $("#listCount").textContent = s.playlists.length;
  const folders = ["Inbox", ...s.playlists.map(p=>p.folder).filter(f=>f!=="Inbox")];
  const sig = JSON.stringify([lang,folders]);
  if (sig !== lastFolders) {
    lastFolders = sig;
    const sel = $("#quickFolder"), previous = sel.value;
    sel.innerHTML = folders.map(f=>`<option value="${esc(f)}">${esc(f==="Inbox"?t("inbox"):f)}</option>`).join("");
    if (folders.includes(previous)) sel.value = previous;
    for (const opt of $("#cInterval").options) if (+opt.value) opt.textContent = opt.value+" "+t("hours");
  }
  const links = JSON.stringify([lang,s.direct,s.runner.current?.video_id]);
  if (lastLinks !== links) {
    lastLinks = links;
    const message = $("#quickMessage");
    if (message.className === "done") {
      const match = s.direct.find(x => x.video_id===message.dataset.id && x.folder===message.dataset.folder);
      if (match && match.status !== "queued") message.textContent = "";
    }
    $("#recent").hidden = !s.direct.length;
    $("#recentItems").innerHTML = s.direct.map(item => {
      const current = item.video_id===s.runner.current?.video_id && item.folder===s.runner.current?.folder;
      return `<div class="linkitem"><a target="_blank" rel="noopener" href="https://youtu.be/${esc(item.video_id)}">${esc(item.video_id)}</a>
        <span>/${esc(item.folder)}</span><span class="grow"></span>
        <span class="${item.status}">${t(current?"stage_download":item.status)}</span>
        ${["failed","cancelled"].includes(item.status) ? `<button class="sm" data-again="${esc(item.video_id)}" data-folder="${esc(item.folder)}">${t("again")}</button>`:""}</div>`;
    }).join("");
  }
  if (lastData) metrics(s,lastData);
  if (Date.now() - overviewAt > 15000) {
    overviewAt = Date.now();
    api("/api/overview").then(data => {lastData=data; metrics(STATE,data);}).catch(console.error);
  }
}

function bindDashboard() {
  $("#newPlaylist").onclick = () => $("#aUrl").focus();
  $("#recentItems").onclick = e => {
    const btn = e.target.closest("[data-again]");
    if (!btn) return;
    $("#quickUrl").value = "https://youtu.be/"+btn.dataset.again;
    $("#quickFolder").value = btn.dataset.folder;
    $("#quickForm").requestSubmit();
  };
  $("#quickForm").onsubmit = async e => {
    e.preventDefault();
    const button = $("#quickForm button"), message = $("#quickMessage");
    const folder = $("#quickFolder").value, url = $("#quickUrl").value.trim();
    button.disabled = true;
    try {
      const r = await api("/api/direct", {method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({url,folder})});
      if ($("#quickUrl").value.trim()===url) $("#quickUrl").value="";
      message.className = "done";
      message.dataset.id = r.video_id;
      message.dataset.folder = folder;
      message.textContent = t("direct_ok",{id:r.video_id,folder});
      $("#recent").open = true;
      overviewAt = 0;
      refresh().catch(console.error);
    } catch (err) {
      message.className = "failed";
      message.textContent = tkey(err.message);
    } finally { button.disabled = false; }
  };
}
