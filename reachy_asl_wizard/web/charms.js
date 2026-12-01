'use strict';
/* Student screen: chrome lettering, one large charm at the wand moment, and the
   nine charms in a straight grid. Called by ui.js with each new game state. */
const CHARM_WORDS=['HEATS','MOTHER','HAMLET','MASTER','ALERTS','EARTHS','MORTAL','TRIALS','HOTELS'];
const charmSrc=word=>`/charms/${word.toLowerCase()}.webp`;
document.body.insertAdjacentHTML('afterbegin',Lettering.defs);

/* Rewrite an element only when what it shows has changed, so animations are not restarted by polling. */
function paint(el,signature,build){
 if(el.dataset.signature===signature)return;
 el.dataset.signature=signature;el.innerHTML=build();
}
const lettered=(line,options)=>Lettering.supports(line)?Lettering.svg(line,options):`<span class="plain">${line.replace(/[^A-Z ]/g,'')}</span>`;

let shownCount=0;
function renderMagic(s){
 const team=s.competition,found=team.found||[];
 const ready=s.state==='ready'&&!team.finished;
 const moment=!team.finished&&(s.phase==='awaiting_wand'||s.phase==='word_complete');
 const playing=!ready&&!team.finished&&Boolean(s.word);
 const stage=document.querySelector('.student-stage');
 stage.dataset.mode=ready?'ready':team.finished?'finished':moment?'moment':'word';

 const lines=ready?['LOST','MAGIC']:team.finished?(found.length===CHARM_WORDS.length?['ALL','HOME']:['LOST','MAGIC']):[];
 const title=document.getElementById('student-title');
 title.hidden=!lines.length;
 if(lines.length){
  title.setAttribute('aria-label',lines.join(' ').toLowerCase());
  paint(title,lines.join('/'),()=>lines.map(line=>lettered(line)).join(''));
 }

 const reveal=document.getElementById('reveal');reveal.hidden=!playing;
 if(playing){
  const fresh=s.count===shownCount+1?s.count-1:-1;
  const states=[...s.word].map((_,i)=>i<s.count?(i===fresh?'done fresh':'done'):i===s.count?'current':'todo');
  // Each letter carries its own progress marker; the wand moment shows the finished word alone.
  const next=s.count<s.total?`, sign ${s.word[s.count]} next`:'';
  paint(document.getElementById('spell-word'),`${s.word}/${s.count}/${moment}`,()=>lettered(s.word,{states,slots:!moment,label:`${s.word}: ${s.count} of ${s.total} letters done${next}`}));
 }
 shownCount=s.count;

 const hero=document.getElementById('hero');hero.hidden=!moment;
 if(moment){
  const awake=s.phase==='word_complete';
  paint(hero,`${s.word}/${awake}`,()=>`<div class="hero-charm ${awake?'awake':'asleep'}"><img src="${charmSrc(s.word)}" alt="${s.word} charm, ${awake?'awake':'waiting for your wand'}"></div>`);
 }

 const row=document.getElementById('charms');
 if(!row.children.length)row.innerHTML=CHARM_WORDS.map(word=>`<li class="charm" data-word="${word}"><img src="${charmSrc(word)}" alt=""><i></i><span></span></li>`).join('');
 for(const item of row.children){
  const word=item.dataset.word,calling=!team.finished&&s.phase==='awaiting_wand'&&word===s.word,awake=found.includes(word)&&!calling;
  item.classList.toggle('awake',awake);item.classList.toggle('calling',calling);
  const label=awake?word:'';
  const span=item.querySelector('span');if(span.textContent!==label)span.textContent=label;
  item.querySelector('img').alt=awake?`${word} charm, awake`:'A sleeping charm';
 }
}

function magicInstruction(s){
 const retry=s.last_attempt&&!s.last_attempt.correct,letter=s.count+1;
 const woke=`You woke ${(s.competition.found||[]).length} of ${CHARM_WORDS.length}.`;
 return {ready:'Your five minutes begin after Pip says hello',speaking:'Listen to Pip',thinking:'One moment',revealing:'Your next word is arriving',
  watching:retry?`Try letter ${letter} again and hold it steady`:`Sign letter ${letter} of ${s.total} and hold it steady`,
  lower_hand:retry?'Lower your hand, then try that letter again':'Yes! Lower your hand, then sign the next letter',
  acknowledging:retry?'Let’s try that letter again':'That letter matches',confirm:'One moment',connecting:'Waiting for Reachy’s camera',paused:'Paused. Your guide will help',
  awaiting_wand:'Point your wand at the tree to wake the charm',word_complete:'It’s awake! The next word is coming',team_finished:`${woke} Your guide will start the next session`}[s.phase];
}
