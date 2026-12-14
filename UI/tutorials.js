// Watch Tutorial: narrated walkthroughs made of real screenshots, with highlights and subtitles, in the
// chosen language. Loaded after app.js, which provides $, $$, esc and icon.
(() => {
  const lessons = window.TUTORIALS || [];
  const shots = window.TUTORIAL_SHOTS || {};
  const narration = window.TUTORIAL_AUDIO || {}; // { language: { lesson: { v, marks: [seconds each step starts] } } }
  const player = $('#player');
  const picture = $('#player-picture');
  const image = $('#player-image');
  const spot = $('#player-spot');
  const words = $('#player-words');
  const playButton = $('#player-play');
  const bar = $('#player-bar');
  const volume = $('#player-volume');
  const mute = $('#player-mute');
  const notice = $('#player-notice');
  const audio = new Audio();
  const VOLUME_KEY = 'taxsaathi-tutorial-volume';

  let queue = []; // lesson ids being played
  let at = 0; // which of them
  let step = -1;
  let playing = false;
  let failed = false; // the narration could not be loaded or played
  let frame = 0;

  const language = () => window.TUTORIAL_LANGUAGES.indexOf(currentLanguage());
  const lesson = () => lessons.find((item) => item.id === queue[at]);
  const track = () => narration[currentLanguage()]?.[queue[at]];
  // When each step begins in the recording, and how long the recording is.
  const starts = () => track()?.marks || [0];
  const length = () => (Number.isFinite(audio.duration) && audio.duration) || track()?.length || 0;

  function cards() {
    const i = language();
    const shot = (item) => `/static/tutorials/shots/${currentLanguage()}/${item.steps[0].shot}.jpg`;
    $('#tutorial-grid').innerHTML = lessons.map((item, n) => `<button type="button" class="card video-card rise" style="--i:${n}" data-lesson="${item.id}">
        <span class="thumb"><img src="${shot(item)}" alt="" loading="lazy">${icon('play_circle', 'thumb-play')}</span>
        <span class="video-title tutorial-text">${icon(item.icon)}<b>${n + 1}. ${esc(item.title[i])}</b></span>
      </button>`).join('');
  }

  function place(item) {
    const box = shots[currentLanguage()]?.[item.shot]?.[item.target];
    spot.hidden = !box;
    picture.style.transformOrigin = '50% 50%';
    picture.style.transform = 'none';
    if (!box) return;
    const [x, y, w, h] = box;
    Object.assign(spot.style, { left: `${x}%`, top: `${y}%`, width: `${w}%`, height: `${h}%` });
    // On a small screen the picture is tiny, so move in towards the part being talked about.
    if (picture.clientWidth < 600) {
      const zoom = Math.max(1, Math.min(2.2, 70 / Math.max(w, h)));
      const centre = (middle) => (zoom > 1 ? Math.max(0, Math.min(100, (middle * zoom - 50) / (zoom - 1))) : 50);
      picture.style.transformOrigin = `${centre(x + w / 2)}% ${centre(y + h / 2)}%`;
      picture.style.transform = `scale(${zoom})`;
    }
  }

  function draw(time = audio.currentTime) {
    let next = 0;
    starts().forEach((start, n) => { if (time >= start - 0.05) next = n; });
    next = Math.min(next, lesson().steps.length - 1);
    if (next !== step) {
      step = next;
      const item = lesson().steps[step];
      image.src = `/static/tutorials/shots/${currentLanguage()}/${item.shot}.jpg`;
      words.textContent = item.say[language()];
      image.alt = '';
      place(item);
      $('#player-count').textContent = `${step + 1} / ${lesson().steps.length}`;
    }
    bar.value = length() ? Math.min(1000, Math.round((time / length()) * 1000)) : 0;
  }

  const finished = () => audio.ended || (length() > 0 && audio.currentTime >= length() - 0.1);

  function button() {
    const [symbol, name] = playing ? ['pause', 'Pause'] : finished() ? ['replay', 'Replay'] : ['play_arrow', 'Play'];
    playButton.innerHTML = `${icon(symbol)}<span>${t(name)}</span>`;
  }

  function tick() {
    if (!playing) return;
    draw();
    frame = requestAnimationFrame(tick);
  }

  function fail() {
    failed = true;
    notice.hidden = false;
    pause();
  }

  function play() {
    if (failed) { retry(); return; }
    if (finished()) seek(0);
    playing = true;
    audio.play().catch((error) => {
      // AbortError: another lesson replaced this one. NotAllowedError: the browser wants a tap on Play.
      if (error.name === 'NotAllowedError') pause();
      else if (error.name !== 'AbortError') fail();
    });
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(tick);
    button();
  }

  function pause() {
    playing = false;
    cancelAnimationFrame(frame);
    audio.pause();
    button();
  }

  function finish() {
    pause();
    draw(length());
    if (at < queue.length - 1) { load(at + 1); play(); return; }
    $('#player-next').hidden = queue.length > 1 || lessons.findIndex((item) => item.id === queue[at]) >= lessons.length - 1;
  }

  function seek(time) {
    audio.currentTime = time;
    step = -1;
    draw(time);
    button();
  }

  // Get a lesson ready, optionally part-way in (used to keep the place when the language changes).
  function load(index, from = 0, fresh = '') {
    at = index;
    pause();
    failed = false;
    notice.hidden = true;
    const item = lesson();
    const recording = track();
    $('#player-title').textContent = `${lessons.indexOf(item) + 1}. ${item.title[language()]}`;
    $('#player-next').hidden = true;
    if (recording) {
      audio.src = `/static/tutorials/audio/${currentLanguage()}/${item.id}.mp3?v=${recording.v}${fresh}`;
    } else {
      audio.removeAttribute('src');
      audio.load();
      failed = true;
      notice.hidden = false;
    }
    const start = starts()[from] || 0;
    if (start) audio.currentTime = start;
    step = -1;
    draw(start);
    button();
  }

  function retry() {
    load(at, Math.max(0, step), `&retry=${Date.now()}`);
    if (!failed) play();
  }

  function open(ids) {
    queue = ids;
    if (!player.open) player.showModal();
    load(0);
    play();
  }

  audio.addEventListener('loadedmetadata', () => { draw(); button(); });
  audio.addEventListener('ended', finish);
  audio.addEventListener('error', () => { if (audio.getAttribute('src')) fail(); });

  function setVolume(value) {
    audio.volume = value;
    volume.value = value;
    mute.innerHTML = icon(audio.muted || !value ? 'volume_off' : 'volume_up');
  }

  playButton.addEventListener('click', () => (playing ? pause() : play()));
  $('#player-replay').addEventListener('click', () => { seek(0); play(); });
  $('#player-back').addEventListener('click', () => seek(starts()[Math.max(0, step - 1)] || 0));
  $('#player-forward').addEventListener('click', () => seek(step < starts().length - 1 ? starts()[step + 1] : length()));
  $('#player-next').addEventListener('click', () => {
    queue = [lessons[lessons.findIndex((item) => item.id === queue[at]) + 1].id];
    load(0);
    play();
  });
  bar.addEventListener('input', () => seek((bar.value / 1000) * length()));
  volume.addEventListener('input', () => {
    audio.muted = false;
    setVolume(Number(volume.value));
    try { localStorage.setItem(VOLUME_KEY, volume.value); } catch (error) { /* storage blocked */ }
  });
  mute.addEventListener('click', () => { audio.muted = !audio.muted; setVolume(audio.volume); });
  $('#player-retry').addEventListener('click', retry);
  $('#player-close').addEventListener('click', () => player.close());
  player.addEventListener('close', pause);
  window.addEventListener('hashchange', () => { if (player.open) player.close(); });
  window.addEventListener('resize', () => { if (player.open && step >= 0) place(lesson().steps[step]); });
  window.addEventListener('languagechange-taxsaathi', () => {
    cards();
    if (!player.open) return;
    const resume = playing;
    load(at, Math.max(0, step));
    if (resume) play();
  });

  document.addEventListener('click', (event) => {
    const card = event.target.closest('[data-lesson]');
    if (card) open(card.dataset.lesson === 'all' ? lessons.map((item) => item.id) : [card.dataset.lesson]);
  });

  let saved = 1;
  try { saved = Number(localStorage.getItem(VOLUME_KEY) ?? 1); } catch (error) { /* storage blocked */ }
  setVolume(Number.isFinite(saved) ? Math.max(0, Math.min(1, saved)) : 1);
  cards();
})();
