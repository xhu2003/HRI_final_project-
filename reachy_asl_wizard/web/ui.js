'use strict';
const student=document.body.dataset.view==='student';
const $=id=>document.getElementById(id);
let state=null, sending=false, stopped=false, lastEvent=null, soundEnabled=false, audio=null;
const phaseText={speaking:'Pip is speaking',thinking:'Pip is thinking',ready:'Ready for a word draw',revealing:'Opening the magic box…',cast:'Ready to cast',paused:'Reading paused',confirm:'Check the proposed letter',lower_hand:'Lower the hand briefly',acknowledging:'Letter recorded',connecting:'Waiting for the camera',watching:'Show one steady sign',retry:'One more try',review:'Round complete',checking:'Casting…'};
function text(id,value){const el=$(id);if(el&&el.textContent!==String(value))el.textContent=value;}
function show(id,visible){if($(id))$(id).hidden=!visible;}
function error(message){text('error',message);show('error',Boolean(message));}
function slots(id,count,total,letters=''){
 const el=$(id),signature=`${count}/${total}/${letters}`;if(el.dataset.signature===signature)return;
 el.dataset.signature=signature;el.replaceChildren();
 for(let i=0;i<total;i++){const slot=document.createElement('span');slot.className='slot'+(i<count?' filled':'');slot.textContent=i<count?(student?'✦':letters[i]):'·';el.append(slot);}
}
function chime(kind){
 if(!soundEnabled||!audio)return;
 const notes=kind==='success'?[523,659,784,1046]:kind==='draw'?[440,659,880,1175]:[740,988];
 notes.forEach((frequency,i)=>{const oscillator=audio.createOscillator(),gain=audio.createGain(),at=audio.currentTime+i*.11;oscillator.type='sine';oscillator.frequency.value=frequency;gain.gain.setValueAtTime(0,at);gain.gain.linearRampToValueAtTime(.08,at+.01);gain.gain.exponentialRampToValueAtTime(.001,at+.22);oscillator.connect(gain);gain.connect(audio.destination);oscillator.start(at);oscillator.stop(at+.24);});
}
function enableSound(){audio=audio||new(window.AudioContext||window.webkitAudioContext)();audio.resume().catch(()=>{});soundEnabled=true;text('sound-toggle','Sound on');$('sound-toggle')?.setAttribute('aria-pressed','true');}
function render(s){
 state=s;text('connection','Connected · shared live round');$('connection').classList.remove('offline');
 if(student){
  const ready=s.state==='ready',revealing=s.phase==='revealing';
  const stage=document.querySelector('.student-stage');stage.classList.toggle('revealing',revealing);
  show('draw',ready||revealing);$('draw').disabled=!ready||sending;$('draw').classList.toggle('open',revealing);
  show('reveal',!ready&&!revealing);text('spell-word',s.word);
  text('student-title',ready?'What magic will you draw?':revealing?'A spell is on its way…':s.state==='retry'?'Let’s try that spell again':s.state==='review'?(s.success?'You brought the magic back!':'Thank you, wizards!'):'Gather your spell letters');
  text('caption',s.caption);slots('student-progress',s.count,s.total);
  const instruction={speaking:'Listen to Pip, then we’ll keep gathering signs.',thinking:'Hold on a moment—Pip is preparing a little guidance.',ready:'Tap the magic box to begin.',revealing:'Listen… your word is arriving.',watching:`Show sign ${s.count+1} of ${s.total}. Hold your hand steady.`,lower_hand:'Letter recorded! Lower your hand, then show the next sign.',acknowledging:'A spark collected. Get ready for the next sign.',cast:'Point your wand, then tap Cast my spell.',confirm:'Hold on a moment while we check your sign.',connecting:'We’re getting Reachy ready. Please wait.',paused:'One moment. Your guide will help.',retry:`${s.error_count===1?'One letter needs':s.error_count+' letters need'} another try. Try the whole word again.`,review:'Review the signs together. Your guide will start the next round.'};
  text('student-instruction',instruction[s.phase]||phaseText[s.phase]);
  show('student-cast',s.phase==='cast');show('student-retry',s.state==='retry');
  if(lastEvent!==null&&s.event_id>lastEvent){const events=s.events.filter(e=>e.id>lastEvent);const event=events.at(-1);if(event){if(['letter','draw','success'].includes(event.name))chime(event.name);stage.classList.remove('ack','celebrate');if(['letter','success'].includes(event.name)){void stage.offsetWidth;stage.classList.add(event.name==='success'?'celebrate':'ack');}}}
  if(lastEvent!==null&&s.events.some(e=>e.id>lastEvent&&e.name==='listening'))text('connection','Connected · Pip is looking closely…');
  lastEvent=s.event_id;
 }else{
  const active=s.state==='show_letters',complete=active&&s.count===s.total;
  text('word',s.word||'Waiting for a draw');text('timer',`${Math.floor(s.remaining/60)}:${String(s.remaining%60).padStart(2,'0')}`);text('feedback',s.feedback);
  text('phase',phaseText[s.phase]);text('model',s.source==='manual'?'Recognition off':s.recognizer==='openai'?'OpenAI vision':'Local SigLIP');
  const detection=s.pending||s.last_detection;text('detected',detection?.letter||'—');
  text('detection-detail',s.pending?'Proposed · awaiting confirmation':s.last_detection?`Recorded via ${s.last_detection.origin}${s.last_detection.latency_ms!=null?' · model '+(s.last_detection.latency_ms/1000).toFixed(1)+' s':''}`:'No letter recorded yet');
  text('camera-status',s.camera_status);slots('sequence',s.count,s.total,s.letters);text('progress',`${s.count} / ${s.total} letters recorded · retry ${s.retry_used?'used':'available'}`);
  show('review-controls',Boolean(s.pending));text('proposal',s.pending?`Proposed letter: ${s.pending.letter}`:'');show('correction-controls',active);show('start-controls',s.state==='ready');show('cast',complete&&!s.pending);show('retry',s.state==='retry');show('reset',s.state!=='ready');$('undo').disabled=!s.count;
  show('reconnect',s.source!=='manual'&&(!s.camera_ready||Boolean(s.notice)));
  $('pause').disabled=s.source==='manual';text('pause',s.automatic?'Pause reading':'Resume reading');text('deployment',s.deployment);text('source',s.source);text('audio',s.audio==='robot'?'Reachy speaker':'Computer speakers');text('mode-description',s.auto_accept?'Automatic recording. No approval needed between letters.':'Operator review. Approve or correct each proposal.');text('review-toggle',s.auto_accept?'Require confirmation':'Use automatic recording');
  text('coach-line',s.coach_line||'Pip gives guidance when a fresh camera observation needs it.');text('coach-status',(s.coach_status||'Restart the app to enable Pip')+(s.observation?' · observed: '+s.observation.replaceAll('_',' '):''));
  const choice=$('word-choice');if(!choice.options.length)for(const word of s.words){const option=document.createElement('option');option.value=option.textContent=word;choice.append(option);}
  if(!s.count&&$('correction-mode').value==='replace')$('correction-mode').value='letter';
  if(s.notice)error(s.notice);
 }
 document.querySelectorAll('button[data-action]').forEach(button=>button.disabled=sending);
 if(!student){$('undo').disabled=sending||!s.count;$('pause').disabled=sending||s.source==='manual';$('reconnect').disabled=sending||s.reconnecting;}
}
async function action(name,extra={}){
 if(sending||!state)return false;sending=true;error('');
 const payload={action:name,request_id:crypto.randomUUID(),version:state.version,...extra};
 try{const response=await fetch(student?'/api/student-action':'/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const result=await response.json();if(!response.ok)throw new Error(result.error||'Action failed');render(result);return true;}
 catch(err){error(err.message);return false;}finally{sending=false;if(state)render(state);}
}
document.addEventListener('click',async event=>{const button=event.target.closest('button[data-action]');if(button)await action(button.dataset.action);});
$('start-form')?.addEventListener('submit',async event=>{event.preventDefault();await action('start',{word:$('word-choice').value});});
$('correction-form')?.addEventListener('submit',async event=>{event.preventDefault();if(await action($('correction-mode').value,{letter:$('actual-letter').value})){$('actual-letter').value='';$('actual-letter').focus();}});
$('draw')?.addEventListener('click',async()=>{enableSound();await action('draw');});
$('sound-toggle')?.addEventListener('click',()=>{if(soundEnabled){soundEnabled=false;text('sound-toggle','Sound off');$('sound-toggle').setAttribute('aria-pressed','false');}else enableSound();});
async function poll(){
 try{const response=await fetch(student?'/api/student-state':'/api/state',{cache:'no-store'});if(!response.ok)throw new Error();const next=await response.json();if(!sending)render(next);}
 catch(err){text('connection','Connection lost · waiting to reconnect. Controls are paused.');$('connection').classList.add('offline');state=null;}
 if(!stopped)setTimeout(poll,300);
}
async function preview(){
 try{const response=await fetch('/preview.jpg',{cache:'no-store'});if(!response.ok)throw new Error();const next=URL.createObjectURL(await response.blob()),old=$('live-camera').dataset.url;$('live-camera').src=next;$('live-camera').dataset.url=next;if(old)URL.revokeObjectURL(old);text('preview-state','Live camera · '+new Date().toLocaleTimeString());$('live-camera').style.opacity=1;}
 catch(err){text('preview-state','No fresh preview. Check camera access / recognition.log.');$('live-camera').style.opacity=.3;}
 if(!stopped)setTimeout(preview,350);
}
window.addEventListener('pagehide',()=>{stopped=true;});poll();if(!student)preview();
