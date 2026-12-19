// node --test reader/tests/collection.test.js
"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const Collection=require("../player/collection.js");
const root=process.env.STRUDY_OUTPUT || path.resolve(__dirname,"../../output/updated");
const read=file=>JSON.parse(fs.readFileSync(path.join(root,file),"utf8"));

test("Bölümün sesi değişmişse eski kitap açılmaz",async()=>{
  const chapters=[{id:"one",fingerprint:"new",audio:"a",start:0,content:1,end:5}];
  const get=async()=>({id:"one",fingerprint:"old",audio:"a",groups:[{}],duration:4});
  await assert.rejects(Collection.join({chapters},get),/değişti/);
});
test("Bölümler arasında önceki kayıt ile yeni başlığın sınırı korunur",()=>{
  const rows=[{s:2,cue:0},{s:3},{s:12,cue:7}];
  assert.equal(Collection.location(rows,0),0);
  assert.equal(Collection.location(rows,6.99),1);
  assert.equal(Collection.location(rows,7),2);
  assert.equal(Collection.location(rows,13),2);
});
test("Kitapta her cümle kendi PDF sayfasına ve doğru ses aralığına bağlı",
    {skip:!fs.existsSync(path.join(root,"whole.json"))},async()=>{
  const index=read("whole.json");
  const plan=await Collection.join(index,async name=>read(name));
  const rows=plan.groups.flatMap(g=>g.items.map((s,i)=>({...s,id:g.chapter.id,
        cue:!g.index&&!i?g.chapter.start:s.s})));
  let end=0,words=0;
  for(const s of rows){
    assert.ok(s.s>=end && s.e>s.s);
    end=s.e;
    words+=(s.wording??s.text).split(/\s+/).length;
    assert.equal(s.times.length,(s.wording??s.text).split(/\s+/).length);
    const source=plan.contexts[s.src];
    assert.equal(s.src,s.id+":"+s.original);
    assert.ok(source.parts.length && Number.isInteger(source.parts[0].page));
    assert.equal(source.text.slice(s.offset,s.offset+s.text.length),s.text);
    assert.ok(s.times.every(t=>t===null || t>=s.s-.01 && t<=s.e+.01));
  }
  assert.equal(index.words,words);
  assert.ok(Math.abs(end-index.duration)<.005);
  for(const c of plan.chapters){
    assert.equal(rows[Collection.location(rows,c.start)].id,c.id);
    assert.equal(rows[Collection.location(rows,c.end-.05)].id,c.id);
  }
});
