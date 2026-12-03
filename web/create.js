import { scenePlayer } from './scene.js';
import { loadImage } from './parallax.js';
const $ = id => document.getElementById(id);
let pending = null, current = null, player = null, busy = false, objectUrl = null;
const presets = [0.2, 0.4, 0.65];
let preferredStrength = 0.4;
try {
  const saved = Number(localStorage.getItem('scene-window-strength'));
  if (presets.includes(saved)) preferredStrength = saved;
} catch {}
const state = { strength: preferredStrength, original: false, soft: false, paused: false, focus: null };
let settingsQueue = Promise.resolve();
$('strength').value = String(state.strength);
function notice(text) { $('notice').textContent = text; }
async function api(path, data) {
  const r = await fetch(path, { method: data === undefined ? 'GET' : 'POST', headers: data === undefined ? {} : {'Content-Type':'application/json'}, body: data === undefined ? undefined : JSON.stringify(data) });
  const value = await r.json();
  if (!r.ok) throw Error(value.error || '操作没有完成。');
  return value;
}
function reset() {
  player?.destroy(); player = null;
  $('surface').hidden = true; $('still').hidden = false;
  $('controls').hidden = true; $('extras').hidden = true;
  $('preview-label').hidden = false; $('generate').hidden = false;
  Object.assign(state, { original: false, focus: null, paused: false });
  $('original').setAttribute('aria-pressed', 'false'); $('pause').textContent = '暂停';
}
$('photo').addEventListener('change', () => {
  const file = $('photo').files[0];
  if (!file) return;
  if (file.size > 15*1024*1024) { notice('照片需在 15 MB 以内。'); return; }
  if (objectUrl) URL.revokeObjectURL(objectUrl);
  objectUrl = URL.createObjectURL(file); pending = file; reset();
  $('still').src = objectUrl; notice('照片已选好，生成后可预览和设置桌面。');
});
$('sample').addEventListener('click', () => {
  pending = 'sample'; reset(); $('still').src = '/sample.jpg'; $('generate').click();
});
function encode(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1]);
    reader.onerror = reject; reader.readAsDataURL(file);
  });
}
$('generate').addEventListener('click', async () => {
  if (!pending || busy) return;
  busy = true;
  for (const id of ['generate','photo','sample']) $(id).disabled = true;
  notice('正在估计深度并补全遮挡背景…');
  try {
    const payload = pending === 'sample' ? {sample:true} : {photo:await encode(pending)};
    const result = await api('/api/cards',payload);
    await openScene(result.path.split('/').pop()); await library();
  } catch (e) { notice(e.message || '生成失败，请换一张照片重试。'); }
  finally {
    busy = false;
    for (const id of ['generate','photo','sample']) $(id).disabled = false;
  }
});
async function openScene(id) {
  player?.destroy(); player = null; current = id;
  const root = '/api/cards/' + id, card = await api(root);
  const saved = card.settings || {};
  Object.assign(state, {
    strength: presets.includes(saved.strength) ? saved.strength : preferredStrength,
    soft: saved.soft === true,
    original: false, focus: null, paused: false
  });
  $('strength').value = String(state.strength);
  $('soft').setAttribute('aria-pressed', String(state.soft));
  $('original').setAttribute('aria-pressed','false');
  $('pause').textContent = '暂停';
  $('focus').value = 'none';
  $('still').src = root + '/photo.jpg'; $('still').hidden = false;
  $('generate').hidden = true; $('preview-label').hidden = true; updatePreviewLink(false); $('open').textContent = '独立预览'; $('note-form').hidden = true;
  try {
    player = await scenePlayer($('surface'), root, card, { onState:() => notice('空间效果暂停，已显示原照片。') });
    player.update(state); $('controls').hidden = false; $('extras').hidden = false;
    document.body.classList.add('has-scene');
    notice(card.reason || '左右移动鼠标，看看近景与远景。');
  } catch { $('surface').hidden = true; notice('当前使用静态照片，图形加速不可用。'); }
  for (const item of $('items').children) item.setAttribute('aria-current',String(item.dataset.id === id));
}
function controls() {
  player?.update(state);
  $('original').setAttribute('aria-pressed',String(state.original));
  $('soft').setAttribute('aria-pressed',String(state.soft));
  $('pause').textContent = state.paused ? '继续' : '暂停';
  $('still').hidden = !state.original; $('surface').hidden = state.original;
  updatePreviewLink();
}
function updatePreviewLink(keepTemplate = true) {
  if (!current) return;
  const parameters = new URLSearchParams({strength: String(state.strength), soft: state.soft ? '1' : '0'});
  const oldLink = new URL($('open').href, location.href);
  if (keepTemplate && oldLink.searchParams.get('template') === 'postcard') parameters.set('template', 'postcard');
  $('open').href = '/p/' + current + '?' + parameters;
}
function saveSettings() {
  if (!current) return;
  const id = current;
  const settings = {strength: state.strength, soft: state.soft};
  settingsQueue = settingsQueue.catch(() => {}).then(async () => {
    await api('/api/cards/' + id + '/settings', settings);
    const desktop = await api('/api/desktop/status');
    if (desktop.running && desktop.url && new URL(desktop.url).pathname === '/wallpaper/' + id) {
      await api('/api/desktop', {id, ...settings});
    }
  }).catch(error => notice('设置未保存：' + error.message));
}
$('strength').addEventListener('change', () => {
  state.strength = Number($('strength').value);
  preferredStrength = state.strength;
  try { localStorage.setItem('scene-window-strength', String(state.strength)); } catch {}
  controls();
  saveSettings();
});
$('original').addEventListener('click', () => { state.original = !state.original; controls(); });
$('soft').addEventListener('click', () => { state.soft = !state.soft; controls(); saveSettings(); });
$('pause').addEventListener('click', () => { state.paused = !state.paused; controls(); });
$('focus').addEventListener('change', () => { if ($('focus').value === 'none') { state.focus = null; controls(); } });
$('scene').addEventListener('click', async event => {
  if ($('focus').value !== 'pick' || !current || !player) return;
  const image = await loadImage('/api/cards/' + current + '/depth.png');
  const box = $('scene').getBoundingClientRect(), w = image.width, h = image.height;
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
  const context = cv.getContext('2d'); context.drawImage(image,0,0);
  const displayRatio = box.width/box.height, ratio = w/h;
  const cropX = Math.min(1,displayRatio/ratio), cropY = Math.min(1,ratio/displayRatio);
  const u = .5 + ((event.clientX-box.left)/box.width-.5)*cropX*.91;
  const v = .5 + ((event.clientY-box.top)/box.height-.5)*cropY*.91;
  state.focus = context.getImageData(Math.min(w-1,Math.max(0,Math.floor(u*w))),Math.min(h-1,Math.max(0,Math.floor(v*h))),1,1).data[0]/255;
  controls();
});
async function library() {
  const {scenes} = await api('/api/scenes');
  $('items').replaceChildren(); $('empty').hidden = Boolean(scenes.length);
  $('count').textContent = scenes.length ? scenes.length + ' 个作品' : '保存在本机';
  for (const item of scenes) {
    const button = document.createElement('button'); button.className = 'piece'; button.dataset.id = item.id;
    button.setAttribute('aria-current',String(item.id === current));
    const image = document.createElement('img'); image.src = '/api/cards/' + item.id + '/photo.jpg';
    image.alt = '打开保存的壁纸'; image.loading = 'lazy';
    const label = document.createElement('span'); label.textContent = item.width + ' × ' + item.height;
    button.append(image,label); button.addEventListener('click',() => openScene(item.id).catch(e => notice(e.message)));
    $('items').append(button);
  }
}
$('desktop').addEventListener('click', async () => {
  if (!current) return;
  $('desktop').disabled = true;
  try { await api('/api/desktop',{id:current,strength:state.strength,soft:state.soft}); $('desktop-status').textContent = '正在连接 Windows 桌面…'; }
  catch (e) { $('desktop-status').textContent = e.message; }
  finally { $('desktop').disabled = false; }
});
$('stop').addEventListener('click', async () => {
  await api('/api/desktop/stop',{}); $('desktop-status').textContent = '正在退出桌面壁纸…';
});
async function desktopStatus() {
  try {
    const s = await api('/api/desktop/status'); $('stop').hidden = !s.running;
    $('desktop-status').textContent = s.error ? '桌面未启用：' + s.error : s.running ? (s.ready ? '桌面壁纸已启用。可在右下角托盘退出并恢复原桌面。' : '正在连接桌面…') : '';
  } catch {}
}
library().catch(e => notice(e.message)); setInterval(desktopStatus,1800);
$('postcard').addEventListener('click', () => { $('note-form').hidden = !$('note-form').hidden; });
$('note-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (!current) return;
  try {
    await api('/api/cards/' + current + '/note', {caption:$('note-words').value.trim(),location:$('note-place').value.trim()});
    updatePreviewLink();
    const link = new URL($('open').href);
    link.searchParams.set('template', 'postcard');
    $('open').href = link.href;
    $('open').textContent = '打开明信片';
    notice('明信片已保存，可从更多选项里打开。');
  } catch (error) { notice(error.message); }
});
