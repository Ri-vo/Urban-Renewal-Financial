// Curve-shaped dye injection with lightweight advection/diffusion (not a pressure solver).
type Segment = { ax: number; ay: number; bx: number; by: number; width: number };
type Engine = { canvas: HTMLCanvasElement; step: (s: Segment | null, dt: number, t: number) => void; clear: () => void; dispose: () => void };
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const vertex = 'attribute vec2 a; void main(){gl_Position=vec4(a,0.,1.);}';
const fragment = `precision mediump float;
uniform sampler2D field;
uniform vec2 size;
uniform vec4 line;
uniform float radius, dt, time, display;
void main(){
  vec2 p=gl_FragCoord.xy, uv=p/size;
  if(display>0.5){float d=texture2D(field,uv).r;gl_FragColor=vec4(.65,.40,.24,1.-exp(-1.05*d));return;}
  // Divergence-free, slowly evolving cross currents carry the dye itself.
  vec2 flow=vec2(sin(p.y*.23+time*.003)+.45*sin(p.y*.59-time*.002),sin(p.x*.20-time*.003)-.45*sin(p.x*.53+time*.002));
  vec2 q=(p-flow*dt*.42)/size, dx=vec2(1.,0.)/size,dy=vec2(0.,1.)/size;
  float center=texture2D(field,q).r;
  float around=(texture2D(field,q+dx).r+texture2D(field,q-dx).r+texture2D(field,q+dy).r+texture2D(field,q-dy).r)*.25;
  float d=max(0.,mix(center,around,min(.34,.15*dt))*exp(-.035*dt)-.002*dt);
  if(radius>0.){
    vec2 ab=line.zw-line.xy;
    float h=clamp(dot(p-line.xy,ab)/max(dot(ab,ab),.001),0.,1.);
    float r=radius*(.65+.35*sin(h*3.14159));
    float n=.84+.16*sin(p.x*1.7+p.y*.83+sin(p.y*.92));
    float z=length(p-line.xy-ab*h)/max(.6,r*n);
    float ink=.58*exp(-z*z*2.1)*n;
    d=max(d,ink);
  }
  gl_FragColor=vec4(d,0.,0.,1.);
}`;
function gpu(w: number, h: number): Engine | null {
  const canvas = document.createElement('canvas'); canvas.width=w; canvas.height=h;
  const gl=canvas.getContext('webgl',{alpha:true,premultipliedAlpha:false,antialias:false,powerPreference:'low-power'});
  if(!gl) return null;
  const shaders: WebGLShader[]=[]; const textures: WebGLTexture[]=[]; const targets: WebGLFramebuffer[]=[];
  const program=gl.createProgram(), buffer=gl.createBuffer();
  const dispose=()=>{shaders.forEach(s=>gl.deleteShader(s));textures.forEach(t=>gl.deleteTexture(t));targets.forEach(f=>gl.deleteFramebuffer(f));gl.deleteProgram(program);gl.deleteBuffer(buffer);};
  try {
    if(!program||!buffer) throw Error('ink resources');
    for(const [type,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]] as const){
      const s=gl.createShader(type);if(!s) throw Error('ink shader');shaders.push(s);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s)||'ink shader');gl.attachShader(program,s);
    }
    gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error('ink link');gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW);
    const a=gl.getAttribLocation(program,'a');gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);
    for(let i=0;i<2;i++){
      const t=gl.createTexture(),f=gl.createFramebuffer();if(t)textures.push(t);if(f)targets.push(f);if(!t||!f)throw Error('ink field');
      gl.bindTexture(gl.TEXTURE_2D,t);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
      gl.bindFramebuffer(gl.FRAMEBUFFER,f);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,t,0);if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error('ink framebuffer');
    }
    const loc=(name:string)=>gl.getUniformLocation(program,name);
    const line=loc('line'),radius=loc('radius'),dt=loc('dt'),time=loc('time'),display=loc('display');
    gl.uniform2f(loc('size'),w,h);gl.uniform1i(loc('field'),0);gl.viewport(0,0,w,h);let read=0;
    const clear=()=>{gl.clearColor(0,0,0,0);for(const f of [...targets,null]){gl.bindFramebuffer(gl.FRAMEBUFFER,f);gl.clear(gl.COLOR_BUFFER_BIT);}};
    clear();
    return {canvas,clear,dispose,step(s,delta,t){
      gl.uniform1f(dt,delta);gl.uniform1f(time,t%10000);gl.uniform1f(radius,s?s.width/2:0);if(s)gl.uniform4f(line,s.ax,h-s.ay,s.bx,h-s.by);
      gl.uniform1f(display,0);gl.bindFramebuffer(gl.FRAMEBUFFER,targets[1-read]);gl.bindTexture(gl.TEXTURE_2D,textures[read]);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);read=1-read;
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.bindTexture(gl.TEXTURE_2D,textures[read]);gl.uniform1f(display,1);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
    }};
  } catch {dispose();return null;}
}
function cpu(w:number,h:number):Engine|null{
  const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;const ctx=canvas.getContext('2d');if(!ctx)return null;
  let read=new Float32Array(w*h),write=new Float32Array(w*h);const image=ctx.createImageData(w,h), data=image.data;
  const sample=(x:number,y:number)=>{x=clamp(x,0,w-1);y=clamp(y,0,h-1);const ix=Math.floor(x),iy=Math.floor(y),j=Math.min(w-1,ix+1),k=Math.min(h-1,iy+1),u=x-ix,v=y-iy;return (read[iy*w+ix]*(1-u)+read[iy*w+j]*u)*(1-v)+(read[k*w+ix]*(1-u)+read[k*w+j]*u)*v;};
  const clear=()=>{read.fill(0);write.fill(0);ctx.clearRect(0,0,w,h);};
  return {canvas,clear,dispose:clear,step(s,dt,time){
    time%=10000;const decay=Math.exp(-.035*dt),diff=Math.min(.34,.15*dt);
    const vx=new Float32Array(h),vy=new Float32Array(w);
    for(let y=0;y<h;y++)vx[y]=(Math.sin((h-y-.5)*.23+time*.003)+.45*Math.sin((h-y-.5)*.59-time*.002))*dt*.42;
    for(let x=0;x<w;x++)vy[x]=-(Math.sin((x+.5)*.20-time*.003)-.45*Math.sin((x+.5)*.53+time*.002))*dt*.42;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const i=y*w+x,qx=x-vx[y],qy=y-vy[x],c=sample(qx,qy),around=(sample(qx+1,qy)+sample(qx-1,qy)+sample(qx,qy+1)+sample(qx,qy-1))*.25;
      write[i]=Math.max(0,(c+(around-c)*diff)*decay-.002*dt);
    }
    if(s){const dx=s.bx-s.ax,dy=s.by-s.ay,r=s.width/2,den=Math.max(.001,dx*dx+dy*dy);
      for(let y=Math.max(0,Math.floor(Math.min(s.ay,s.by)-r*2));y<Math.min(h,Math.ceil(Math.max(s.ay,s.by)+r*2));y++)for(let x=Math.max(0,Math.floor(Math.min(s.ax,s.bx)-r*2));x<Math.min(w,Math.ceil(Math.max(s.ax,s.bx)+r*2));x++){
        const px=x+.5,py=y+.5,u=clamp(((px-s.ax)*dx+(py-s.ay)*dy)/den,0,1),n=.84+.16*Math.sin(px*1.7+(h-py)*.83+Math.sin((h-py)*.92)),rr=Math.max(.6,r*(.65+.35*Math.sin(u*Math.PI))*n),z=Math.hypot(px-s.ax-dx*u,py-s.ay-dy*u)/rr;
        const i=y*w+x;write[i]=Math.max(write[i],.58*Math.exp(-z*z*2.1)*n);
      }
    }
    for(let i=0;i<write.length;i++){data[i*4]=166;data[i*4+1]=102;data[i*4+2]=61;data[i*4+3]=255*(1-Math.exp(-1.05*write[i]));}
    ctx.putImageData(image,0,0);[read,write]=[write,read];
  }};
}
export function attachHomeWash(host:HTMLDivElement){
  const workspace=host.parentElement;if(!workspace)return;
  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  let engine:Engine|null=null,bounds=host.getBoundingClientRect(),scale=1,software=false,frame=0,timer=0,previous=0,lastInk=-Infinity,width=14;
  type Point={x:number;y:number;t:number};let last:Point|null=null,pending:Point|null=null;
  const reset=()=>{cancelAnimationFrame(frame);clearTimeout(timer);frame=timer=previous=0;last=pending=null;lastInk=-Infinity;width=14;host.style.opacity="0";engine?.clear();};
  const resize=()=>{
    reset();engine?.dispose();bounds=host.getBoundingClientRect();
    scale=Math.min(.65,640/Math.max(1,bounds.width),400/Math.max(1,bounds.height));
    engine=software?null:gpu(Math.max(1,Math.round(bounds.width*scale)),Math.max(1,Math.round(bounds.height*scale)));
    if(!engine){software=true;scale=Math.min(.35,300/Math.max(1,bounds.width),180/Math.max(1,bounds.height));engine=cpu(Math.max(1,Math.round(bounds.width*scale)),Math.max(1,Math.round(bounds.height*scale)));}
    host.replaceChildren();if(engine){const canvas=engine.canvas;canvas.style.cssText='display:block;width:100%;height:100%;pointer-events:none';host.append(canvas);canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();if(engine?.canvas===canvas){software=true;resize();}},{once:true});}
  };
  function draw(now:number){
    if(!engine)return;
    const dt=motion.matches?0:clamp((now-(previous||now-16.7))/16.7,.5,3);previous=now;
    let segment:Segment|null=null;
    if(pending){const p=pending;pending=null;if(last){const distance=Math.hypot(p.x-last.x,p.y-last.y),elapsed=p.t-last.t;if(distance>=2&&distance<=180&&elapsed<=180){width=width*.65+clamp(20-distance/Math.max(8,elapsed)*7,6,20)*.35;segment={ax:last.x*scale,ay:last.y*scale,bx:p.x*scale,by:p.y*scale,width:width*scale};lastInk=now;last=p;}else if(distance>180||elapsed>180){last=p;width=14;}}else last=p;}
    engine.step(segment,dt,now);host.style.opacity=String(motion.matches?1:clamp((1100-(now-lastInk))/450,0,1));
  }
  function tick(now:number){frame=0;if(software&&previous&&now-previous<30){frame=requestAnimationFrame(tick);return;}draw(now);if(pending||now-lastInk<1100)frame=requestAnimationFrame(tick);else{engine?.clear();previous=0;}}
  const move=(event:PointerEvent)=>{
    if(event.pointerType==='touch'||!(event.target instanceof Element)||event.target.closest('.peak-topbar, dialog, [role="dialog"], [aria-modal="true"]')){reset();return;}
    const x=event.clientX-bounds.left,y=event.clientY-bounds.top;if(x<0||y<0||x>bounds.width||y>bounds.height){reset();return;}
    pending={x,y,t:performance.now()};if(motion.matches){draw(pending.t);clearTimeout(timer);timer=window.setTimeout(reset,1000);}else if(!frame)frame=requestAnimationFrame(tick);
  };
  const leave=()=>{last=pending=null;if(motion.matches)reset();};
  resize();workspace.addEventListener('pointermove',move,true);workspace.addEventListener('pointerleave',leave);window.addEventListener('blur',reset);window.addEventListener('resize',resize);motion.addEventListener('change',reset);
  return ()=>{workspace.removeEventListener('pointermove',move,true);workspace.removeEventListener('pointerleave',leave);window.removeEventListener('blur',reset);window.removeEventListener('resize',resize);motion.removeEventListener('change',reset);reset();engine?.dispose();host.replaceChildren();};
}
