// 由 webapp/static/index.html 拆出
// 2026-12-09：按需求移除「执行轨迹」栏目，SSE 事件仍照常接收，
//             仅把 done.stats 里的耗时/令牌数并入回答下方的时间戳行。
const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

let busy = false;
const SPECIMENS = ['昆明哪些景区值得推荐？','第一次来昆明去哪里玩？','帮我规划昆明两日游路线','昆明市区一天怎么安排？','昆明最值得去的地方有哪些？','昆明必去景点有哪些？','游客对翠湖的主要抱怨是什么？','昆明哪些地方差评比较多？'];

/* ---------- 侧边栏 ---------- */
async function loadOverview(){
  try{
    const d = await (await fetch('/api/overview')).json();
    $('#kpiTotal').textContent = d.total;
    $('#kpiNeg').textContent = d.negative;
    const max = Math.max(...d.objects.map(o => o.ratio));
    $('#objList').innerHTML = d.objects.map(o => `
      <div class="obj" data-name="${esc(o.name)}">
        <span class="name">${esc(o.name)}</span>
        <span class="bar"><i style="width:${(o.ratio / max * 100).toFixed(1)}%"></i></span>
        <span class="pct">${o.ratio}%</span>
      </div>`).join('');
    document.querySelectorAll('.obj').forEach(el => {
      el.addEventListener('click', () => {
        if (busy) return;
        $('#q').value = el.dataset.name + '近期游客主要抱怨什么？';
        $('#composer').requestSubmit();
      });
    });
  }catch(e){ console.error(e); }
}

/* ---------- 对话渲染 ---------- */
function addUser(text, at){
  const el = document.createElement('div');
  el.className = 'msg user';
  el.innerHTML = `<div><div class="bubble">${esc(text)}</div>
    <div class="meta" style="text-align:right">你 · ${at}</div></div>`;
  $('#messages').appendChild(el);
  scrollDown();
}
function addBot(){
  const el = document.createElement('div');
  el.className = 'msg bot';
  el.innerHTML = `<div style="max-width:86%">
      <div class="bubble"><span class="thinking"><i></i><i></i><i></i></span></div>
      <div class="meta">正在分析…</div></div>`;
  $('#messages').appendChild(el);
  scrollDown();
  return el;
}
function scrollDown(){
  const box = $('#messages');
  box.scrollTop = box.scrollHeight;
}
function typewrite(el, text){
  return new Promise(resolve => {
    let i = 0;
    const step = Math.max(1, Math.round(text.length / 90));
    const t = setInterval(() => {
      i = Math.min(text.length, i + step);
      el.textContent = text.slice(0, i);
      scrollDown();
      if (i >= text.length){ clearInterval(t); resolve(); }
    }, 16);
  });
}

/* ---------- 结构化回答卡片 ---------- */
function renderStructured(bubble, st){
  const icons = {local:'◈', risk:'⚠', realtime:'⏱', personal:'★',
                 route:'➤', fact:'✓', trend:'↗', overview:'▤'};
  const parts = ['<div class="ans-card">'];
  if(st.title) parts.push(`<div class="ans-title">${esc(st.title)}</div>`);
  if(st.summary) parts.push(`<div class="ans-summary">${esc(st.summary)}</div>`);
  parts.push('<div class="ans-sections">');
  for(const s of st.sections){
    const icon = icons[s.icon] || '•';
    let inner = '';
    if(s.content) inner += `<div class="ans-content">${esc(s.content)}</div>`;
    if(s.bullets && s.bullets.length){
      inner += '<ul class="ans-bullets">' +
        s.bullets.map(b => `<li>${esc(b)}</li>`).join('') + '</ul>';
    }
    if(s.citations && s.citations.length){
      inner += '<div class="ans-cites">' + s.citations.map(n =>
        `<button type="button" class="cite" data-cite="${n}">[${n}]</button>`).join('') + '</div>';
    }
    parts.push(`<div class="ans-sec"><div class="ans-sec-head"><span class="ans-icon">${icon}</span><span>${esc(s.title)}</span></div>${inner}</div>`);
  }
  parts.push('</div>');
  if(st.sources && st.sources.length){
    parts.push('<div class="ans-sources"><div class="ans-src-title">参考来源</div>');
    for(const src of st.sources){
      const meta = [src.site_name, src.date, src.authority ? ('权威 ' + src.authority) : '']
        .filter(Boolean).join(' · ');
      parts.push(`<a class="ans-src" id="src-${src.index}" href="${esc(src.url)}" target="_blank" rel="noopener noreferrer"><span class="src-idx">${src.index}</span><span class="src-body"><span class="src-title">${esc(src.title || src.url)}</span>${meta ? `<span class="src-meta">${esc(meta)}</span>` : ''}${src.snippet ? `<span class="src-snip">${esc(src.snippet)}</span>` : ''}</span></a>`);
    }
    parts.push('</div>');
  }
  parts.push('</div>');
  bubble.innerHTML = parts.join('');
  bubble.querySelectorAll('.cite').forEach(btn => {
    btn.addEventListener('click', () => {
      const el = bubble.querySelector('#src-' + btn.dataset.cite);
      if(!el) return;
      el.scrollIntoView({behavior:'smooth', block:'center'});
      el.classList.add('flash');
      setTimeout(() => el.classList.remove('flash'), 1500);
    });
  });
}

