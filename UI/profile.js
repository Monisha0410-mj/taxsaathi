// Profile & Settings: the signed-in person's details, preferences and password. Loaded after app.js.
(() => {
  const nameForm = $('#name-form');
  const passwordForm = $('#password-form');
  let savedName = '';
  let savedMobile = '';

  const say = (id, text, kind) => {
    const line = $(id);
    line.textContent = text;
    line.dataset.kind = kind || '';
  };

  async function request(url, method, body) {
    let response;
    try {
      response = await fetch(url, { method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body && JSON.stringify(body) });
    } catch (error) {
      throw new Error('Cannot reach the server. Check your connection.');
    }
    if (response.status === 401) location.reload(); // the session ended: show the sign-in screen
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check what you entered and try again.');
    return data;
  }

  // The first letter of the first and last name; works for Indian scripts too.
  function initials(name) {
    const words = name.trim().split(/\s+/).filter(Boolean);
    const first = (word) => (window.Intl?.Segmenter ? [...new Intl.Segmenter().segment(word)][0].segment : Array.from(word)[0]);
    return words.length ? [words[0], ...words.slice(1).slice(-1)].map(first).join('').toUpperCase() : '';
  }

  function show(person) {
    savedName = person.full_name;
    const name = person.full_name || person.username;
    $('#profile-initials').textContent = initials(name);
    $('#profile-display').textContent = name;
    $('#account-name').textContent = name; // the sidebar
  }

  async function load() {
    say('#profile-message', '');
    try {
      const person = await request('/api/auth/profile', 'GET');
      show(person);
      nameForm.elements.full_name.value = person.full_name;
      $('#profile-username').textContent = person.username;
      passwordForm.elements.username.value = person.username; // for password managers
      savedMobile = nameForm.elements.mobile.value = person.mobile;
      edit(false);
    } catch (error) {
      say('#profile-message', error.message, 'error');
    }
  }

  function edit(on) {
    const input = nameForm.elements.full_name;
    input.readOnly = !on;
    nameForm.elements.mobile.readOnly = !on;
    $('#name-edit').hidden = on;
    $('#name-actions').hidden = !on;
    if (on) { input.focus(); input.select(); }
  }

  $('#name-edit').addEventListener('click', () => { say('#name-message', ''); edit(true); });
  $('#name-cancel').addEventListener('click', () => { nameForm.elements.full_name.value = savedName; nameForm.elements.mobile.value = savedMobile; say('#name-message', ''); edit(false); });

  nameForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (nameForm.elements.full_name.readOnly) return;
    const full_name = nameForm.elements.full_name.value.trim();
    if (full_name.length < 2) { say('#name-message', 'Enter your full name using letters only.', 'error'); return; }
    say('#name-message', 'Please wait…');
    try {
      const person = await request('/api/auth/profile', 'PATCH', { full_name, mobile: nameForm.elements.mobile.value });
      show(person);
      nameForm.elements.full_name.value = person.full_name;
      savedMobile = nameForm.elements.mobile.value = person.mobile;
      edit(false);
      say('#name-message', 'Your changes have been saved.', 'success');
    } catch (error) {
      say('#name-message', error.message, 'error');
    }
  });

  passwordForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const { current_password, new_password, confirm_password } = passwordForm.elements;
    const values = { current_password: current_password.value, new_password: new_password.value, confirm_password: confirm_password.value };
    if (!values.current_password || !values.new_password || !values.confirm_password) { say('#password-message', 'Fill in all three password boxes.', 'error'); return; }
    if (values.new_password !== values.confirm_password) { say('#password-message', 'The two passwords do not match.', 'error'); return; }
    const button = $('#password-save');
    button.disabled = true;
    say('#password-message', 'Please wait…');
    try {
      await request('/api/auth/password/change', 'POST', values);
      passwordForm.reset();
      say('#password-message', 'Your password has been changed.', 'success');
    } catch (error) {
      say('#password-message', error.message, 'error');
    } finally {
      button.disabled = false;
    }
  });

  // "Back" returns to the page you came from.
  const back = $('#profile-back');
  function visit(event) {
    const from = event?.oldURL ? new URL(event.oldURL).hash : '';
    if (location.hash !== '#profile') return;
    back.setAttribute('href', from && from !== '#profile' ? from : '#ask');
    passwordForm.reset();
    ['#name-message', '#password-message'].forEach((id) => say(id, ''));
    if (document.body.classList.contains('signed-in')) load();
  }
  window.addEventListener('hashchange', visit);
  window.addEventListener('signed-in-taxsaathi', () => visit()); // opened or refreshed directly on this page
  visit();
})();
