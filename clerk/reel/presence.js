// No camera pixels or biometric descriptors leave this page.
const report=label=>fetch(`http://127.0.0.1:${panelPort}/camera/`+label).catch(()=>{});
const nearRatio=.16;
let visible=false,second=null,notified=false,queued=false;
let armed=true,awaySince=null,lastSample=-Infinity,near=false;
let pending=null,busy=false;
window.addEventListener("cafe-idle",()=>{
  pending=queued&&near?"nextguest":null;
  if(near)armed=false;
  notified=queued=false;
  second=null;
});
document.addEventListener("visibilitychange",()=>{awaySince=null;pending=null});
async function presence(widths,now){
  const size=Math.max(0,...widths);
  if(now-lastSample>1200)awaySince=null;
  lastSample=now;
  near=size>=nearRatio;
  if(!near){
    awaySince??=now;
    if(now-awaySince>=5000)armed=true;
    pending=null;
    if(!size)queued=false;
  }else{
    if(awaySince!==null&&now-awaySince>=5000)armed=true;
    awaySince=null;
    if(armed){
      armed=false;
      pending="arrival";
      report(`near-${Math.round(size*1000)}permille`);
    }
  }
  visible=size>0;
  if(widths.length<2){
    second=null;
    if(pending==="queue")pending=null;
    if(!document.getElementById("bill").hidden && visible)queued=notified||queued;
    else queued=false;
  }else{
    second??=now;
    if(now-second>=2000){
      queued=true;
      if(near&&!notified&&!pending)pending="queue";
    }
  }
  if(!pending||busy||seq<0)return;
  busy=true;
  const name=pending;
  try{
    const response=await (await request("/"+name)).json();
    if(response.accepted&&name==="queue")notified=true;
    if(pending===name && (response.accepted || (name!=="queue"&&response.engaged)))pending=null;
  }catch{ /* retry while still visible */ }
  finally{busy=false}
}
async function watch(){
  const video=document.createElement("video");
  video.muted=true;video.playsInline=true;
  const stream=await navigator.mediaDevices.getUserMedia({
    audio:false,video:{facingMode:{ideal:"user"},width:{ideal:320},height:{ideal:240},frameRate:{ideal:10}}
  });
  const stop=()=>stream.getTracks().forEach(track=>track.stop());
  window.addEventListener("pagehide",stop,{once:true});
  try{
    video.srcObject=stream;
    await video.play();
    report(`open-${video.videoWidth}x${video.videoHeight}`);
    const {FilesetResolver,FaceDetector}=await import("./vision/vision_bundle.mjs");
    const files=await FilesetResolver.forVisionTasks(new URL("./vision/wasm",location.href).href);
    const detector=await FaceDetector.createFromOptions(files,{
      baseOptions:{modelAssetPath:new URL("./vision/face.tflite",location.href).href,delegate:"CPU"},
      runningMode:"VIDEO",minDetectionConfidence:.68
    });
    let first=true;
    async function scan(){
      if(!stream.active)return;
      if(!document.hidden && video.readyState>=2){
        const t=performance.now();
        const result=detector.detectForVideo(video,t);
        if(first){
          report(`ready-${Math.round(performance.now()-t)}ms`);
          first=false;
        }
        presence(result.detections.map(face=>face.boundingBox.width/video.videoWidth),t);
      }
      setTimeout(()=>scan().catch(error=>{stop();report("scan-"+error.name)}),200);
    }
    await scan();
  }catch(error){stop();throw error}
}
if(new URLSearchParams(location.search).has("live")){
  watch().catch(error=>report("error-"+error.name));
}