/* ---------- 发送 ---------- */
async function ask(question){
  const at = new Date().toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'});
  addUser(question, at);
  const botEl = addBot();
  setBusy(true);

  let answerText = '', stats = null, structured = null;

  try{
    const res = await fetch('/api/chat/stream', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({question})
    });
    if(!res.ok) throw new Error('HTTP ' + res.status);

    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = '';

    while(true){
      const {done, value} = await reader.read();
      if(done) break;
      buf += dec.decode(value, {stream:true});
      const blocks = buf.split('\n\n');
      buf = blocks.pop();

      for(const block of blocks){
        const line = block.split('\n').find(l => l.startsWith('data:'));
        if(!line) continue;
        const raw = line.slice(5).trim();
        if(raw === '[DONE]') continue;

        let ev;
        try{ ev = JSON.parse(raw); }catch(e){ continue; }

        // 事件仍按契约全部消费，未展示的只取值不入 DOM
        if(ev.type === 'answer'){
          answerText = ev.content || '';
          structured = ev.structured || null;
        }
        else if(ev.type === 'search'){
          const qs = (ev.queries || []).join(' / ');
          const meta = botEl.querySelector('.meta');
          if(meta && qs) meta.textContent = '正在联网检索：' + qs;
        }
        else if(ev.type === 'error'){
          answerText = ev.message || '发生错误';
        }
        else if(ev.type === 'done'){
          stats = ev.stats || null;
        }
      }
    }
  }catch(err){
    answerText = '请求失败：' + err.message + '\n请确认后端服务正在运行。';
  }

  const bubble = botEl.querySelector('.bubble');
  const failed = answerText.startsWith('请求失败');
  bubble.className = 'bubble' + (failed ? ' err' : '');
  if(!failed && structured && structured.sections && structured.sections.length){
    bubble.classList.add('structured');
    if(bubble.parentElement) bubble.parentElement.style.maxWidth = '100%';
    renderStructured(bubble, structured);
  }else{
    const holder = document.createElement('span');
    bubble.innerHTML = '';
    bubble.appendChild(holder);
    if(failed){
      holder.textContent = answerText;
    }else{
      await typewrite(holder, answerText);
    }
  }

  // 时间戳行：原执行轨迹底部的耗时/令牌数并入此处，不再单独占一栏
  const metaBits = ['本地数据统计'];
  if(stats){
    if(stats.elapsed != null) metaBits.push(Number(stats.elapsed).toFixed(1) + 's');
    if(stats.tokens != null) metaBits.push(stats.tokens + ' tokens');
  }
  botEl.querySelector('.meta').textContent = metaBits.join(' · ');
  scrollDown();
  setBusy(false);
}

function setBusy(v){
  busy = v;
  $('#send').disabled = v;
  $('#q').disabled = v;
  if(!v) $('#q').focus();
}

/* ---------- 事件绑定 ---------- */
$('#composer').addEventListener('submit', e => {
  e.preventDefault();
  if(busy) return;
  const q = $('#q').value.trim();
  if(!q) return;
  $('#q').value = '';
  $('#q').style.height = 'auto';
  const w = document.querySelector('.welcome');
  if(w) w.remove();
  ask(q);
});

$('#q').addEventListener('keydown', e => {
  if((e.ctrlKey || e.metaKey) && e.key === 'Enter'){
    e.preventDefault();
    $('#composer').requestSubmit();
  }
});
$('#q').addEventListener('input', function(){
  this.style.height = 'auto';
  this.style.height = Math.min(this.scrollHeight, 110) + 'px';
});

$('#chips').innerHTML = SPECIMENS.map(s =>
  `<button type="button" class="chip">${esc(s)}</button>`).join('');
document.querySelectorAll('.chip').forEach(btn => {
  btn.addEventListener('click', () => {
    if(busy) return;
    $('#q').value = btn.textContent;
    $('#composer').requestSubmit();
  });
});

loadOverview();

$('#q').focus();

/* ---------- 顶栏双栏目切换 ---------- */
(function tabs(){
  const tabsEl = $('#tabs');
  if(!tabsEl) return;
  const buttons = tabsEl.querySelectorAll('.tab');
  const views = {qa: $('#view-qa'), data: $('#view-data')};
  buttons.forEach(btn => {
    btn.addEventListener('click', () => {
      buttons.forEach(b => b.classList.toggle('active', b === btn));
      const key = btn.dataset.tab;
      Object.entries(views).forEach(([k, el]) => {
        if(!el) return;
        el.classList.toggle('active', k === key);
      });
      // 切到数据大屏时把隐藏状态的图表重绘（display:none 时 canvas 尺寸为 0）
      if(key === 'data') {
        setTimeout(() => {
          if(window.__dashCharts) window.__dashCharts.forEach(c => c && c.resize());
        }, 60);
      }
    });
  });
})();
