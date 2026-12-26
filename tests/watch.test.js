const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../static/watch-store.js"), "utf8");
const store = vm.runInThisContext("(() => {"+source+"; return watchStore; })()");
const a="a".repeat(32), b="b".repeat(32), c="c".repeat(32);

function local(){
  const data = new Map();
  return {
    key(i){ return [...data.keys()][i]; },
    get length(){ return data.size; },
    setItem(k,v){ data.set(k,v); },
    getItem(k){ return data.get(k)??null; },
    removeItem(k){ data.delete(k); }
  };
}

test("positions survive reload, disabling hides and suspends history",()=>{
  const db=local(), open=()=>store(()=>db,assert.fail);
  let s=open();
  s.save(a,15.2,90);
  s.save(b,90,90,true);
  s.save(c,0,20);
  s=open();
  assert.equal(s.get(a).seconds,15.2);
  assert.equal(s.get(b).done,true);
  assert.equal(s.count,2);
  s.option("enabled",false);
  s=open();
  assert.equal(s.get(a),undefined);
  s.save(a,17,90);
  s.save(c,8,90);
  s.option("enabled",true);
  assert.equal(s.get(a).seconds,15.2);
  assert.equal(s.get(c),undefined);
  s.remove(a);
  assert.equal(open().count,1);
});

test("clearing history preserves favorites, queue and unrelated preferences",()=>{
  const db=local(), s=store(()=>db,assert.fail);
  db.setItem("other","keep");
  s.toggle("favorites",a);
  s.toggle("queue",b);
  s.save(a,2,12);
  s.save(b,3,15);
  s.clear();
  const after=store(()=>db,assert.fail);
  assert.equal(after.count,0);
  assert.equal(after.auto,false);
  assert.deepEqual(after.favorites,[a]);
  assert.deepEqual(after.queue,[b]);
  assert.equal(db.getItem("other"),"keep");
});

test("advance within playlist, prefer queue order, skip absent files, stop at end",()=>{
  const s=store(()=>local(),assert.fail);
  const items=[{key:a,folder:"x",position:2},{key:b,folder:"y",position:3},
               {key:c,folder:"x",position:8}];
  assert.equal(s.next(items[0],items).key,c);
  assert.equal(s.next(items[1],items),null);
  assert.equal(s.next({folder:"x",position:null},items),null);
  s.toggle("queue",a);
  s.toggle("queue",c);
  s.toggle("queue",b);
  assert.equal(s.next(items[0],items.slice(0,2)).key,b);
  s.move(c,b);
  assert.equal(s.next(items[0],items).key,b);
  s.move(a,c);
  assert.equal(s.next(items[0],items),null);
});

test("other tabs can remove history or disable tracking",()=>{
  const db=local(), one=store(()=>db,assert.fail), two=store(()=>db,assert.fail);
  one.save(a,11,45);
  const key=db.key(0);
  two.sync(key);
  assert.equal(two.get(a).seconds,11);
  two.remove(a);
  one.sync(key);
  assert.equal(one.count,0);
  two.option("enabled",false);
  one.sync(db.key(0));
  assert.equal(one.enabled,false);
});

test("storage failures keep the player usable in memory",()=>{
  let warnings=0;
  const s=store(()=>{throw Error("blocked");},()=>warnings++);
  s.save(a,4,50);
  s.toggle("favorites",a);
  assert.equal(warnings,1);
  assert.equal(s.get(a).seconds,4);
  assert.deepEqual(s.favorites,[a]);
});
