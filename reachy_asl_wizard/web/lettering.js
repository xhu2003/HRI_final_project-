'use strict';
/* Hand-drawn display capitals in the spirit of a chrome ligature wordmark:
   heavy flared stems, hairline arms and long looping swashes. Only the letters
   the game needs are drawn (the nine words plus "LOST MAGIC" and "ALL HOME").
   Units: cap height 100, y grows downward. */
const Lettering=(()=>{
 const HAIR=2.1,STEM=10.5;
 const cubic=(a,b,c,d,t)=>{const u=1-t;return u*u*u*a+3*u*u*t*b+3*u*t*t*c+t*t*t*d;};
 /* Variable-width stroke along a chain of cubics. pts = [x0,y0, c1x,c1y,c2x,c2y,x,y, ...];
    widths are spread evenly along the whole length and smoothly interpolated. */
 function stroke(pts,widths){
  const samples=[];
  for(let i=0;i+7<pts.length;i+=6){
   const [x0,y0,x1,y1,x2,y2,x3,y3]=pts.slice(i,i+8);
   for(let k=(i?1:0);k<=40;k++){const t=k/40;samples.push([cubic(x0,x1,x2,x3,t),cubic(y0,y1,y2,y3,t)]);}
  }
  const dist=[0];for(let i=1;i<samples.length;i++)dist.push(dist[i-1]+Math.hypot(samples[i][0]-samples[i-1][0],samples[i][1]-samples[i-1][1]));
  const total=dist[dist.length-1]||1,left=[],right=[];
  samples.forEach((p,i)=>{
   const a=samples[Math.max(0,i-1)],b=samples[Math.min(samples.length-1,i+1)];
   let dx=b[0]-a[0],dy=b[1]-a[1];const len=Math.hypot(dx,dy)||1;dx/=len;dy/=len;
   const f=dist[i]/total*(widths.length-1),j=Math.min(widths.length-2,Math.floor(f)),s=f-j,ease=s*s*(3-2*s);
   const w=(widths[j]+(widths[j+1]-widths[j])*ease)/2;
   left.push([p[0]-dy*w,p[1]+dx*w]);right.push([p[0]+dy*w,p[1]-dx*w]);
  });
  const ring=left.concat(right.reverse());
  return 'M'+ring.map(p=>p[0].toFixed(2)+' '+p[1].toFixed(2)).join('L')+'Z';
 }
 const line=(x0,y0,x1,y1,widths)=>stroke([x0,y0,x0+(x1-x0)/3,y0+(y1-y0)/3,x0+(x1-x0)*2/3,y0+(y1-y0)*2/3,x1,y1],widths);
 const serif=(x,y,reach=11)=>line(x-reach,y,x+reach,y,[.2,HAIR,3.4,HAIR,.2]);
 const stem=(x,w=STEM,top=true,bottom=true)=>[line(x,0,x,100,[w*1.28,w*.94,w*.88,w*.94,w*1.28]),top?serif(x,1.2):'',bottom?serif(x,98.8):''].join(' ');
 /* Contrasted oval: heavy sides, hairline crown and foot, slightly tilted stress. */
 function oval(cx,cy,rx,ry,w){
  const outer=[],inner=[],tilt=-.16;
  for(let i=0;i<=160;i++){
   const a=i/160*Math.PI*2,c=Math.cos(a),s=Math.sin(a);
   const thick=HAIR+(w-HAIR)*Math.pow(Math.abs(Math.cos(a+tilt)),2.2);
   outer.push([cx+c*rx,cy+s*ry]);inner.push([cx+c*(rx-thick),cy+s*(ry-Math.max(HAIR,thick*.22))]);
  }
  const path=ring=>'M'+ring.map(p=>p[0].toFixed(2)+' '+p[1].toFixed(2)).join('L')+'Z';
  return path(outer)+path(inner.reverse());
 }
 const G={
  A:{w:80,d:()=>[
   stroke([6,99, 18,70,30,32,41,0],[HAIR,HAIR,HAIR+.4]),
   stroke([39,0, 50,28,62,68,72,99],[2.4,8,11,12.6]),serif(72,98.8,12),serif(7,98.8,9),
   stroke([60,65, 40,64,16,63,4,73, -10,86,2,94,12,86, 21,79,24,70,25,58],[2.6,2.2,2,3.2,1.4,.3])]},
  C:{w:76,d:()=>[
   stroke([70,19, 63,4,53,-.5,42,0, 18,1,5,24,5,50, 5,78,19,101,43,101, 57,101,68,93,74,79],[1,2.4,5,12,12.5,6,2.2,2.4,.6]),
   line(70,3,70.5,24,[.4,2.2,.4])]},
  E:{w:62,d:()=>[
   stroke([55,17, 52,4,42,-.5,31,.8, 13,3,8,15,10,26, 12,41,25,49,39,49],[.8,2.4,5,10.5,9,3,2]),
   stroke([39,49, 52,49,53,38,44,38.5, 35,39,27,45,19,51, 8,60,3,70,6,81, 9,94,22,101.5,35,101, 47,100.5,56,93,60,81],[2,1.6,1.8,2.2,4,10,11.5,5,2,2.2,.5]),
   `M55 11a3.4 3.4 0 1 0 .1 0Z`]},
  G:{w:82,d:()=>[
   stroke([70,19, 63,4,53,-.5,42,0, 18,1,5,24,5,50, 5,78,19,101,43,101, 55,101,66,96,72,88],[1,2.4,5,12,12.5,6,2.2,2.6,3]),
   line(70,3,70.5,24,[.4,2.2,.4]),
   line(72,57,72,97,[11.5,9,10]),serif(72,58,13),
   stroke([72,96, 73,108,66,117,52,115],[5,2.4,1.4,.3])]},
  H:{w:82,d:()=>[
   stem(17),stem(65),
   stroke([-9,73, -7,60,3,55,17,53, 34,50.5,50,52,65,49, 80,45.5,91,35,89,24, 87.5,17,78,18,79,25],[.3,1.8,2.4,2.4,2.4,1.8,.4])]},
  I:{w:28,d:()=>[stem(14,11.5)]},
  L:{w:62,d:()=>[
   stem(17,11,true,false),
   stroke([6,98.6, 24,98.6,42,98.6,52,97, 59,95.6,61,88,61,79],[.4,3.4,3,3,2.4,.4]),
   stroke([17,2, 8,-8,-8,-6,-7,6, -6,16,6,17,8,9],[2,2,1.8,1.4,.3])]},
  M:{w:108,d:()=>[
   stroke([19,1, 17,34,13,66,11,99],[2.4,2.3,2.4]),
   stroke([18,0, 30,26,42,52,55,79],[5,11.5,12.5,5]),
   stroke([55,79, 66,52,77,26,89,0],[3,2.2,2.2]),
   stroke([88,0, 90,34,93,66,95,99],[8,10,10.5,13]),
   serif(95,98.8,12),serif(18,1.2,9),serif(89,1.2,10),
   stroke([11,98, 9,112,-5,117,-11,108, -16,99,-6,92,-1,99],[2.6,2.4,2,1.6,.3])]},
  O:{w:90,d:()=>[oval(45,50,42,51,13)]},
  R:{w:76,d:()=>[
   stem(17),
   stroke([7,2.2, 24,0,38,-.4,48,3, 63,8,66,20,64,29, 61,45,44,53,19,52],[.6,2.4,3,9.5,11,4,2.2]),
   stroke([31,52, 45,57,51,76,61,90, 70,102,82,105,95,88],[2.4,6,12,10,4,.3])]},
  S:{w:68,d:()=>[
   stroke([57,18, 53,5,43,-.5,32,.8, 18,2.5,10,12,11,23, 12,37,27,43,37,49, 51,57,63,65,61,79, 59,94,45,101.5,31,101, 18,100.5,9,93,7,80],[.8,2.4,6,4,12,12.5,5,2.4,.8]),
   line(57.5,3,58,24,[.4,2.2,.4]),line(7.5,74,7,98,[.4,2.2,.4])]},
  T:{w:74,d:()=>[
   stroke([-6,17, -3,5,9,1.5,22,3, 37,4.6,52,5.5,63,3, 72,1,78,-5,76,-12],[.4,3.2,3.4,3.2,3,2,.3]),
   line(4,4,3,25,[2.4,1.8,.3]),
   line(37,4,37,100,[13,10,9.6,10,13.4]),serif(37,98.8,13)]},
 };
 const GAP=7,SPACE=34;
 /* Where each letter's body is centred, ignoring its swashes: progress markers sit under this point. */
 const CENTRE={A:40,C:40,E:34,G:42,H:41,I:14,L:36,M:53,O:45,R:39,S:36,T:37},MARK_Y=141;
 const STAR='M0-10C1.4-3 3-1.4 10 0 3 1.4 1.4 3 0 10-1.4 3-3 1.4-10 0-3-1.4-1.4-3 0-10Z';
 function marker(g,state){
  const [kind]=state.split(' ');
  const inner=kind==='done'?`<circle r="19"/><path class="star" d="${STAR}"/>`
   :kind==='current'?`<circle class="glow" r="23"/><circle r="20"/><text text-anchor="middle" dominant-baseline="central" y="1">${g.ch}</text>`
   :'<circle r="19"/><circle class="dot" r="1.8"/>';
  return `<g class="slot ${state}" data-letter="${g.i}" transform="translate(${g.x+CENTRE[g.ch]} ${MARK_Y})"><g class="pop">${inner}</g></g>`;
 }
 /* Letters whose swashes should tuck into their neighbour. */
 const KERN={LO:-9,OS:-3,ST:-4,TS:-2,MA:-4,AG:-3,AT:-9,LA:-5,AL:-3,LT:-9,TA:-10,TH:-2,HA:-3,AM:-3,ER:-2,RT:-6,TE:-3,EA:-2,RS:-2,LE:-1,AR:-3};
 const supports=text=>[...text].every(ch=>ch===' '||G[ch]);
 function layout(text){
  let x=0;const glyphs=[];
  [...text].forEach((ch,i)=>{
   if(ch===' '){x+=SPACE;return;}
   glyphs.push({ch,x,i});x+=G[ch].w+GAP+(KERN[ch+(text[i+1]||'')]||0);
  });
  return {glyphs,width:Math.max(1,x-GAP)};
 }
 /* With progress markers, every letter gets an equal column, centred on its body,
    so the letters and the markers under them are evenly spaced. */
 const PITCH=94,SWASH=24;
 function columns(text,pitch){
  const glyphs=[...text].map((ch,i)=>({ch,i,x:i*pitch-CENTRE[ch]}));
  return {glyphs,left:-pitch/2-SWASH,width:text.length*pitch+SWASH*2};
 }
 const cache={};
 const glyphPath=ch=>cache[ch]||(cache[ch]=G[ch].d().join(' '));
 /* states: optional array of class names, one per character of text.
    slots: also draw a progress marker (done, current or todo) under every letter.
    evenly: equal columns without markers, `pitch` units wide, for content placed under each letter. */
 function svg(text,{states=[],label=text,cls='',slots=false,evenly=false,pitch=PITCH}={}){
  const even=slots||evenly,natural=even?null:layout(text);
  const {glyphs,left,width}=even?columns(text,pitch):{glyphs:natural.glyphs,left:-20,width:natural.width+40};
  const body=glyphs.map(g=>`<g class="gl ${states[g.i]||''}" transform="translate(${g.x} 0)"><path d="${glyphPath(g.ch)}"/></g>`).join('');
  const marks=slots?glyphs.map(g=>marker(g,states[g.i]||'todo')).join(''):'';
  return `<svg class="lettering ${cls}" viewBox="${left} -18 ${width} ${slots?188:140}" role="img" aria-label="${label}">${body}${marks}</svg>`;
 }
 const defs=`<svg width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false"><defs>
  <linearGradient id="chrome-fill" gradientUnits="userSpaceOnUse" x1="0" y1="-6" x2="0" y2="108">
   <stop offset="0" stop-color="#f6f8fa"/><stop offset=".22" stop-color="#c3c9cf"/><stop offset=".40" stop-color="#e9edf0"/><stop offset=".52" stop-color="#5e656d"/><stop offset=".60" stop-color="#aab1b8"/><stop offset=".76" stop-color="#ffffff"/><stop offset=".90" stop-color="#8d949c"/><stop offset="1" stop-color="#d9dde1"/>
  </linearGradient>
  <radialGradient id="slot-chrome" cx=".35" cy=".28" r=".78"><stop offset="0" stop-color="#ffffff"/><stop offset=".36" stop-color="#dde2e7"/><stop offset=".76" stop-color="#8a919a"/><stop offset="1" stop-color="#4d535b"/></radialGradient>
  <filter id="chrome-bevel" x="-30%" y="-30%" width="160%" height="160%" color-interpolation-filters="sRGB">
   <feGaussianBlur in="SourceAlpha" stdDeviation="1.7" result="height"/>
   <feSpecularLighting in="height" surfaceScale="4.5" specularConstant="1.15" specularExponent="22" lighting-color="#ffffff" result="spec"><feDistantLight azimuth="232" elevation="34"/></feSpecularLighting>
   <feComposite in="spec" in2="SourceAlpha" operator="in" result="gloss"/>
   <feSpecularLighting in="height" surfaceScale="4.5" specularConstant=".7" specularExponent="12" lighting-color="#b9c4ff" result="spec2"><feDistantLight azimuth="40" elevation="22"/></feSpecularLighting>
   <feComposite in="spec2" in2="SourceAlpha" operator="in" result="rim"/>
   <feComposite in="SourceGraphic" in2="gloss" operator="arithmetic" k2=".92" k3="1" result="lit"/>
   <feComposite in="lit" in2="rim" operator="arithmetic" k2="1" k3=".55" result="lit2"/>
   <feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="3" result="noise"/>
   <feColorMatrix in="noise" type="saturate" values="0" result="grey"/>
   <feComposite in="grey" in2="SourceAlpha" operator="in" result="grain"/>
   <feBlend in="grain" in2="lit2" mode="soft-light" result="textured"/>
   <feComposite in="textured" in2="SourceAlpha" operator="in"/>
  </filter></defs></svg>`;
 return {svg,supports,defs};
})();
