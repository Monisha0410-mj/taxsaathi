// Voice input. Words appear while you speak, using the browser's streaming speech recognition, and a
// waveform follows your actual voice. Nothing is sent as a question until you press send.
// "Record, then transcribe" (our server, slower) is offered only as a button, never used silently.
// Loaded after app.js, which provides $, $$ and syncInput.
(() => {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const android = /Android/i.test(navigator.userAgent);
  const MAX_SECONDS = 60;
  const PAUSE_MS = 1800; // this long without new words ends the utterance
  const NO_SPEECH_MS = 8000;
  const FINISH_MS = 1500; // longest wait for the last correction after stopping

  const button = $('#mic-button');
  const panel = $('#voice-panel');
  const status = $('#voice-status');
  const stopButton = $('#voice-stop');
  const cancelButton = $('#voice-cancel');
  const batchButton = $('#voice-batch');
  const note = $('#voice-note');
  const wave = $('#voice-wave');
  const input = $('#chat-input');

  const SILENT = "I couldn't hear any speech. Please try again, a little closer to the microphone.";
  const BLOCKED = "Microphone access is blocked. Allow it in your browser's site settings, then try again.";
  const BROKEN = 'The microphone could not record. Please try again.';
  const NO_LIVE = "This browser can't transcribe speech live. You can record and transcribe afterwards, which is slower.";

  let state = 'idle'; // idle, starting, recording, finishing, writing
  let session = 0; // changes on every start, stop and cancel, so late events are ignored
  let recognition = null;
  let recorder = null;
  let meter = null; // { stream, context, frame }
  let timers = {};
  let original = ''; // what was in the box before speaking
  let peak = null; // loudest moment heard (0-1), or null if it cannot be measured
  let lastLoud = 0;
  let times = {};
  let abort = null;

  function show(next, text) {
    state = next;
    const live = next === 'starting' || next === 'recording';
    button.dataset.state = live ? 'recording' : next;
    button.setAttribute('aria-pressed', live);
    panel.hidden = next === 'idle' && !text;
    panel.dataset.state = next;
    status.textContent = text || '';
    stopButton.hidden = !live;
    cancelButton.hidden = next === 'idle';
    wave.hidden = !live;
    batchButton.hidden = true;
    note.hidden = next === 'idle';
  }

  function fail(text, offerBatch) {
    show('idle', text);
    panel.dataset.state = 'error';
    batchButton.hidden = !(offerBatch && window.MediaRecorder && navigator.mediaDevices);
    cancelButton.hidden = batchButton.hidden;
  }

  // ---------- The waveform: bars scrolling past, each as tall as your voice was at that moment ----------
  function closeMeter() {
    if (!meter) return;
    cancelAnimationFrame(meter.frame);
    meter.stream.getTracks().forEach((track) => track.stop()); // turns the browser's microphone light off
    meter.context?.close().catch(() => {});
    meter = null;
    button.style.removeProperty('--level');
    wave.getContext('2d').clearRect(0, 0, wave.width, wave.height);
  }

  async function openMeter(mine) {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    if (mine !== session) { stream.getTracks().forEach((track) => track.stop()); return null; }
    meter = { stream, context: null, frame: 0 };
    try {
      const context = new AudioContext();
      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      context.createMediaStreamSource(stream).connect(analyser);
      meter.context = context;
      context.resume().catch(() => {});

      const samples = new Float32Array(analyser.fftSize);
      const levels = [];
      let level = 0;
      let pushed = 0;
      const draw = (now) => {
        if (!meter || mine !== session) return;
        analyser.getFloatTimeDomainData(samples);
        const rms = Math.sqrt(samples.reduce((sum, v) => sum + v * v, 0) / samples.length);
        level = Math.max(Math.min(1, rms * 6), level * 0.82); // rises at once, falls gently
        if (context.state === 'running') peak = Math.max(peak ?? 0, level);
        if (level > 0.12) lastLoud = performance.now();
        button.style.setProperty('--level', level.toFixed(2));

        const ratio = window.devicePixelRatio || 1;
        const width = Math.round(wave.clientWidth * ratio);
        const height = Math.round(wave.clientHeight * ratio);
        if (wave.width !== width || wave.height !== height) { wave.width = width; wave.height = height; }
        const step = 6 * ratio;
        if (now - pushed > 50) { levels.push(level); pushed = now; }
        else if (levels.length) levels[levels.length - 1] = Math.max(levels[levels.length - 1], level);
        while (levels.length > width / step + 2) levels.shift();
        const slide = Math.min(1, (now - pushed) / 50) * step; // glide between samples

        const pen = wave.getContext('2d');
        pen.clearRect(0, 0, width, height);
        pen.strokeStyle = getComputedStyle(wave).color;
        pen.lineWidth = 3 * ratio;
        pen.lineCap = 'round';
        for (let x = width - slide, i = levels.length - 1; x > -step; x -= step, i -= 1) {
          const tall = Math.max(1, (i >= 0 ? levels[i] : 0) * (height - 4 * ratio));
          pen.globalAlpha = i >= 0 ? 1 : 0.35;
          pen.beginPath();
          pen.moveTo(x, (height - tall) / 2);
          pen.lineTo(x, (height + tall) / 2);
          pen.stroke();
        }
        meter.frame = requestAnimationFrame(draw);
      };
      meter.frame = requestAnimationFrame(draw);
    } catch (error) { /* no waveform, but the microphone still works */ }
    return stream;
  }

  function listening(mine) {
    if (mine !== session || state !== 'starting') return;
    times.listening = performance.now();
    show('recording');
    const began = Date.now();
    const tick = () => {
      const seconds = Math.floor((Date.now() - began) / 1000);
      status.textContent = `Listening… ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
      if (seconds >= MAX_SECONDS) stop();
    };
    tick();
    timers.clock = setInterval(tick, 500);
  }

  function release() {
    clearInterval(timers.clock);
    clearTimeout(timers.pause);
    clearTimeout(timers.silence);
    clearTimeout(timers.finish);
    timers = {};
    closeMeter();
    if (recognition) {
      recognition.onresult = recognition.onerror = recognition.onend = recognition.onaudiostart = null;
      try { recognition.abort(); } catch (error) { /* already ended */ }
      recognition = null;
    }
    if (recorder && recorder.state !== 'inactive') recorder.stop();
    recorder = null;
    input.readOnly = false;
  }

  // restore: put the box back as it was (Cancel). Otherwise whatever is in the box stays.
  function cancel(restore) {
    if (state === 'idle' && panel.hidden) return;
    const speaking = state !== 'idle';
    session += 1;
    abort?.abort();
    release();
    if (restore === true && speaking) { input.value = original; syncInput(); }
    show('idle');
  }

  // ---------- Live transcription ----------
  function done(problem, offerBatch) {
    const heard = input.value.trim() !== original;
    const loud = peak !== null && peak > 0.25;
    const stoppedAt = times.stopped || performance.now();
    session += 1;
    release();
    if (heard) console.info(`Voice timing: listening ${Math.round(times.listening - times.tapped)} ms after tap, first words ${Math.round(times.words - times.tapped)} ms after tap, final text ${Math.round(performance.now() - stoppedAt)} ms after stopping.`);
    else { input.value = original; }
    syncInput();
    if (problem) fail(problem, offerBatch);
    else if (heard) { show('idle', 'Check the text, then press send.'); input.focus(); }
    else if (loud) fail('The speech service returned no words. Please try again, or record and transcribe afterwards (slower).', true);
    else fail(SILENT);
  }

  function stop() {
    if (recorder) { if (recorder.state !== 'inactive') recorder.stop(); return; }
    if (state !== 'starting' && state !== 'recording') return;
    times.stopped = performance.now();
    clearInterval(timers.clock);
    clearTimeout(timers.pause);
    clearTimeout(timers.silence);
    closeMeter(); // the waveform stops the moment you stop
    show('finishing', 'Finishing…');
    try { recognition.stop(); } catch (error) { done(); return; }
    timers.finish = setTimeout(() => done(), FINISH_MS);
  }

  // End the utterance after a pause. While the voice is still audible, give the words a little longer.
  function waitForPause(mine) {
    clearTimeout(timers.pause);
    const since = performance.now();
    const check = () => {
      if (mine !== session) return;
      const now = performance.now();
      if (now - lastLoud < 600 && now - since < PAUSE_MS * 2.5) timers.pause = setTimeout(check, 300);
      else stop();
    };
    timers.pause = setTimeout(check, PAUSE_MS);
  }

  function start(withMeter = true) {
    if (!Recognition) { fail(NO_LIVE, true); return; }
    if (navigator.onLine === false) { fail('You are offline. Voice input needs an internet connection.'); return; }
    const mine = ++session;
    original = input.value.trim();
    peak = null;
    lastLoud = 0;
    times = { tapped: performance.now() };
    note.textContent = 'Your browser turns your voice into text. TaxSaathi does not save the audio.';
    show('starting', 'Starting the microphone…');
    input.readOnly = true; // words are arriving; it becomes editable when you stop

    const heard = new Recognition();
    recognition = heard;
    heard.lang = currentLanguage() === 'en' ? 'en-IN' : currentLanguage(); // written in that language, never translated
    heard.continuous = !android; // Android repeats words in continuous mode, and stops at a pause by itself
    heard.interimResults = true;
    heard.onaudiostart = () => listening(mine);
    heard.onresult = (event) => {
      if (mine !== session) return;
      const text = [...event.results].map((result) => result[0].transcript.trim()).filter(Boolean).join(' ');
      if (!text) return;
      listening(mine);
      times.words ??= performance.now();
      clearTimeout(timers.silence);
      input.value = (original ? `${original} ${text}` : text).slice(0, input.maxLength);
      syncInput();
      input.scrollTop = input.scrollHeight;
      if (state === 'recording') waitForPause(mine);
    };
    heard.onerror = (event) => {
      if (mine !== session || event.error === 'aborted') return;
      if (event.error === 'no-speech') done();
      else if (event.error === 'not-allowed') done(BLOCKED);
      else if (event.error === 'audio-capture') {
        // Some phones cannot give the microphone to the waveform and the recogniser at once.
        if (android && withMeter) { cancel(true); start(false); } else done('No microphone was found.');
      } else if (event.error === 'network') done('Live transcription lost its connection. Anything heard so far is in the box.', true);
      else if (event.error === 'service-not-allowed' || event.error === 'language-not-supported') done(NO_LIVE, true);
      else done(BROKEN, true);
    };
    heard.onend = () => { if (mine === session) done(); };
    try {
      heard.start();
    } catch (error) {
      done(BROKEN, true);
      return;
    }
    timers.silence = setTimeout(stop, NO_SPEECH_MS);
    if (withMeter && navigator.mediaDevices?.getUserMedia) {
      openMeter(mine).catch((error) => {
        if (mine !== session) return;
        if (error.name === 'NotAllowedError' || error.name === 'SecurityError') done(BLOCKED);
        else if (error.name === 'NotFoundError') done('No microphone was found.');
      });
    }
    stopButton.focus();
  }

  // ---------- Record, then transcribe: only when the person asks for it ----------
  async function transcribe(mine, blob) {
    if (peak !== null && peak < 0.1) { fail(SILENT); return; } // speech services invent words for silence
    show('writing', 'Writing out what you said…');
    abort = new AbortController();
    try {
      const response = await fetch(`/api/transcribe?language=${currentLanguage()}`, {
        method: 'POST', headers: { 'Content-Type': blob.type || 'audio/webm' }, body: blob, signal: abort.signal,
      });
      if (mine !== session) return;
      if (response.status === 429) { fail('Voice input is busy. Please try again in a minute.'); return; }
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const { text } = await response.json();
      if (mine !== session) return;
      if (!text) { fail(SILENT); return; }
      input.value = (original ? `${original} ${text}` : text).slice(0, input.maxLength);
      syncInput();
      show('idle', 'Check the text, then press send.');
      input.focus();
    } catch (error) {
      if (mine === session) fail('The recording could not be turned into text. Please try again.');
    }
  }

  async function record() {
    const mine = ++session;
    original = input.value.trim();
    peak = null;
    times = { tapped: performance.now() };
    note.textContent = 'Your recording is sent to be written out and is not saved.';
    show('starting', 'Starting the microphone…');
    try {
      const stream = await openMeter(mine);
      if (!stream) return;
      const chunks = [];
      const type = ['audio/webm', 'audio/mp4', 'audio/ogg'].find((kind) => MediaRecorder.isTypeSupported(kind));
      const made = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
      recorder = made;
      made.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      made.onstop = () => {
        if (mine !== session) return;
        clearInterval(timers.clock);
        recorder = null;
        closeMeter();
        transcribe(mine, new Blob(chunks, { type: (made.mimeType || type || 'audio/webm').split(';')[0] }));
      };
      made.start();
      listening(mine);
      stopButton.focus();
    } catch (error) {
      if (mine !== session) return;
      release();
      if (error.name === 'NotAllowedError' || error.name === 'SecurityError') fail(BLOCKED);
      else fail(error.name === 'NotFoundError' ? 'No microphone was found.' : BROKEN);
    }
  }

  button.addEventListener('click', () => {
    if (state === 'starting' || state === 'recording') stop();
    else if (state === 'idle') start();
  });
  stopButton.addEventListener('click', stop);
  batchButton.addEventListener('click', record);
  cancelButton.addEventListener('click', () => { cancel(true); show('idle'); button.focus(); });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape') cancel(true); });
  $('#ask-form').addEventListener('submit', () => cancel()); // app.js has already read the text
  $$('[data-new-chat]').forEach((element) => element.addEventListener('click', () => cancel()));
  ['hashchange', 'pagehide', 'languagechange-taxsaathi'].forEach((name) => window.addEventListener(name, () => cancel()));
  window.addEventListener('offline', () => {
    if (recognition) done('Live transcription lost its connection. Anything heard so far is in the box.');
  });
})();
