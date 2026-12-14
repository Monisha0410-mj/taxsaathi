// Sign-in and registration with a username and password. Loaded before app.js so that an expired
// session is noticed on any request.
(() => {
  const screen = document.getElementById('auth');
  const form = document.getElementById('auth-form');
  const message = document.getElementById('auth-message');
  const submit = document.getElementById('auth-submit');
  const field = (name) => form.elements[name];

  const MODES = {
    login: { title: 'Welcome back', intro: 'Log in to carry on learning.', button: 'Log in', url: '/api/auth/login' },
    register: { title: 'Create your account', intro: 'Choose a username and a password to get started.', button: 'Create account', url: '/api/auth/register' },
  };

  let mode = 'login';

  const nativeFetch = window.fetch.bind(window);
  window.fetch = async (input, options) => {
    const response = await nativeFetch(input, options);
    const url = String(input.url || input);
    if (response.status === 401 && url.includes('/api/') && !url.includes('/api/auth/') && document.body.classList.contains('signed-in')) {
      setMode('login');
      signedOut();
      say('Your session ended. Please log in again.', 'error');
    }
    return response;
  };

  function say(text, kind) {
    message.textContent = text;
    message.dataset.kind = kind || '';
  }

  // Shows the fields that belong to a step; hidden fields are not required or sent.
  function showFor(step) {
    screen.querySelectorAll('[data-for]').forEach((element) => {
      const shown = element.dataset.for.split(' ').includes(step);
      element.hidden = !shown;
      element.querySelectorAll('input').forEach((input) => { input.disabled = !shown; input.required = shown; });
    });
    screen.querySelectorAll('.auth-input input[name$="password"]').forEach((input) => { input.value = ''; });
  }

  function setMode(next) {
    mode = next;
    const info = MODES[mode];
    document.getElementById('auth-title').textContent = info.title;
    document.getElementById('auth-intro').textContent = info.intro;
    submit.textContent = info.button;
    submit.disabled = false;
    showFor(mode);
    field('password').required = true;
    field('username').required = true;
    field('password').autocomplete = mode === 'login' ? 'current-password' : 'new-password';
    document.getElementById('password-label').textContent = mode === 'register' ? 'Create password' : 'Password';
    say('');
  }

  // ---------- Requests ----------
  function signedOut() {
    document.body.classList.remove('auth-pending', 'signed-in');
    document.body.classList.add('signed-out');
    document.title = 'Log in — TaxSaathi';
  }

  function signedIn(user) {
    document.body.classList.remove('auth-pending', 'signed-out');
    document.body.classList.add('signed-in');
    document.getElementById('account-name').textContent = user.full_name || user.username;
    window.dispatchEvent(new Event('signed-in-taxsaathi'));
  }

  function openApp() {
    say('Signed in. Opening TaxSaathi…', 'success');
    location.hash = 'ask';
    location.reload(); // start the app fresh for this person
  }

  async function send(url, body) {
    let response;
    try {
      response = await nativeFetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    } catch (error) {
      throw new Error('Cannot reach the server. Check your connection.');
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(typeof data.detail === 'string' ? data.detail : 'Please check what you entered and try again.');
      error.status = response.status;
      throw error;
    }
    return data;
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (mode === 'register' && field('password').value !== field('confirm_password').value) { say('The two passwords do not match.', 'error'); return; }
    submit.disabled = true;
    say('Please wait…');
    try {
      await send(MODES[mode].url, Object.fromEntries(new FormData(form)));
      openApp();
    } catch (error) {
      say(error.message, 'error');
      submit.disabled = false;
    }
  });

  screen.querySelectorAll('[data-mode]').forEach((button) => button.addEventListener('click', () => setMode(button.dataset.mode)));

  document.querySelectorAll('[data-reveal]').forEach((button) => button.addEventListener('click', () => {
    const input = button.closest('form').elements[button.dataset.reveal];
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    button.setAttribute('aria-pressed', show);
    button.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    button.firstElementChild.textContent = show ? 'visibility_off' : 'visibility';
  }));

  document.querySelectorAll('[data-logout]').forEach((button) => button.addEventListener('click', async () => {
    try { await send('/api/auth/logout', {}); } catch (error) { /* the reload shows the real state */ }
    location.hash = 'ask';
    location.reload(); // clears the conversation from the page
  }));

  (async () => {
    try {
      const response = await nativeFetch('/api/auth/me');
      setMode('login');
      if (response.ok) signedIn(await response.json());
      else signedOut();
    } catch (error) {
      setMode('login');
      signedOut();
      say('Cannot reach the server. Check your connection and refresh.', 'error');
    }
  })();
})();
