"use strict";
const panelPort=Number(new URLSearchParams(location.search).get("live"));
if(!Number.isInteger(panelPort)||panelPort<1||panelPort>65535)throw Error("live 설정 확인");
if(new URLSearchParams(location.search).has("live")){
  const endpoint=`http://127.0.0.1:${panelPort}`;
  const recommendations=[
    "고소한 아이스 아메리카노\n추천드려요.","네, 부드러운 카페 라테도\n있어요.",
    "달콤한 바닐라 라테도\n잘 어울려요.","우유 거품이 폭신한\n카푸치노예요.",
    "쌉싸름한 말차 라테\n추천드려요.","초코 라테는\n초콜릿 맛이 진해요.",
    "딸기 스무디는\n새콤달콤해요.","시원한 레몬에이드\n한 잔 드릴까요?",
    "복숭아 아이스티는\n향이 참 좋아요.","갓 구운 듯 바삭한\n크루아상이에요."
  ];
  const audioContext=new AudioContext({latencyHint:"interactive"});
  const buffers=new Map();
  const preload=async path=>{
    const response=await fetch(path);
    if(!response.ok)throw new Error("음성 파일 누락");
    const data=await audioContext.decodeAudioData(await response.arrayBuffer());
    buffers.set(path,data);
  };
  const paths=[...new Set(["6.wav",...scenePaths,...Array.from({length:20},(_,i)=>`cafe/${i}.wav`)])];
  const ready=Promise.allSettled(paths.map(preload));
  let warm=false;
  async function enable(){
    await audioContext.resume();
    if(warm)return;
    warm=true;
    const keep=audioContext.createBufferSource();
    keep.buffer=audioContext.createBuffer(1,4096,audioContext.sampleRate);
    keep.loop=true;
    keep.connect(audioContext.destination);
    keep.start();
  }
  document.addEventListener("pointerup",enable);
  document.addEventListener("click",enable);
  id("mic").hidden=true;
  let previous=-1,active,manual;
  const notify=(name,n)=>fetch(`${endpoint}/${name}/${n}`,{cache:"no-store"}).catch(()=>{});
  async function render(e){
    const m=menu[e.index],quantity=e.index===9?"개":"잔";
    const i=({welcome:0,intro:1,recommend:2,check:3,amount:4,card:5,thanks:6,farewell:6,reply:1,retry:1})[e.scene];
    if(i===undefined)return;
    active?.stop();manual?.pause();
    const paint=()=>show(i,true);
    let playing=false;
    const start=()=>{
      if(playing)return;
      playing=true;
      notify("start",e.id);
    };
    let path=scenePaths[i];
    if(e.scene==="farewell")path="6.wav";
    if(i===2||i===4)path=`cafe/${e.index+(i===4?10:0)}.wav`;
    const buffer=buffers.get(path);
    if(!e.voice && e.scene!=="retry" && buffer && audioContext.state==="running"){
      active=audioContext.createBufferSource();
      active.buffer=buffer;
      active.connect(audioContext.destination);
      active.onended=()=>notify("end",e.id);
      active.start();
      start();
    }
    paint();
    if(i===2||i===3||i===4){
      product(e.index,i===4?`주문 확인 · 1${quantity}`:i===3?"온도 확인":"오늘의 추천");
      if(i===2){
        id("bubble").textContent=recommendations[e.index];
      }else if(i===4){
        const amount=({"3,500원":"3천5백","4,500원":"4천5백","5,000원":"5천","5,500원":"5천5백","6,000원":"6천"})[m.price];
        id("bubble").textContent=`${e.index===1?"라테":m.name} 한 ${quantity},\n${amount} 원입니다.`;
      }
    }
    if(i===6){
      if(e.scene==="farewell"){
        id("bubble").textContent="감사합니다!\n좋은 하루 보내세요!";
        id("bill").hidden=true;
        id("sign").hidden=false;
      }
      id("item").textContent=`${m.name} 1${quantity}`;
      id("subtotal").textContent=id("total").textContent=m.price;
    }
    id("bubble").style.fontSize="";
    if(e.scene==="reply"){
      id("bubble").textContent=e.words;
      id("bubble").style.fontSize=e.words.length>36?".91em":e.words.length>24?"1.08em":"";
      const mentioned=identify(e.words);
      if(mentioned>=0)product(mentioned,"메뉴 소개");
      id("shop").dataset.face="smile";
      expressionTimer=setTimeout(()=>{id("shop").dataset.face="listen"},1450);
    }
    if(e.scene==="retry"){
      id("bubble").textContent="한 번 더 말씀해 주세요!";
      notify("fail",e.id);
      return;
    }
    if(playing)return;
    try{
      const buffer=e.voice?await audioContext.decodeAudioData(Uint8Array.from(atob(e.voice),x=>x.charCodeAt(0)).buffer):buffers.get(path);
      if(buffer && audioContext.state==="running"){
        active=audioContext.createBufferSource();
        active.buffer=buffer;
        active.connect(audioContext.destination);
        active.onended=()=>notify("end",e.id);
        active.start();
      }else{
        manual=new Audio(e.voice?"data:audio/wav;base64,"+e.voice:path);
        manual.onended=()=>notify("end",e.id);
        manual.onerror=()=>notify("fail",e.id);
        await manual.play();
      }
      start();
    }catch(error){
      console.warn("점원 음성",error.name);
      notify("fail",e.id);
    }
  }
  async function next(){
    if(document.hidden){previous=-1;setTimeout(next,400);return}
    try{
      const response=await fetch(`${endpoint}/next/${previous}?ctx=${audioContext.state}&ready=${buffers.size}`,{cache:"no-store",signal:AbortSignal.timeout(4200)});
      const e=await response.json();
      if(e.id!==previous && e.scene && !document.hidden)await render(e);
      previous=e.id;
      next();
    }catch{previous=-1;setTimeout(next,350)}
  }
  ready.then(next);
  window.addEventListener("paytap",()=>fetch(endpoint+"/tap"));
  window.addEventListener("arrival",()=>fetch(endpoint+"/arrival"));
}
