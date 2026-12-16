// Plays the logo video once when someone arrives at the website, then fades into it.
// Loaded first in <head> so the video downloads alongside everything else; index.html calls
// showSplash() at the start of <body>, so the site never flashes up first and loads underneath.
(() => {
  const KEY = 'taxsaathi-splash-seen';
  // Once per browser tab: moving between pages, refreshing, logging in or out never replays it.
  try {
    if (sessionStorage.getItem(KEY)) return;
    sessionStorage.setItem(KEY, '1');
  } catch (error) { return; } // storage blocked: better no splash than one on every refresh

  // The whole file in one request: streaming it takes several round trips, which is slow on phones.
  const download = fetch('/static/splash.mp4').then((response) => (response.ok ? response.blob() : Promise.reject(new Error('missing'))));
  download.catch(() => {}); // handled when the splash is shown

  window.showSplash = () => {
    const splash = document.createElement('div');
    splash.id = 'splash';
    splash.setAttribute('aria-hidden', 'true');
    const video = document.createElement('video');
    video.playsInline = true;
    video.setAttribute('playsinline', ''); // older iPhones read the attribute
    video.preload = 'auto';
    video.disablePictureInPicture = true;
    video.disableRemotePlayback = true;
    const frame = document.createElement('div');
    const fade = document.createElement('div');
    frame.className = 'frame';
    fade.className = 'fade';
    fade.append(video);
    frame.append(fade);
    splash.append(frame);
    document.body.prepend(splash);

    let open = true;
    let timer = 0;
    function close() {
      if (!open) return;
      open = false;
      clearTimeout(timer);
      document.removeEventListener('keydown', onKey);
      splash.classList.add('leaving'); // fades, and stops catching taps straight away
      setTimeout(() => { video.pause(); URL.revokeObjectURL(video.src); video.removeAttribute('src'); video.load(); splash.remove(); }, 600);
    }
    // Never leave people staring at a blank screen.
    const giveUpAfter = (ms) => { clearTimeout(timer); timer = setTimeout(close, ms); };
    const onKey = (event) => { if (event.key === 'Escape') close(); };

    video.addEventListener('ended', close);
    video.addEventListener('error', close);
    video.addEventListener('playing', () => giveUpAfter((video.duration - video.currentTime || 5) * 1000 + 3000), { once: true });
    document.addEventListener('keydown', onKey);
    // Browsers only allow sound after a tap or click, so one anywhere on the video turns it on.
    splash.addEventListener('click', () => { video.muted = false; });
    giveUpAfter(12000); // a connection too slow to deliver the video

    // With sound if this browser allows it, otherwise silently; if neither, go to the website.
    download.then((file) => {
      if (!open) return;
      video.src = URL.createObjectURL(file);
      return video.play().catch(() => {
        video.muted = true;
        return video.play();
      });
    }).catch(close);
  };
})();
