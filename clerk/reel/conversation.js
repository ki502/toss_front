"use strict";
const panelPort=Number(new URLSearchParams(location.search).get("live"));
if(!Number.isInteger(panelPort)||panelPort<1||panelPort>65535)throw Error("live 설정 확인");
const el=key=>document.getElementById(key);
const port=`http://127.0.0.1:${panelPort}`;
const ctx=new AudioContext({latencyHint:"interactive"});
const signals={인사:"welcome",미소:"smile",질문:"surprise",추천:"smile",금액:"listen",카드:"listen",완료:"thanks",작별:"thanks"};
let seq=-1,active,transition,paid=false,warm=false,museEnd=0;
let receiptTimer;
const request=path=>fetch(port+path,{cache:"no-store",signal:AbortSignal.timeout(5000)});
const signal=path=>request(path).catch(()=>{});
function below(key){
  for(const item of el("below").children)item.hidden=item.id!==key;
}
function offer(index,label,order){
  const m=menu[index];
  el("product").src=m.image;
  el("product").alt=order?.title||m.name;
  el("detail").textContent=label;
  el("name").textContent=order?.title||m.name;
  el("note").textContent=m.note;
  el("price").textContent=order?.total||m.price;
  below("offer");
}
function showCheck(items){
  const money=n=>n.toLocaleString("ko-KR")+"원";
  const rows=el("checkItems");
  el("checkOrder").classList.toggle("multi",items.length>1);
  rows.replaceChildren();
  for(const item of items){
    const row=document.createElement("div"),photo=new Image(),label=document.createElement("div");
    const title=document.createElement("b");
    const unit=document.createElement("small"),amount=document.createElement("b");
    row.className="checkRow";
    photo.src=menu[item.index].image;
    photo.alt=item.name;
    title.textContent=item.name+(item.index===9?"":` · ${item.temp}`);
    unit.textContent=`${money(item.unit)} × ${item.qty}${item.index===9?"개":"잔"}`;
    amount.textContent=money(item.amount);
    label.append(title,unit);
    row.append(photo,label,amount);
    rows.append(row);
  }
  rows.scrollTop=0;
  el("sum").textContent=money(items.reduce((sum,i)=>sum+i.amount,0));
  el("checkOrder").hidden=false;
}
function paint(e){
  clearTimeout(transition);
  clearTimeout(receiptTimer);
  if(e.device==="queue"){
    el("bubble").textContent=e.words;
    return;
  }
  const face=["arrival","next"].includes(e.device)?"welcome":signals[e.scene]||"listen";
  el("checkOrder").hidden=true;
  el("cancelOrder").hidden=["취소","완료"].includes(e.scene);
  el("board").hidden=true;
  el("shop").dataset.face=face;
  el("bubble").textContent=e.words;
  el("bubble").style.fontSize=e.words.length>38?".85em":e.words.length>24?"1.04em":"";
  el("bubble").style.wordBreak="keep-all";
  el("product").removeAttribute("src");
  const paymentPhoto=el("payProduct");
  paymentPhoto.hidden=true;
  paymentPhoto.removeAttribute("src");
  paid=e.card||e.scene==="카드";
  if(e.scene==="확인"){
    below("sign");
    showCheck(e.items);
  }else if(paid){
    if(Number.isInteger(e.index)&&menu[e.index]){
      paymentPhoto.src=menu[e.index].image;
      paymentPhoto.alt=menu[e.index].name;
      paymentPhoto.hidden=false;
    }
    below("pay");
  }
  else if(e.scene==="메뉴판"){below("sign");el("board").hidden=false}
  else if(e.scene==="완료"||e.scene==="취소"){
    el("item").textContent="카드 결제";
    el("subtotal").textContent="";
    el("total").textContent="완료";
    below(e.scene==="완료"?"bill":"sign");
    receiptTimer=setTimeout(()=>{
      below("sign");
      el("board").hidden=true;
      el("shop").dataset.face="listen";
      el("head").style.animation="none";
      el("bubble").style.fontSize="";
      el("bubble").textContent="삐쭉이 카페";
      el("cancelOrder").hidden=false;
      request(`/idle/${e.id}`).then(()=>window.dispatchEvent(new Event("cafe-idle"))).catch(()=>{});
    },e.scene==="완료"?5000:2500);
  }else if(e.scene==="금액"||e.scene==="추천"){
    if(Number.isInteger(e.index)&&menu[e.index])offer(e.index,"메뉴 안내");
    else el("board").hidden=false;
  }else below("sign");
  el("head").style.animation="none";
  void el("head").offsetWidth;
  el("head").style.animation=face==="welcome"?"bow 1s ease-in-out":face==="thanks"?"nod .65s":"none";
  if(face!=="thanks")transition=setTimeout(()=>el("shop").dataset.face="listen",1450);
}
async function render(e){
  try{
    if(e.visual){paint(e);return}
    if(e.scene==="생각"){
      clearTimeout(transition);
      el("shop").dataset.face="think";
      el("bubble").textContent="…";
      return;
    }
    if(e.scene==="뮤즈"){
      const raw=Uint8Array.from(atob(e.voice),c=>c.charCodeAt(0));
      const pcm=new Int16Array(raw.buffer);
      const chunk=ctx.createBuffer(1,pcm.length,24000);
      const dst=chunk.getChannelData(0);
      for(let i=0;i<pcm.length;i++)dst[i]=pcm[i]/32768;
      const src=ctx.createBufferSource();
      src.buffer=chunk;
      src.connect(ctx.destination);
      if(e.first){
        museEnd=ctx.currentTime+.15;
        el("shop").dataset.face="listen";
        el("bubble").textContent="Meta AI";
        signal(`/start/${e.id}`);
      }
      museEnd=Math.max(ctx.currentTime,museEnd);
      src.start(museEnd);
      museEnd+=chunk.duration;
      signal(`/end/${e.id}`);
      return;
    }
    if(e.scene==="복귀"){
      setTimeout(()=>{
        el("shop").dataset.face="listen";
        el("bubble").textContent="삐쭉이 카페";
        signal(`/end/${e.id}`);
      },Math.max(0,(museEnd-ctx.currentTime)*1000));
      return;
    }
    const samples=Uint8Array.from(atob(e.voice),c=>c.charCodeAt(0));
    const buffer=await ctx.decodeAudioData(samples.buffer);
    paint(e);
    if(ctx.state==="running"){
      active=ctx.createBufferSource();
      active.buffer=buffer;
      active.connect(ctx.destination);
      active.onended=()=>signal(`/end/${e.id}`);
      active.start();
    }else{
      active=new Audio("data:audio/wav;base64,"+e.voice);
      active.onended=()=>signal(`/end/${e.id}`);
      await active.play();
    }
    signal(`/start/${e.id}`);
  }catch(error){signal(`/fail/${e.id}`)}
}
async function poll(){
  if(document.hidden){seq=-1;setTimeout(poll,400);return}
  try{
    const result=await (await request(`/next/${seq}?ctx=${ctx.state}`)).json();
    if(result.id!==seq&&result.scene&&!document.hidden)await render(result);
    seq=result.id;
    poll();
  }catch{seq=-1;setTimeout(poll,400)}
}
document.addEventListener("pointerup",async event=>{
  if(!document.fullscreenElement)document.documentElement.requestFullscreen().catch(()=>{});
  if(paid&&!event.target.closest("button,#board"))signal("/tap");
  await ctx.resume();
  if(!warm){
    warm=true;
    const keep=ctx.createBufferSource();
    keep.buffer=ctx.createBuffer(1,4096,ctx.sampleRate);
    keep.loop=true;
    keep.connect(ctx.destination);
    keep.start();
  }
});
el("mic").hidden=true;
el("cancelOrder").onclick=async()=>{
  const button=el("cancelOrder");
  button.disabled=true;
  try{await request("/cancel")}finally{button.disabled=false}
};
el("next").hidden=true;
el("openMenu").onclick=()=>el("board").hidden=false;
el("close").onclick=()=>el("board").hidden=true;
for(const [i,m] of menu.entries()){
  const button=document.createElement("button"),image=new Image(),span=document.createElement("span"),price=document.createElement("small");
  image.src=m.image;
  image.alt="";
  span.textContent=m.name;price.textContent=m.price+(i<6?" · 따뜻한 / 아이스":i<9?" · 아이스만":"");
  span.append(price);button.append(image,span);
  button.onclick=()=>{el("board").hidden=true;offer(i,"메뉴 소개")};
  el("grid").append(button);
}
el("shop").dataset.face="listen";
el("bubble").textContent="삐쭉이 카페";
poll();
