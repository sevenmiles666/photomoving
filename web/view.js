import { scenePlayer } from './scene.js';
const $ = id => document.getElementById(id);
const desktop = location.pathname.startsWith('/wallpaper/');
if (desktop) document.body.className = 'wallpaper';
async function start() {
  const id = location.pathname.split('/').pop();
  if (!/^[a-f0-9]{32}$/.test(id)) throw Error('作品不存在。');
  const root = '/api/cards/' + id, response = await fetch(root);
  if (!response.ok) throw Error('作品不存在。');
  const card = await response.json();
  $('still').src = root + '/photo.jpg';
  if (!desktop && new URLSearchParams(location.search).get('template') === 'postcard') {
    $('note').hidden = false;
    $('note-place').textContent = card.location;
    $('note-place').hidden = !card.location;
    $('note-words').textContent = card.caption;
  }
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
    await $('still').decode();
    if (desktop) window.wallpaperPointer = () => {};
    $('notice').textContent = '静态观看'; return;
  }
  try {
    window.scenePlayer = await scenePlayer($('surface'),root,card,{desktop,onState:() => $('notice').textContent = '静态观看'});
    const query = new URLSearchParams(location.search);
    const strength = Number(query.get('strength') ?? card.settings?.strength ?? 0.4);
    window.scenePlayer.update({
      strength: Number.isFinite(strength) ? Math.max(.2, Math.min(1.3, strength)) : .4,
      soft: query.has('soft') ? query.get('soft') === '1' : card.settings?.soft === true
    });
    $('notice').textContent = '左右移动鼠标或拖动照片。';
  } catch {
    await $('still').decode();
    if (desktop) window.wallpaperPointer = () => {};
    $('notice').textContent = '图形加速不可用，当前为静态照片。';
  }
}
start().catch(e => $('notice').textContent = e.message);
