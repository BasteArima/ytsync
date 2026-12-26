// File keys are hashes of relative paths. No titles, YouTube IDs or credentials.
function watchStore(storage, unavailable) {
  const prefix="ytsync-watch-v1:", entry=prefix+"file:";
  const valid=k=>typeof k==="string" && /^[a-f0-9]{32}$/.test(k);
  let failed=false;
  const records=new Map();
  function read(key,fallback){
    try{
      const value=storage().getItem(key);
      return value===null?fallback:JSON.parse(value);
    }catch(e){
      if(!(e instanceof SyntaxError)) fail();
      return fallback;
    }
  }
  function fail(){
    if(!failed)unavailable();
    failed=true;
  }
  function write(key,value){
    try{
      if(value===null)storage().removeItem(key);
      else storage().setItem(key,JSON.stringify(value));
    }catch(e){fail();}
  }
  function list(name){
    const value=read(prefix+name,[]);
    return Array.isArray(value)?[...new Set(value.filter(valid))]:[];
  }
  function loadRecord(key){
    const r=read(entry+key,null);
    if(r && Number.isFinite(r.at) && Number.isFinite(r.seconds) && r.seconds>=0 &&
       Number.isFinite(r.duration) && r.duration>=0 && typeof r.done==="boolean")records.set(key,r);
    else records.delete(key);
  }
  function load(){
    store.enabled=read(prefix+"enabled",true)!==false;
    store.auto=read(prefix+"auto",false)===true;
    store.favorites=list("favorites");
    store.queue=list("queue");
    records.clear();
    try{
      const db=storage();
      for(let i=0;i<db.length;i++){
        const key=db.key(i);
        if(key?.startsWith(entry)&&valid(key.slice(entry.length)))loadRecord(key.slice(entry.length));
      }
    }catch(e){fail();}
  }
  const store={
    get count(){return records.size;},
    get(key){return this.enabled?records.get(key):undefined;},
    option(name,value){
      this[name]=value;
      write(prefix+name,value);
    },
    toggle(name,key){
      const ids=this[name];
      this.option(name,ids.includes(key)?ids.filter(k=>k!==key):[...ids,key]);
    },
    move(key,relative){
      const ids=[...this.queue],i=ids.indexOf(key),j=ids.indexOf(relative);
      if(i<0||j<0)return;
      [ids[i],ids[j]]=[ids[j],ids[i]];
      this.option("queue",ids);
    },
    save(key,seconds,duration,done=false){
      if(!this.enabled||!valid(key)||(!done&&(!Number.isFinite(seconds)||seconds<=0)))return;
      const r={at:Date.now(),seconds:done?0:seconds,duration:Number.isFinite(duration)?duration:0,done};
      records.set(key,r);
      write(entry+key,r);
    },
    remove(key){
      records.delete(key);
      write(entry+key,null);
    },
    clear(){
      for(const key of records.keys())this.remove(key);
    },
    sync(key){
      if(key===null)load();
      else if(key.startsWith(entry))loadRecord(key.slice(entry.length));
      else if(key.startsWith(prefix))load();
      else return false;
      return true;
    },
    next(video,items){
      const index=this.queue.indexOf(video.key);
      if(index>=0){
        const byKey=new Map(items.map(v=>[v.key,v]));
        for(const key of this.queue.slice(index+1))if(byKey.has(key))return byKey.get(key);
        return null;
      }
      if(video.position==null)return null;
      return items.filter(v=>v.folder===video.folder && v.position>video.position)
        .sort((a,b)=>a.position-b.position)[0]||null;
    }
  };
  load();
  return store;
}
