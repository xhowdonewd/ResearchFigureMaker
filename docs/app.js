'use strict';
const $ = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const clamp = (v, min, max) => Math.max(min,Math.min(max,v));
const copy = o => JSON.parse(JSON.stringify(o));
const base = path => path.split(/[\\/]/).pop();
const paths = {
  new:'M12 5v14M5 12h14',plus:'M12 5v14M5 12h14',minus:'M5 12h14',
  open:'M3 19V5h7l2 3h9v3M3 19l3-8h16l-3 8z',
  save:'M4 3h13l4 4v14H3V3zM8 3v6h8V3M7 21v-8h10v8',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  image:'M3 4h18v16H3zM3 17l6-6 4 4 3-3 5 5M15 8h1v1h-1z',
  undo:'M8 5l-5 5 5 5M4 10h10q7 0 7 9',redo:'M16 5l5 5-5 5m4-5H10q-7 0-7 9',
  grid:'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  type:'M4 7V4h16v3M12 4v16M9 20h6',help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2l-2 2v1m0 3h.01',
  shield:'M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 11l3 3 5-5'
};
for(const el of all('[data-icon]')){
  el.insertAdjacentHTML('afterbegin','<svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[el.dataset.icon]+'"/></svg>');
}
for(const el of all('.corners'))['top_left','top_right','bottom_left','bottom_right'].forEach((v,i)=>el.add(new Option(['左上角','右上角','左下角','右下角'][i],v)));
const canvas=$('canvas'), stage=$('stage');
let doc, selected=0, title='', assets=new Map(), sequence=0, clipboard=null;
let past=[], future=[], saved='', view=0, marking=false, drag=null, busy=false, timer;
const slot=()=>({path:'',zoom:1,offset_x:0,offset_y:0,magnifier_enabled:false,magnifier_x:.4,magnifier_y:.4,
  magnifier_width:.15,magnifier_height:.15,magnifier_size:.38,magnifier_position:'top_right',
  nested_enabled:false,nested_path:'',nested_position:'right',nested_ratio:.3,nested_gap:6,nested_zoom:1,
  nested_offset_x:0,nested_offset_y:0,nested_border:true});
function blank(){
  return {rows:2,columns:3,row_labels:['(a)','(b)'],column_labels:['Input','Baseline','Ours'],
    slots:Array.from({length:6},slot),cell_width:340,cell_height:244,row_label_width:70,
    top_margin:12,right_margin:20,bottom_label_height:55,column_label_position:'top',
    horizontal_gap:6,vertical_gap:6,font_family:'Times New Roman',font_size:22,
    chinese_font_family:'Microsoft YaHei',english_font_family:'Times New Roman',
    row_font_size:18,row_font_bold:true,row_font_italic:false,column_font_size:21,
    column_font_bold:true,column_font_italic:false,text_color:'#151c22',background_color:'#ffffff',
    fit_mode:'contain',show_cell_outline:false};
}
function notify(msg){
  clearTimeout(timer);$('toast').textContent=msg;$('toast').hidden=false;
  timer=setTimeout(()=>$('toast').hidden=true,3900);
}
function tab(key){
  for(const el of all('[data-tab]')){
    const active=key===el.dataset.tab;
    el.classList.toggle('active',active);$(el.dataset.tab).hidden=!active;
  }
  $('settings').scrollTop=0;
}
const current=()=>doc.slots[selected];
const snapshot=()=>JSON.stringify(doc);
const dirty=()=>saved!==snapshot();
function remember(before){
  if(before!==snapshot()){
    past.push({state:before,index:selected});if(past.length>60)past.shift();
    future=[];prune();
  }
}
function edit(fn){
  const before=snapshot();fn();remember(before);sync();
}
function travel(from,to){
  if(!from.length)return;
  to.push({state:snapshot(),index:selected});
  const prev=from.pop();doc=JSON.parse(prev.state);selected=Math.min(prev.index,doc.slots.length-1);
  marking=false;drag=null;sync();
}
function prune(){
  const used=new Set();
  const keep=s=>{used.add(s.path);used.add(s.nested_path)};
  doc.slots.forEach(keep);if(clipboard)keep(clipboard);
  for(const entry of [...past,...future])JSON.parse(entry.state).slots.forEach(keep);
  for(const id of assets.keys())if(!used.has(id))assets.delete(id);
}
function start(project,name,images){
  doc=project;title=name;assets=images;selected=0;view=0;marking=false;clipboard=null;
  past=[];future=[];drag=null;saved=snapshot();tab('layout');sync();
}
function allowsReset(){return !dirty()||confirm('当前修改尚未保存，确定放弃并继续吗？')}
function grid(axis,index,delta){
  const r=axis==='row', count=r?doc.rows:doc.columns;
  if(count+delta<1||count+delta>20)return notify('行列数范围为 1 到 20');
  edit(()=>{
    const lines=Array.from({length:doc.rows},(_,i)=>doc.slots.slice(i*doc.columns,(i+1)*doc.columns));
    const change=(arr,...items)=>delta<0?arr.splice(index,-delta):arr.splice(index,0,...items);
    change(r?doc.row_labels:doc.column_labels,...Array(Math.max(0,delta)).fill(''));
    if(r)change(lines,...Array.from({length:delta},()=>Array.from({length:doc.columns},slot)));
    else lines.forEach(line=>change(line,...Array.from({length:delta},slot)));
    const row=Math.floor(selected/doc.columns), col=selected%doc.columns;
    doc.slots=lines.flat();doc.rows=lines.length;doc.columns=lines[0].length;
    selected=Math.min(r&&delta===1?index:row,doc.rows-1)*doc.columns+Math.min(!r&&delta===1?index:col,doc.columns-1);
  });
}
function measure(){
  const d=doc, dx=d.cell_width+d.horizontal_gap,dy=d.cell_height+d.vertical_gap;
  const h=dy*d.rows-d.vertical_gap;
  return {w:d.row_label_width+dx*d.columns-d.horizontal_gap+d.right_margin,h:d.top_margin+h+d.bottom_label_height,
    dx,dy,y:d.top_margin+(d.column_label_position==='top'?d.bottom_label_height:0),
    ty:d.top_margin+(d.column_label_position==='top'?0:h)};
}
function cell(i,m=measure()){
  return [doc.row_label_width+i%doc.columns*m.dx,m.y+Math.floor(i/doc.columns)*m.dy,doc.cell_width,doc.cell_height];
}
function split(rect,s){
  if(!s.nested_enabled||!s.nested_path)return [rect,null];
  let [x,y,w,h]=rect;
  const p=s.nested_position,g=Math.min(s.nested_gap,Math.min(w,h)*.42),q=s.nested_ratio;
  if(p.includes('_')){
    const a=(w-2*g)*q,b=(h-2*g)*q;
    return [rect,[x+(p.includes('left')?g:w-g-a),y+(p.includes('top')?g:h-g-b),a,b]];
  }
  if(p==='left'||p==='right'){
    const a=(w-g)*q,b=w-g-a;
    return [[x+(p==='left'?a+g:0),y,b,h],[x+(p==='right'?b+g:0),y,a,h]];
  }
  const a=(h-g)*q,b=h-g-a;
  return [[x,y+(p==='top'?a+g:0),w,b],[x,y+(p==='bottom'?b+g:0),w,a]];
}
function mapping(rect,img,s,nested=false){
  const [x,y,w,h]=rect,W=img.width,H=img.height,mode=nested?'cover':doc.fit_mode;
  let source=[0,0,W,H],dest=rect;
  if(mode==='contain'){
    const k=Math.min(w/W,h/H);
    dest=[x+(w-W*k)/2,y+(h-H*k)/2,W*k,H*k];
  }else if(mode==='cover'){
    const key=nested?'nested_':'',k=Math.max(w/W,h/H)*s[key+'zoom'];
    source=[(W-w/k)*(1+s[key+'offset_x'])/2,(H-h/k)*(1+s[key+'offset_y'])/2,w/k,h/k];
  }
  return {source,dest};
}
function magnify(c,rect,img,s,map){
  const [x,y,w,h]=rect,[a,b,W,H]=map.dest,[u,v,U,V]=map.source;
  const l=Math.max(a,x+s.magnifier_x*w),t=Math.max(b,y+s.magnifier_y*h);
  const sw=Math.min(a+W,x+(s.magnifier_x+s.magnifier_width)*w)-l;
  const sh=Math.min(b+H,y+(s.magnifier_y+s.magnifier_height)*h)-t;
  if(sw<2||sh<2)return;
  const pos=s.magnifier_position,pad=Math.max(6,Math.min(w,h)*.025);
  const iw=Math.min(Math.max(36,w*s.magnifier_size),h*.48*sw/sh),ih=iw*sh/sw;
  const ix=x+(pos.includes('left')?pad:w-iw-pad),iy=y+(pos.includes('top')?pad:h-ih-pad);
  c.strokeStyle='#ff3b30';c.lineWidth=Math.max(2,Math.min(w,h)/120);
  c.strokeRect(l,t,sw,sh);c.fillStyle='white';c.fillRect(ix,iy,iw,ih);
  c.drawImage(img,u+(l-a)/W*U,v+(t-b)/H*V,sw/W*U,sh/H*V,ix,iy,iw,ih);
  c.strokeRect(ix,iy,iw,ih);c.beginPath();c.moveTo(l+sw,t);c.lineTo(ix,iy+ih);c.lineTo(l+sw,t+sh);c.stroke();
}
function caption(c,text,row,box){
  if(!text||box[2]<=0||box[3]<=0)return;
  const [x,y,w,h]=box,pre=row?'row_':'column_',size=doc[pre+'font_size']*4/3;
  const family=/[\u3400-\u9fff]/.test(text)?doc.chinese_font_family:doc.english_font_family;
  c.save();c.beginPath();c.rect(...box);c.clip();c.fillStyle=doc.text_color;
  c.font=(doc[pre+'font_italic']?'italic ':'')+(doc[pre+'font_bold']?'bold ':'')+size+'px "'+family.replace(/["\\]/g,'')+'", serif';
  c.textBaseline='middle';c.textAlign=row?'right':'center';
  const lines=[];
  for(const part of text.split('\n')){
    let line='';
    for(const word of part.split(' ')){
      const next=line?line+' '+word:word;
      if(line&&c.measureText(next).width>w){lines.push(line);line=word}else line=next;
    }
    lines.push(line);
  }
  const lh=Math.min(size*1.14,h/lines.length);
  lines.forEach((line,i)=>c.fillText(line,row?x+w:x+w/2,y+h/2+(i-(lines.length-1)/2)*lh,w));
  c.restore();
}
function render(c,preview){
  const m=measure();
  c.fillStyle=doc.background_color;c.fillRect(0,0,m.w,m.h);
  c.imageSmoothingQuality='high';
  for(const [i,s] of doc.slots.entries()){
    const rect=cell(i,m),[x,y,w,h]=rect,[main,sub]=split(rect,s),img=assets.get(s.path)?.img;
    c.save();c.beginPath();c.rect(...rect);c.clip();
    if(img){
      const map=mapping(main,img,s);c.drawImage(img,...map.source,...map.dest);
      if(sub){
        const other=assets.get(s.nested_path)?.img;
        if(other){
          c.drawImage(other,...mapping(sub,other,s,true).source,...sub);
          if(s.nested_border){c.strokeStyle='#30343b';c.lineWidth=1.5;c.strokeRect(...sub)}
        }
      }
      if(s.magnifier_enabled)magnify(c,main,img,s,map);
    }else if(preview){
      c.fillStyle=s.path?'#ffefe7':'#f2f6f8';c.fillRect(...rect);
      c.fillStyle=s.path?'#a44725':'#718795';c.textAlign='center';c.textBaseline='middle';
      c.font=Math.min(21,w/7)+'px sans-serif';c.fillText(s.path?'待匹配图片':'+  添加图片',x+w/2,y+h/2,w);
    }
    if(doc.show_cell_outline){c.strokeStyle='#8b949e';c.lineWidth=1;c.strokeRect(x+.5,y+.5,w-1,h-1)}
    if(preview&&i===selected){
      c.lineWidth=Math.max(2,2.5*m.w/canvas.clientWidth);c.strokeStyle=marking?'#e04935':'#079587';
      const b=c.lineWidth/2;c.strokeRect(x+b,y+b,w-2*b,h-2*b);
      if(drag?.box)c.strokeRect(...drag.box);
    }
    c.restore();
  }
  doc.column_labels.forEach((t,i)=>caption(c,t,false,[cell(i,m)[0],m.ty,doc.cell_width,doc.bottom_label_height]));
  doc.row_labels.forEach((t,i)=>caption(c,t,true,[12,m.y+m.dy*i,doc.row_label_width-28,doc.cell_height]));
}
function draw(){
  const m=measure(),pad=innerWidth<=760?24:56;
  const k=view||Math.max(.001,Math.min((stage.clientWidth-pad)/m.w,(stage.clientHeight-pad)/m.h,1.6));
  const ratio=Math.min(Math.max(.02,k)*devicePixelRatio,5000/Math.max(m.w,m.h),Math.sqrt(11000000/(m.w*m.h)));
  canvas.width=Math.max(1,Math.round(m.w*ratio));canvas.height=Math.max(1,Math.round(m.h*ratio));
  canvas.style.width=Math.round(m.w*k)+'px';canvas.style.height=Math.round(m.h*k)+'px';
  const c=canvas.getContext('2d');c.scale(canvas.width/m.w,canvas.height/m.h);render(c,true);
  $('fit').textContent=view?Math.round(k*100)+'%':'适应';
  $('size').textContent=m.w+' × '+m.h+' px';
  $('name').textContent=title+(dirty()?' · 未保存':'');
  canvas.style.touchAction=marking||doc.fit_mode==='cover'&&current().path?'none':'pan-x pan-y pinch-zoom';
}

function sync(){
  $('rows').value=doc.rows;$('columns').value=doc.columns;
  for(const el of all('[data-p],[data-s]')){
    const value=el.dataset.p?doc[el.dataset.p]:current()[el.dataset.s];
    if(el.type==='checkbox')el.checked=value;else el.value=value;
  }
  for(const [container,key] of [['cols','column_labels'],['rowNames','row_labels']]){
    $(container).replaceChildren();
    doc[key].forEach((name,i)=>{
      const l=document.createElement('label'),input=document.createElement('input');
      l.textContent=String(i+1);input.value=name.replace(/\n/g,' / ');input.maxLength=250;
      input.placeholder=(key==='row_labels'?'行':'列')+'标题';
      input.onfocus=()=>input.initial=snapshot();
      input.oninput=()=>{
        doc[key][i]=input.value.replace(/ \/ /g,'\n');
        if(input.value&&key==='row_labels'&&doc.row_label_width<56)doc.row_label_width=130;
        if(input.value&&key==='column_labels'&&!doc.bottom_label_height)doc.bottom_label_height=55;
        draw();
      };
      input.onchange=()=>{remember(input.initial);buttons();for(const k of ['row_label_width','bottom_label_height'])document.querySelector('[data-p="'+k+'"]').value=doc[k]};
      l.append(input);$(container).append(l);
    });
  }
  $('where').textContent='第 '+(1+Math.floor(selected/doc.columns))+' 行 · 第 '+(1+selected%doc.columns)+' 列';
  $('source').textContent=base(current().path)||'选中空格，导入一张图片';
  $('imageTools').disabled=!assets.has(current().path);
  $('cropHint').hidden=doc.fit_mode==='cover';
  document.querySelector('[data-s="zoom"]').disabled=doc.fit_mode!=='cover';
  $('mark').textContent=marking?'取消框选':'框选区域';
  const n=missing().length;
  $('notice').hidden=!n;$('warning').textContent='有 '+n+' 张图待匹配';
  $('folder').hidden=!('webkitdirectory' in $('dir'));
  buttons();draw();
}
function buttons(){
  $('undo').disabled=!past.length;$('redo').disabled=!future.length;
  $('delrow').disabled=doc.rows<=1;$('delcol').disabled=doc.columns<=1;
  for(const id of ['cut','copy','clear'])$(id).disabled=!current().path;
  $('paste').disabled=!clipboard;
}
function scoped(fn){
  const scope=$('scope').value,n=doc.columns;
  doc.slots.forEach((s,i)=>{
    if(selected===i||s.path&&(scope==='all'||scope==='row'&&Math.floor(i/n)===Math.floor(selected/n)||scope==='col'&&i%n===selected%n))fn(s);
  });
}
for(const el of all('[data-p],[data-s]')){
  const key=el.dataset.p||el.dataset.s;
  const change=()=>{
    const value=el.type==='checkbox'?el.checked:['range','number'].includes(el.type)?clamp(Number(el.value),+el.min,+el.max):el.value;
    if(el.dataset.p)doc[key]=el.type==='number'?Math.round(value):value;
    else if(key.startsWith('magnifier'))scoped(s=>s[key]=value);
    else current()[key]=value;
    if(doc.row_labels.some(Boolean)&&doc.row_label_width<56)doc.row_label_width=56;
  };
  if(el.type==='range'||el.type==='color'){
    el.oninput=()=>{el.before??=snapshot();change();draw()};
  }
  el.onchange=()=>{const old=el.before??snapshot();el.before=null;change();remember(old);sync()};
}
for(const el of all('[data-tab]'))el.onclick=()=>tab(el.dataset.tab);
for(const id of ['rows','columns'])$(id).onchange=()=>{
  const count=doc[id],n=clamp(Math.round(+$(id).value),1,20);
  if(n<count&&!confirm('缩小网格会移除末尾的图片，可以撤销。继续吗？'))return sync();
  const before=selected,cols=doc.columns;
  grid(id==='rows'?'row':'col',Math.min(n,count),n-count);
  selected=Math.min(Math.floor(before/cols),doc.rows-1)*doc.columns+Math.min(before%cols,doc.columns-1);
  sync();
};
for(const id of ['row','col','up','left','delrow','delcol'])$(id).onclick=()=>{
  const r=['row','up','delrow'].includes(id);
  const i=r?Math.floor(selected/doc.columns):selected%doc.columns;
  grid(r?'row':'col',i+Number(id==='row'||id==='col'),id.startsWith('del')?-1:1);
};
$('undo').onclick=()=>travel(past,future);
$('redo').onclick=()=>travel(future,past);
$('clear').onclick=()=>edit(()=>doc.slots[selected]=slot());
$('copy').onclick=()=>{clipboard=copy(current());buttons();notify('已复制单元格')};
$('cut').onclick=()=>{$('copy').click();$('clear').click()};
$('paste').onclick=()=>edit(()=>doc.slots[selected]=copy(clipboard));
$('reset').onclick=()=>edit(()=>Object.assign(current(),{zoom:1,offset_x:0,offset_y:0}));
$('unnest').onclick=()=>edit(()=>Object.assign(current(),{nested_enabled:false,nested_path:''}));
$('mark').onclick=()=>{marking=!marking;sync();if(marking)notify('在图片上拖出需要放大的矩形')};
$('unmark').onclick=()=>{marking=false;edit(()=>scoped(s=>s.magnifier_enabled=false))};
$('fit').onclick=()=>{view=0;draw()};
for(const id of ['plus','minus'])$(id).onclick=()=>{
  view=clamp(canvas.clientWidth/measure().w*(id==='plus'?1.25:.8),.01,4);draw();
};
$('help').onclick=()=>$('guide').showModal();
$('new').onclick=()=>{if(allowsReset())start(blank(),'未命名工程',new Map())};
function point(e){
  const b=canvas.getBoundingClientRect(),m=measure();
  return [(e.clientX-b.left)*m.w/b.width,(e.clientY-b.top)*m.h/b.height];
}
function hit([x,y]){
  const m=measure(),col=Math.floor((x-doc.row_label_width)/m.dx),row=Math.floor((y-m.y)/m.dy);
  if(col>=0&&col<doc.columns&&x-cell(col)[0]<doc.cell_width){
    if(y>=m.ty&&y<m.ty+doc.bottom_label_height)return {key:'cols',i:col};
    if(row>=0&&row<doc.rows&&y-(m.y+m.dy*row)<doc.cell_height)return {i:row*doc.columns+col};
  }else if(x<doc.row_label_width&&row>=0&&row<doc.rows)return {key:'rowNames',i:row};
  return {};
}
canvas.onpointerdown=e=>{
  if(e.button||!e.isPrimary||busy)return;
  const p=point(e),{i,key}=hit(p);if(i===undefined)return;
  if(key){
    tab('type');const el=$(key).querySelectorAll('input')[i];el.focus();el.select();return;
  }
  selected=i;sync();canvas.focus({preventScroll:true});
  canvas.setPointerCapture(e.pointerId);
  drag={p,id:e.pointerId,before:snapshot(),old:copy(current()),rect:split(cell(i),current())[0]};
};
canvas.onpointermove=e=>{
  if(!drag||drag.id!==e.pointerId)return;
  const [x,y]=point(e),[a,b]=drag.p,[l,t,w,h]=drag.rect;
  const img=assets.get(current().path)?.img;
  if(!img)return;
  if(marking){
    const X=v=>clamp(v,l,l+w),Y=v=>clamp(v,t,t+h);
    drag.box=[Math.min(X(x),X(a)),Math.min(Y(y),Y(b)),Math.abs(X(x)-X(a)),Math.abs(Y(y)-Y(b))];
  }else if(doc.fit_mode==='cover'){
    const k=Math.max(w/img.width,h/img.height)*current().zoom;
    current().offset_x=clamp(drag.old.offset_x-2*(x-a)/Math.max(1,img.width*k-w),-1,1);
    current().offset_y=clamp(drag.old.offset_y-2*(y-b)/Math.max(1,img.height*k-h),-1,1);
  }else return;
  draw();
};
canvas.onpointerup=e=>{
  if(!drag||drag.id!==e.pointerId)return;
  const d=drag;drag=null;
  if(d.box&&d.box[2]>=3&&d.box[3]>=3){
    const [x,y,w,h]=d.rect,[a,b,W,H]=d.box;
    scoped(s=>Object.assign(s,{magnifier_enabled:true,magnifier_x:(a-x)/w,magnifier_y:(b-y)/h,
      magnifier_width:W/w,magnifier_height:H/h,magnifier_size:current().magnifier_size,magnifier_position:current().magnifier_position}));
    marking=false;
  }
  remember(d.before);sync();
  if(!current().path&&!marking)choose('one');
};
canvas.onpointercancel=()=>{if(drag){doc=JSON.parse(drag.before);drag=null;sync()}};
canvas.ondblclick=e=>{if(hit(point(e)).i!==undefined&&current().path)choose('one')};
document.addEventListener('keydown',e=>{
  if(busy||document.querySelector('dialog[open]')||e.target.matches('input,select,textarea'))return;
  const key=e.key.toLowerCase(),ctrl=e.ctrlKey||e.metaKey;
  const action=ctrl?({c:'copy',x:'cut',v:'paste',z:e.shiftKey?'redo':'undo',y:'redo',s:'save',o:'open',e:'export',i:'add'})[key]:({delete:'clear',backspace:'clear'})[key];
  if(action){
    if(key==='v'&&!clipboard)return;
    e.preventDefault();$(action).click();return;
  }
  const step={arrowup:-doc.columns,arrowdown:doc.columns,arrowright:1,arrowleft:-1}[key];
  if(step){e.preventDefault();selected=clamp(selected+step,0,doc.slots.length-1);sync()}
  if(key==='escape'){marking=false;sync()}
});
document.addEventListener('paste',e=>{
  if(!e.target.matches('input,textarea')&&e.clipboardData.files.length)run(()=>importFiles([...e.clipboardData.files],'one'));
});
window.onbeforeunload=e=>{if(dirty()){e.preventDefault();e.returnValue=''}};
new ResizeObserver(()=>{if(doc&&stage.clientWidth>60&&stage.clientHeight>60)draw()}).observe(stage);

const keys=['path','nested_path'];
function references(d=doc){return [...new Set(d.slots.flatMap(s=>keys.map(k=>s[k])).filter(Boolean))]}
function missing(){return references().filter(k=>!assets.has(k))}
async function run(fn){
  if(busy)return;
  busy=true;document.querySelector('main').inert=true;
  try{await fn()}catch(e){notify(e.message||'操作失败，请核对输入文件');console.error(e)}
  finally{busy=false;document.querySelector('main').inert=false}
}
function decode(url){
  return new Promise((ok,fail)=>{
    const img=new Image();
    img.onload=()=>ok(img);
    img.onerror=()=>fail(new Error('图片解码失败，请使用 PNG、JPEG 或 WebP'));
    img.src=url;
  });
}
async function loadImage(file){
  const url=URL.createObjectURL(file);
  try{return {img:await decode(url),file}}finally{URL.revokeObjectURL(url)}
}
function bytes(file){
  return new Promise((ok,fail)=>{
    const reader=new FileReader();
    reader.onload=()=>ok(reader.result.split(',')[1]);reader.onerror=()=>fail(reader.error);
    reader.readAsDataURL(file);
  });
}
function fileId(name){return 'assets/'+(++sequence).toString().padStart(4,'0')+'-'+base(name).replace(/^[0-9]{4}-/,'')}
function normalize(raw){
  if(!raw||!Array.isArray(raw.slots)||![raw.rows,raw.columns].every(n=>Number.isInteger(n)&&n>=1&&n<=20))
    throw new Error('请选择有效的 .sfig 工程，网格最多 20 × 20');
  function read(defaults,source){
    for(const [k,v] of Object.entries(defaults)){
      const val=source?.[k];
      if(typeof v===typeof val&&['string','boolean','number'].includes(typeof v)&&
        (typeof v!=='number'||Number.isFinite(val)))defaults[k]=val;
    }
    return defaults;
  }
  const d=read(blank(),raw);
  if(!raw.column_label_position)d.column_label_position='bottom';
  for(const [key,n] of [['row_labels',d.rows],['column_labels',d.columns]]){
    d[key]=Array.from({length:n},(_,i)=>String(raw[key]?.[i]??'').slice(0,500));
  }
  for(const el of all('[type=number][data-p]'))d[el.dataset.p]=clamp(Math.round(d[el.dataset.p]),+el.min,+el.max);
  if(d.row_labels.some(Boolean)&&d.row_label_width<56)d.row_label_width=180;
  d.slots=Array.from({length:d.rows*d.columns},(_,i)=>{
    const s=read(slot(),raw.slots[i]);
    for(const el of all('[data-s][min]'))s[el.dataset.s]=clamp(s[el.dataset.s],+el.min,+el.max);
    for(const k of ['offset_x','offset_y'])s[k]=clamp(s[k],-1,1);
    for(const k of ['x','y','width','height'])s['magnifier_'+k]=clamp(s['magnifier_'+k],0,1);
    return s;
  });
  return d;
}
async function openProject(file){
  if(!file||!allowsReset())return;
  let raw;
  try{raw=JSON.parse(await file.text())}catch{throw new Error('无法解析工程，请检查 .sfig 文件')}
  const d=normalize(raw),images=new Map();
  if(raw.embedded_images){
    for(const id of references(d)){
      const text=Object.hasOwn(raw.embedded_images,id)?raw.embedded_images[id]:null;
      if(typeof text!=='string')continue;
      const bin=atob(text),data=new Uint8Array(bin.length);
      for(let i=0;i<bin.length;i++)data[i]=bin.charCodeAt(i);
      try{images.set(id,await loadImage(new Blob([data])))}catch{ /* let the user relink */ }
    }
  }
  start(d,file.name.replace(/\.(sfig|json)$/i,''),images);
  if(missing().length)notify('请选择原图片或素材目录，按文件名与路径匹配');
}
async function relink(files){
  const paths=missing(),used=new Set(),updates=new Map();
  const parts=p=>p.toLowerCase().split(/[\\/]/).reverse();
  function rank(a,b){
    const A=parts(a),B=parts(b);let n=0;
    while(n<A.length&&n<B.length&&A[n]===B[n])n++;
    return n;
  }
  let matched=0;
  for(const path of paths){
    const matches=files.map(file=>({file,n:rank(path,file.webkitRelativePath||file.name)}))
      .filter(p=>p.n).sort((a,b)=>b.n-a.n);
    if(!matches.length||matches[0].n===matches[1]?.n)continue;
    const {file,n}=matches[0];
    if(used.has(file)||paths.some(p=>p!==path&&rank(p,file.webkitRelativePath||file.name)>=n))continue;
    try{
      updates.set(path,await loadImage(file));used.add(file);matched++;
    }catch{ /* keep unresolved */ }
  }
  for(const [path,img] of updates)assets.set(path,img);
  if(matched)saved='';
  sync();notify('已匹配 '+matched+' 张，剩余 '+missing().length+' 张。重名时请选目录或逐格替换。');
}
async function importFiles(files,mode,startIndex=selected){
  if(!files.length)return;
  if(mode==='link')return relink(files);
  const batch=mode==='batch',index=startIndex;
  if(batch&&files.length>doc.slots.length-index){
    if(files.length+index>20*doc.columns)throw new Error('图片过多，请增加列数后再导入');
    if(!confirm('从选中格开始依次填入，剩余空间不足，是否自动增加行？'))return;
  }else if(batch&&files.length>1&&doc.slots.slice(index,index+files.length).some(s=>s.path)&&!confirm('将从选中格开始替换 '+files.length+' 张图片，继续吗？'))return;
  const added=[];
  for(const file of batch?files:files.slice(0,1)){
    const item=await loadImage(file);
    let id;
    do{id=fileId(file.name)}while(assets.has(id)||references().includes(id));
    added.push([id,item]);
  }
  edit(()=>{
    for(const [id,item] of added)assets.set(id,item);
    if(mode==='nest'){
      Object.assign(doc.slots[index],{nested_enabled:true,nested_path:added[0][0]});
      return;
    }
    while(index+added.length>doc.slots.length){
      doc.rows++;doc.row_labels.push('');doc.slots.push(...Array.from({length:doc.columns},slot));
    }
    added.forEach(([path],j)=>doc.slots[index+j]={...slot(),path});
    selected=index;
  });
  notify('已导入 '+added.length+' 张图片');
}
function choose(mode){
  $('files').multiple=['batch','link'].includes(mode);
  $('files').onchange=()=>run(()=>importFiles([...$('files').files],mode));
  $('files').value='';$('files').click();
}
for(const [id,mode] of Object.entries({add:'batch',replace:'one',link:'link',nest:'nest'}))$(id).onclick=()=>choose(mode);
$('folder').onclick=()=>{$('dir').value='';$('dir').click()};
$('dir').onchange=()=>run(()=>relink([...$('dir').files]));
$('open').onclick=()=>{$('project').value='';$('project').click()};
$('project').onchange=()=>run(()=>openProject($('project').files[0]));
stage.ondragover=e=>{e.preventDefault();stage.classList.add('over')};
stage.ondragleave=()=>stage.classList.remove('over');
stage.ondrop=e=>{
  e.preventDefault();stage.classList.remove('over');
  const files=[...e.dataTransfer.files],target=hit(point(e));
  if(files.length===1&&/\.(sfig|json)$/i.test(files[0].name))run(()=>openProject(files[0]));
  else run(()=>importFiles(files,'batch',target.key?selected:target.i??selected));
};
function download(blob,name){
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
}
function complete(){
  if(missing().length)throw new Error('请先匹配缺失的图片，或清空缺图单元格');
}
$('save').onclick=()=>run(async()=>{
  complete();
  const result=copy(doc),images={},names=new Map();
  for(const id of references()){
    const name='assets/'+String(names.size+1).padStart(4,'0')+'-'+base(id).replace(/^[0-9]{4}-/,'');
    names.set(id,name);
    const asset=assets.get(id);
    images[name]=asset.data||await bytes(asset.file);
  }
  for(const s of result.slots)for(const k of keys)if(s[k])s[k]=names.get(s[k]);
  result.embedded_images=images;
  download(new Blob([JSON.stringify(result)],{type:'application/json'}),title+'.sfig');
  saved=snapshot();draw();notify('已生成含图工程，请保留下载的 .sfig 文件');
});
function dimensions(){
  const m=measure(),k=+$('scale').value;
  return [Math.round(m.w*k),Math.round(m.h*k)];
}
$('scale').onchange=()=>$('resolution').textContent=dimensions().join(' × ')+' px';
$('export').onclick=()=>{
  if(missing().length)return notify('请先匹配缺失图片或清空对应单元格');
  $('scale').onchange();$('output').showModal();
};
$('download').onclick=()=>run(async()=>{
  $('output').close();complete();
  const [w,h]=dimensions(),format=$('format').value;
  if(w*h>64000000||Math.max(w,h)>16384)throw new Error('画布超出导出上限，请降低倍率或缩小网格');
  const out=document.createElement('canvas');out.width=w;out.height=h;
  try{
    const c=out.getContext('2d'),m=measure();
    c.scale(w/m.w,h/m.h);render(c,false);
    const blob=await new Promise(resolve=>out.toBlob(resolve,'image/'+format,.95));
    if(!blob)throw new Error();
    download(blob,title+(format==='jpeg'?'.jpg':'.png'));
    notify('已生成 '+w+' × '+h+' 图片');
  }catch{throw new Error('浏览器内存或画布受限，请降低倍率再试')}
  finally{out.width=out.height=1}
});

// Deterministic illustrations only. No experiments or private data are bundled.
function demo(){
  const d=blank(),images=new Map();
  d.column_labels=['Noisy','Quantized','Reference'];
  for(let i=0;i<6;i++){
    const panel=document.createElement('canvas'),w=panel.width=680,h=panel.height=488;
    const c=panel.getContext('2d'),buffer=c.createImageData(w,h),data=buffer.data;
    const palette=[[13,22,59],[30,56,115],[25,130,163],[78,201,188],[244,232,152],[255,149,81],[189,47,66]];
    let seed=1234;
    const random=()=>((seed=seed*16807%2147483647)/2147483647);
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      let a=(x-w/2)/h,b=y/h-.5;
      if(i>=3){a-=.11;b+=.05}
      let r=Math.hypot(a,b),theta=Math.atan2(b,a);
      const wave=i<3?theta*3+11*r+2*Math.sin(4*a):theta*2-13*r+Math.sin(5*b);
      let z=Math.exp(-3.5*r*r)*(.63+.31*Math.cos(wave)+.12*Math.sin(28*r+3*Math.cos(wave)));
      z+=.075*Math.sin(39*r+2*Math.sin(wave))+Math.exp(-110*r*r)*.25;
      if(i%3===0)z+=(random()-.5)*.31;
      if(i%3===1)z=Math.round(z*13)/13;
      const u=clamp(z*6,0,5.999),j=Math.floor(u),k=(y*w+x)*4;
      for(let channel=0;channel<3;channel++)data[k+channel]=palette[j][channel]*(1-u+j)+palette[j+1][channel]*(u-j);
      data[k+3]=255;
    }
    c.putImageData(buffer,0,0);
    const id='demo-'+(i+1)+'.png';
    d.slots[i].path=id;images.set(id,{img:panel,data:panel.toDataURL().split(',')[1]});
  }
  start(d,'示例 · 合成标量场',images);
}
$('demo').onclick=()=>{if(allowsReset())demo()};
demo();

function showStarPrompt(){
  const prompt=$('starPrompt');
  if(!prompt?.showModal)return;
  const key='ResearchFigureMaker.starPromptSeen';
  try{
    if(localStorage.getItem(key))return;
    localStorage.setItem(key,'1');
  }catch{
    // If storage is blocked, skip the invitation instead of showing it on every visit.
    return;
  }
  $('starVisit').addEventListener('click',()=>prompt.close());
  prompt.addEventListener('click',event=>{
    if(event.target!==prompt)return;
    const rect=prompt.getBoundingClientRect();
    if(event.clientX<rect.left||event.clientX>rect.right||
       event.clientY<rect.top||event.clientY>rect.bottom)prompt.close();
  });
  prompt.showModal();
}
showStarPrompt();

// Public Web Analytics site tag only. Never run in local files, previews or forks.
function startPageAnalytics(){
  const siteTag='d7f64177bc4f45968ce8e428304ffe5f';
  if(location.origin!=='https://xhowdonewd.github.io' ||
     !['/ResearchFigureMaker/','/ResearchFigureMaker/index.html'].includes(location.pathname) ||
     !/^[a-f0-9]{32}$/i.test(siteTag))return;
  const notice=$('analyticsNotice');
  if(notice)notice.hidden=false;
  const beacon=document.createElement('script');
  beacon.src='https://static.cloudflareinsights.com/beacon.min.js';
  beacon.type='module';
  beacon.dataset.cfBeacon=JSON.stringify({token:siteTag,spa:false});
  document.body.append(beacon);
}
startPageAnalytics();

