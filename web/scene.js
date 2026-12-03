import { createRenderer } from './parallax.js';

export async function scenePlayer(canvas, root, card, {desktop=false,onState=()=>{}}={}) {
  const draw=await createRenderer(canvas,root,card);
  const media=matchMedia('(prefers-reduced-motion: reduce)');
  const target={x:0,y:0},pose={x:0,y:0};
  const state={strength:.4,focus:null,soft:false,original:false,paused:false};
  let input=desktop?'desktop':'auto',last=0,elapsed=0,frame=0,dragging=null,disposed=false,returnTimer=0;
  const container=canvas.parentElement;
  const clamp=n=>Math.max(-1,Math.min(1,n));
  function render(){ draw({...state,...pose}); }
  function tick(now) {
    const dt=Math.min((now-(last||now))/1000,.06);
    last=now;
    if (!state.paused && !media.matches) {
      elapsed+=dt;
      if (input==='auto') {
        target.x=Math.sin(elapsed*.55)*.58;
        target.y=Math.sin(elapsed*.34)*.15;
      }
      const mix=1-Math.exp(-dt*7);
      pose.x+=(target.x-pose.x)*mix;
      pose.y+=(target.y-pose.y)*mix;
    }
    if(media.matches) pose.x=pose.y=0;
    render();
    if(!disposed && !document.hidden) frame=requestAnimationFrame(tick);
  }
  function run() {
    cancelAnimationFrame(frame);last=0;
    if(!disposed && !document.hidden) frame=requestAnimationFrame(tick);
  }
  function aim(x,y,source='pointer') { clearTimeout(returnTimer);input=source; target.x=clamp(x);target.y=clamp(y); }
  function move(event) {
    if(desktop || event.pointerType==='touch'&&!dragging) return;
    const b=container.getBoundingClientRect();
    if(event.pointerType==='touch') aim(-(event.clientX-dragging.x)/(b.width*.35),-(event.clientY-dragging.y)/(b.height*.4));
    else aim((event.clientX-b.left)/b.width*2-1,(event.clientY-b.top)/b.height*2-1);
  }
  function down(event) {
    if(event.pointerType==='touch') {dragging={x:event.clientX,y:event.clientY};container.setPointerCapture(event.pointerId);}
  }
  function release() {
    dragging=null;
    if(!desktop) {
      aim(0,0,'rest');
      returnTimer=setTimeout(()=>{input='auto';elapsed=0;},900);
    }
  }
  const handlers=[['pointermove',move],['pointerdown',down],['pointerleave',release],['pointerup',release],['pointercancel',release]];
  for(const [name,fn] of handlers)container.addEventListener(name,fn);
  document.addEventListener('visibilitychange',run);
  const resize=new ResizeObserver(render);resize.observe(container);
  canvas.addEventListener('webglcontextlost',()=>{disposed=true;cancelAnimationFrame(frame);canvas.hidden=true;onState('lost');});
  if(desktop) window.wallpaperPointer=(x,y)=>aim(x,y,'desktop');
  media.addEventListener('change',render);
  canvas.hidden=false;run();
  return {state,aim,pose,update(next){Object.assign(state,next);render();},destroy(){
    disposed=true;clearTimeout(returnTimer);cancelAnimationFrame(frame);resize.disconnect();
    document.removeEventListener('visibilitychange',run);
    media.removeEventListener('change',render);
    for(const [name,fn]of handlers)container.removeEventListener(name,fn);
  }};
}
