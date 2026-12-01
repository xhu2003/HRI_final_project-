'use strict';
const student=document.body.dataset.view==='student';
const $=id=>document.getElementById(id);
let state=null,sending=false,stopped=false,lastEvent=null,soundEnabled=false,audio=null;
const phaseText={speaking:'Pip is speaking',thinking:'Pip is thinking',ready:'Ready for the team turn',revealing:'Opening the spell chest…',paused:'Reading paused',confirm:'Check the proposed letter',lower_hand:'Lower your hand briefly',acknowledging:'Checking the current slot',connecting:'Waiting for the camera',watching:'Show one steady sign',awaiting_wand:'Point the wand at the tree',word_complete:'Magic released · one point',team_finished:'Team turn complete'};
function text(id,value){const el=$(id);if(el&&el.textContent!==String(value))el.textContent=value;}
function show(id,visible){if($(id))$(id).hidden=!visible;}
function error(message){text('error',message);show('error',Boolean(message));}
function timer(value){return `${Math.floor(value/60)}:${String(value%60).padStart(2,'0')}`;}
function slots(id,count,total,letters=''){
 const el=$(id),signature=`${count}/${total}/${letters}`;if(el.dataset.signature===signature)return;
 el.dataset.signature=signature;el.replaceChildren();
 for(let i=0;i<total;i++){const slot=document.createElement('span');slot.className='slot'+(i<count?' filled':i===count?' current':'');slot.textContent=i<count?(student?'✦':letters[i]):'·';el.append(slot);}
}
const cueBuffers=new Map(),activeSounds=new Set();
let soundQueue=Promise.resolve();
async function loadCue(name){
 if(!cueBuffers.has(name))cueBuffers.set(name,fetch(`/sounds/${name}.wav`).then(r=>{if(!r.ok)throw new Error('Sound unavailable');return r.arrayBuffer();}).then(data=>audio.decodeAudioData(data)));
 return cueBuffers.get(name);
}
function simpleChime(kind){
 const notes=kind==='letter_retry'?[392,440]:[740,988];
 notes.forEach((frequency,i)=>{const oscillator=audio.createOscillator(),gain=audio.createGain(),at=audio.currentTime+i*.1;oscillator.frequency.value=frequency;gain.gain.setValueAtTime(0,at);gain.gain.linearRampToValueAtTime(.06,at+.01);gain.gain.exponentialRampToValueAtTime(.001,at+.2);oscillator.connect(gain);gain.connect(audio.destination);oscillator.start(at);oscillator.stop(at+.22);});
}
async function chime(kind){
 if(!soundEnabled||!audio)return;
 const cue={letter:'letter',success:'wand',intro:'intro'}[kind];
 if(!cue){simpleChime(kind);return;}
 try{const buffer=await loadCue(cue);if(!soundEnabled)return;const source=audio.createBufferSource();source.buffer=buffer;source.connect(audio.destination);await new Promise(resolve=>{source.onended=()=>{activeSounds.delete(source);resolve();};activeSounds.add(source);source.start();});}catch(err){cueBuffers.delete(cue);if(soundEnabled)simpleChime(kind);}
}
function enableSound(){audio=audio||new(window.AudioContext||window.webkitAudioContext)();audio.resume().catch(()=>{});soundEnabled=true;for(const cue of ['letter','wand','intro'])loadCue(cue).catch(()=>cueBuffers.delete(cue));text('sound-toggle','Sound on');$('sound-toggle')?.setAttribute('aria-pressed','true');}
function render(s){
 state=s;
 if(!s.competition){text('connection','Restart the app to load team competition mode.');return;}
 const team=s.competition,active=s.state==='show_letters';
 text('connection','Connected');$('connection').classList.remove('offline');
 if(student){
  const ready=s.state==='ready'&&!team.finished,revealing=s.phase==='revealing';
  const stage=document.querySelector('.student-stage');stage.classList.toggle('revealing',revealing);stage.classList.toggle('team-finished',team.finished);stage.classList.toggle('active-spell',!ready&&!revealing&&!team.finished);
  text('student-team','Time remaining');text('student-timer',timer(team.remaining));text('student-score',team.score);text('student-score-unit',team.score===1?'completed word':'completed words');
  show('draw',ready||revealing);$('draw').disabled=!ready||sending;$('draw').classList.toggle('open',revealing);
  show('reveal',!ready&&!revealing&&!team.finished);text('spell-word',s.word);
  text('student-title',team.finished?'Your session is complete':ready?'Ready to draw a word?':revealing?'Your word is on its way…':s.phase==='awaiting_wand'?'Point your wand at the tree!':s.phase==='word_complete'?'The tree’s magic is returning!':'Show one letter at a time');
  show('wand-tree',['awaiting_wand','word_complete'].includes(s.phase));$('wand-tree').classList.toggle('magic-released',s.phase==='word_complete');
  text('caption',s.caption);slots('student-progress',s.count,s.total);
  const retry=s.last_attempt&&!s.last_attempt.correct;
  const instruction={speaking:'Listen to Pip, then try your sign.',thinking:'Pip is preparing guidance.',ready:'Tap the chest. Your 5:00 starts after the introduction.',revealing:'Your next word is arriving.',watching:`${retry?'Same slot, another try. ':''}Show letter ${s.count+1} of ${s.total}. Hold it steady.`,lower_hand:retry?'Same letter again: lower your hand, then show that sign once more.':'That letter matches! Lower your hand, then show the next sign.',acknowledging:retry?'Let’s try this letter again.':'That letter matches.',confirm:'My spell book needs a quick check. One moment.',connecting:'Your guide is connecting Reachy’s camera.',paused:'One moment—your guide will help.',awaiting_wand:'Point your wand at the tree. Your guide will help release the magic.',word_complete:'You freed more of Pip’s magic! The next word is coming.',team_finished:'Check the whiteboard for results. Your operator will start the next session.'};
  text('student-instruction',instruction[s.phase]||phaseText[s.phase]);
  if(lastEvent!==null&&s.event_id>lastEvent){const events=s.events.filter(e=>e.id>lastEvent);for(const event of events.filter(e=>['letter','draw','success','letter_retry'].includes(e.name))){if(event.name!=='draw'||event.intro)soundQueue=soundQueue.then(()=>chime(event.name==='draw'?'intro':event.name));stage.classList.remove('ack','celebrate');if(['letter','success'].includes(event.name)){void stage.offsetWidth;stage.classList.add(event.name==='success'?'celebrate':'ack');}}}
  lastEvent=s.event_id;
 }else{
  text('word',s.word||'Ready to begin');text('timer',timer(team.remaining));text('feedback',s.caption||s.feedback);text('phase',phaseText[s.phase]||s.phase);text('model',s.source==='manual'?'Recognition off':s.recognizer==='openai'?(s.recognition_model||'OpenAI vision'):'Local SigLIP');
  const detection=s.pending||s.last_detection;text('detected',detection?.letter||'—');
  text('detection-detail',s.pending?'Waiting for operator review':s.last_detection?`${s.last_detection.accepted?'Matched':'Try this letter again'}${s.last_detection.latency_ms!=null?' · model '+(s.last_detection.latency_ms/1000).toFixed(1)+' s':''}`:'No reading yet');
  text('camera-status',s.camera_status);slots('sequence',s.count,s.total,s.letters);text('progress',s.word?`${s.count} of ${s.total} letters`:'');
  show('wand-controls',s.phase==='awaiting_wand');show('review-controls',Boolean(s.pending));text('review-title',s.pending?.kind==='mismatch'?'Possible misread — check the student’s sign':'Confirm reading');text('proposal',s.pending?`Model read ${s.pending.letter}; current letter is ${s.pending.expected||s.word[s.count]}. No corrective feedback has been given.`:'');show('review-correct',s.pending?.kind==='mismatch');show('review-incorrect',s.pending?.kind==='mismatch');show('review-accept',s.pending?.kind!=='mismatch');
  show('correction-controls',true);show('start-team',s.state==='ready'&&!team.finished);show('end-team',s.state!=='ready'&&!team.finished);show('new-session',team.finished);show('reconnect',s.source!=='manual'&&(!s.camera_ready||Boolean(s.notice)));
  text('pause',s.automatic?'Pause reading':'Resume reading');text('deployment',s.deployment);text('source',s.source);text('audio',s.audio==='robot'?'Reachy speaker':'Computer speakers');text('mode-description',s.auto_accept?'Matching signs advance automatically. Suspected mistakes wait for your review.':'All readings wait for your review.');text('review-toggle',s.auto_accept?'Review all readings':'Auto-advance matching signs');
  text('feedback-toggle',s.feedback_enabled===false?'Resume spoken feedback':'Pause spoken feedback');
  text('coach-line',s.caption||'Ready when you are');text('model-detail',s.recognition_model||s.recognizer);text('coach-status',(s.coach_status||'Character off')+(s.observation?' · observed: '+s.observation.replaceAll('_',' '):''));
  if(s.notice)error(s.notice);
 }
 document.querySelectorAll('button[data-action]').forEach(button=>button.disabled=sending);
 if(!student){$('override-correct').disabled=sending||!active||team.finished;$('actual-letter').disabled=!active&&!['word_complete','awaiting_wand'].includes(s.phase);$('correction-form').querySelector('button').disabled=sending||(!active&&!['word_complete','awaiting_wand'].includes(s.phase));$('undo').disabled=sending||!s.count||team.finished;$('pause').disabled=sending||s.source==='manual'||team.finished;$('reconnect').disabled=sending||s.reconnecting;}
}
async function action(name,extra={}){
 if(sending||!state)return false;sending=true;error('');
 try{const response=await fetch(student?'/api/student-action':'/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:name,request_id:crypto.randomUUID(),version:state.version,...extra})});const result=await response.json();if(!response.ok)throw new Error(result.error||'Action failed');render(result);return true;}
 catch(err){error(err.message);return false;}finally{sending=false;if(state)render(state);}
}
document.addEventListener('click',async event=>{const button=event.target.closest('button[data-action]');if(button)await action(button.dataset.action);});
$('correction-form')?.addEventListener('submit',async event=>{event.preventDefault();if(await action($('correction-mode').value,{letter:$('actual-letter').value})){$('actual-letter').value='';$('actual-letter').focus();}});
$('draw')?.addEventListener('click',async()=>{enableSound();await action('draw');});
$('sound-toggle')?.addEventListener('click',()=>{if(soundEnabled){soundEnabled=false;for(const source of activeSounds)source.stop();activeSounds.clear();text('sound-toggle','Sound off');$('sound-toggle').setAttribute('aria-pressed','false');}else enableSound();});
async function poll(){try{const response=await fetch(student?'/api/student-state':'/api/state',{cache:'no-store'});if(!response.ok)throw new Error();const next=await response.json();if(!sending)render(next);}catch(err){text('connection','Connection lost · waiting to reconnect.');$('connection').classList.add('offline');state=null;}if(!stopped)setTimeout(poll,300);}
async function preview(){try{const response=await fetch('/preview.jpg',{cache:'no-store'});if(!response.ok)throw new Error();const next=URL.createObjectURL(await response.blob()),old=$('live-camera').dataset.url;$('live-camera').src=next;$('live-camera').dataset.url=next;if(old)URL.revokeObjectURL(old);text('preview-state','Live camera · '+new Date().toLocaleTimeString());$('live-camera').style.opacity=1;}catch(err){text('preview-state','No fresh preview. Check camera access.');$('live-camera').style.opacity=.3;}if(!stopped)setTimeout(preview,350);}
window.addEventListener('pagehide',()=>{stopped=true;});poll();if(!student)preview();
