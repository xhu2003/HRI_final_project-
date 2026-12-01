'use strict';
const student=document.body.dataset.view==='student';
const $=id=>document.getElementById(id);
let state=null,sending=false,stopped=false,lastEvent=null,soundEnabled=false,audio=null;
const phaseText={speaking:'Pip is speaking',thinking:'Pip is thinking',ready:'Ready for the team turn',revealing:'Opening the spell chest…',paused:'Reading paused',confirm:'Check the proposed letter',lower_hand:'Lower your hand briefly',acknowledging:'Checking the current slot',connecting:'Waiting for the camera',watching:'Show one steady sign',word_complete:'Word complete · one point',team_finished:'Team turn complete'};
function text(id,value){const el=$(id);if(el&&el.textContent!==String(value))el.textContent=value;}
function show(id,visible){if($(id))$(id).hidden=!visible;}
function error(message){text('error',message);show('error',Boolean(message));}
function timer(value){return `${Math.floor(value/60)}:${String(value%60).padStart(2,'0')}`;}
function slots(id,count,total,letters=''){
 const el=$(id),signature=`${count}/${total}/${letters}`;if(el.dataset.signature===signature)return;
 el.dataset.signature=signature;el.replaceChildren();
 for(let i=0;i<total;i++){const slot=document.createElement('span');slot.className='slot'+(i<count?' filled':i===count?' current':'');slot.textContent=i<count?(student?'✦':letters[i]):'·';el.append(slot);}
}
function leaderboard(team){
 const el=$('leaderboard');if(!el)return;
 const signature=JSON.stringify(team.leaderboard);if(el.dataset.signature===signature)return;
 el.dataset.signature=signature;el.replaceChildren();
 for(const row of team.leaderboard){const li=document.createElement('li');li.className=row.active?'active':'';for(const [label,cls] of [[`#${row.rank}`,'rank'],[row.name,'name'],[row.score,'score']]){const span=document.createElement('span');span.className=cls;span.textContent=label;li.append(span);}li.setAttribute('aria-label',`${row.name}: ${row.score} completed ${row.score===1?'word':'words'}${row.active?', current team':''}`);el.append(li);}
}
function chime(kind){
 if(!soundEnabled||!audio)return;
 const notes=kind==='success'?[523,659,784,1046]:kind==='draw'?[440,659,880]:kind==='letter_retry'?[392,440]:[740,988];
 notes.forEach((frequency,i)=>{const oscillator=audio.createOscillator(),gain=audio.createGain(),at=audio.currentTime+i*.1;oscillator.frequency.value=frequency;gain.gain.setValueAtTime(0,at);gain.gain.linearRampToValueAtTime(.06,at+.01);gain.gain.exponentialRampToValueAtTime(.001,at+.2);oscillator.connect(gain);gain.connect(audio.destination);oscillator.start(at);oscillator.stop(at+.22);});
}
function enableSound(){audio=audio||new(window.AudioContext||window.webkitAudioContext)();audio.resume().catch(()=>{});soundEnabled=true;text('sound-toggle','Sound on');$('sound-toggle')?.setAttribute('aria-pressed','true');}
function render(s){
 state=s;
 if(!s.competition){text('connection','Restart the app to load team competition mode.');return;}
 const team=s.competition,active=s.state==='show_letters';
 text('connection','Connected · one shared team turn');$('connection').classList.remove('offline');
 if(student){
  const ready=s.state==='ready'&&!team.finished,revealing=s.phase==='revealing';
  const stage=document.querySelector('.student-stage');stage.classList.toggle('revealing',revealing);stage.classList.toggle('team-finished',team.finished);stage.classList.toggle('active-spell',!ready&&!revealing&&!team.finished);
  text('student-team',team.name);text('student-timer',timer(team.remaining));text('student-score',team.score);text('student-score-unit',team.score===1?'completed word':'completed words');leaderboard(team);
  show('draw',ready||revealing);$('draw').disabled=!ready||sending;$('draw').classList.toggle('open',revealing);
  show('reveal',!ready&&!revealing&&!team.finished);text('spell-word',s.word);
  text('student-title',team.finished?`${team.name} collected ${team.score} word ${team.score===1?'spell':'spells'}!`:ready?`${team.name}, ready for your adventure?`:revealing?'A spell is on its way…':s.phase==='word_complete'?'A word spell collected!':'Catch each letter’s magic');
  text('caption',s.caption);slots('student-progress',s.count,s.total);
  const retry=s.last_attempt&&!s.last_attempt.correct;
  const instruction={speaking:'Listen to Pip, then keep making magic.',thinking:'Pip is preparing a little guidance.',ready:'Tap the chest. Your 5:00 starts after the introduction.',revealing:'Your next word is arriving.',watching:`${retry?'Same slot, another try. ':''}Show letter ${s.count+1} of ${s.total}. Hold it steady.`,lower_hand:retry?'Same letter again: lower your hand, then show that sign once more.':'That letter matches! Lower your hand, then show the next sign.',acknowledging:retry?'Let’s try this letter again.':'A matching spark collected.',confirm:'One moment while we check the reading.',connecting:'Your guide is connecting Reachy’s camera.',paused:'One moment—your guide will help.',word_complete:'One point! The next word follows automatically.',team_finished:'Look at the leaderboard! Your guide will choose the next team.'};
  text('student-instruction',instruction[s.phase]||phaseText[s.phase]);
  if(lastEvent!==null&&s.event_id>lastEvent){const events=s.events.filter(e=>e.id>lastEvent);const event=events.findLast(e=>['letter','draw','success','letter_retry'].includes(e.name));if(event){chime(event.name);stage.classList.remove('ack','celebrate');if(['letter','success'].includes(event.name)){void stage.offsetWidth;stage.classList.add(event.name==='success'?'celebrate':'ack');}}}
  lastEvent=s.event_id;
 }else{
  text('word',s.word||'Waiting for the team');text('timer',timer(team.remaining));text('feedback',s.feedback);text('phase',phaseText[s.phase]||s.phase);text('model',s.source==='manual'?'Recognition off':s.recognizer==='openai'?'OpenAI vision':'Local SigLIP');
  text('team-summary',`${team.name} · ${team.score} completed ${team.score===1?'word':'words'} · ${team.finished?'finished':team.started?'turn in progress':'not started'}`);
  const choice=$('team-choice'),signature=JSON.stringify(team.leaderboard.map(row=>[row.id,row.name]));
  if(choice.dataset.signature!==signature){const selected=choice.value;choice.replaceChildren();for(const row of team.leaderboard){const option=document.createElement('option');option.value=row.id;option.textContent=row.name;choice.append(option);}choice.dataset.signature=signature;choice.value=selected||team.active_id;}
  if(document.activeElement!==choice)choice.value=team.active_id;
  choice.disabled=(team.started||s.state!=='ready')&&!team.finished;$('choose-team').disabled=choice.disabled;
  if($('team-name').dataset.team!==team.active_id){$('team-name').value=team.name;$('team-name').dataset.team=team.active_id;}
  $('rename-button').disabled=team.started||s.state!=='ready';$('team-name').disabled=$('rename-button').disabled;
  const detection=s.pending||s.last_detection;text('detected',detection?.letter||'—');
  text('detection-detail',s.pending?'Proposed reading · check what was signed':s.last_detection?`${s.last_detection.accepted?'Matches this slot':'Does not match · same slot stays open'} · ${s.last_detection.origin}${s.last_detection.latency_ms!=null?' · model '+(s.last_detection.latency_ms/1000).toFixed(1)+' s':''}`:'No reading yet');
  text('camera-status',s.camera_status);slots('sequence',s.count,s.total,s.letters);text('progress',`${s.count} / ${s.total} matching letters · ${s.error_count} nonmatching readings this word`);
  show('review-controls',Boolean(s.pending));text('proposal',s.pending?`Read ${s.pending.letter}. Accept what was actually signed; the game checks the slot.`:'');
  show('correction-controls',active||s.phase==='word_complete');show('start-team',s.state==='ready'&&!team.finished);show('end-team',team.started&&!team.finished);show('reconnect',s.source!=='manual'&&(!s.camera_ready||Boolean(s.notice)));
  text('pause',s.automatic?'Pause reading':'Resume reading');text('deployment',s.deployment);text('source',s.source);text('audio',s.audio==='robot'?'Reachy speaker':'Computer speakers');text('mode-description',s.auto_accept?'Automatic checking. Only matching readings advance the slot.':'Operator checks readings before the game compares them.');text('review-toggle',s.auto_accept?'Require confirmation':'Use automatic checking');
  text('coach-line',s.coach_line||'Pip responds to each letter and helps with positioning.');text('coach-status',(s.coach_status||'Character off')+(s.observation?' · observed: '+s.observation.replaceAll('_',' '):''));
  if(s.notice)error(s.notice);
 }
 document.querySelectorAll('button[data-action]').forEach(button=>button.disabled=sending);
 if(!student){$('undo').disabled=sending||!s.count||team.finished;$('pause').disabled=sending||s.source==='manual'||team.finished;$('reconnect').disabled=sending||s.reconnecting;}
}
async function action(name,extra={}){
 if(sending||!state)return false;sending=true;error('');
 try{const response=await fetch(student?'/api/student-action':'/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:name,request_id:crypto.randomUUID(),version:state.version,...extra})});const result=await response.json();if(!response.ok)throw new Error(result.error||'Action failed');render(result);return true;}
 catch(err){error(err.message);return false;}finally{sending=false;if(state)render(state);}
}
document.addEventListener('click',async event=>{const button=event.target.closest('button[data-action]');if(button)await action(button.dataset.action);});
$('team-form')?.addEventListener('submit',async event=>{event.preventDefault();await action('select_team',{team_id:$('team-choice').value});});
$('rename-form')?.addEventListener('submit',async event=>{event.preventDefault();await action('rename_team',{name:$('team-name').value});});
$('add-team-form')?.addEventListener('submit',async event=>{event.preventDefault();if(await action('add_team',{name:$('new-team-name').value}))$('new-team-name').value='';});
$('correction-form')?.addEventListener('submit',async event=>{event.preventDefault();if(await action($('correction-mode').value,{letter:$('actual-letter').value})){$('actual-letter').value='';$('actual-letter').focus();}});
$('draw')?.addEventListener('click',async()=>{enableSound();await action('draw');});
$('sound-toggle')?.addEventListener('click',()=>{if(soundEnabled){soundEnabled=false;text('sound-toggle','Sound off');$('sound-toggle').setAttribute('aria-pressed','false');}else enableSound();});
async function poll(){try{const response=await fetch(student?'/api/student-state':'/api/state',{cache:'no-store'});if(!response.ok)throw new Error();const next=await response.json();if(!sending)render(next);}catch(err){text('connection','Connection lost · waiting to reconnect.');$('connection').classList.add('offline');state=null;}if(!stopped)setTimeout(poll,300);}
async function preview(){try{const response=await fetch('/preview.jpg',{cache:'no-store'});if(!response.ok)throw new Error();const next=URL.createObjectURL(await response.blob()),old=$('live-camera').dataset.url;$('live-camera').src=next;$('live-camera').dataset.url=next;if(old)URL.revokeObjectURL(old);text('preview-state','Live camera · '+new Date().toLocaleTimeString());$('live-camera').style.opacity=1;}catch(err){text('preview-state','No fresh preview. Check camera access.');$('live-camera').style.opacity=.3;}if(!stopped)setTimeout(preview,350);}
window.addEventListener('pagehide',()=>{stopped=true;});poll();if(!student)preview();
