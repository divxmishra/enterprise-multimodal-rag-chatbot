(function () {
  const errorBox = document.getElementById('auth-error');
  const forms = { login: document.getElementById('login-form'), register: document.getElementById('register-form') };
  const tabs = { login: document.getElementById('tab-login'), register: document.getElementById('tab-register') };

  function showError(message) {
    errorBox.textContent = message;
    errorBox.classList.toggle('hidden', !message);
  }

  function switchTab(name) {
    Object.keys(forms).forEach((key) => {
      const active = key === name;
      forms[key].classList.toggle('hidden', !active);
      tabs[key].classList.toggle('active', active);
      tabs[key].setAttribute('aria-selected', String(active));
    });
    showError('');
  }

  tabs.login.addEventListener('click', () => switchTab('login'));
  tabs.register.addEventListener('click', () => switchTab('register'));
  if (location.hash === '#register') switchTab('register');

  async function submit(form, path, bodyFrom) {
    const button = form.querySelector('button[type="submit"]');
    if (!form.reportValidity()) return;
    button.disabled = true;
    showError('');
    try {
      const data = await Api.request(path, { method: 'POST', body: bodyFrom(new FormData(form)) });
      Api.setSession(data);
      location.href = '/';
    } catch (err) {
      showError(err.message);
    } finally {
      button.disabled = false;
    }
  }

  forms.login.addEventListener('submit', (e) => {
    e.preventDefault();
    submit(forms.login, '/api/auth/login', (fd) => ({ email: fd.get('email'), password: fd.get('password') }));
  });

  forms.register.addEventListener('submit', (e) => {
    e.preventDefault();
    submit(forms.register, '/api/auth/register', (fd) => {
      const body = {
        name: fd.get('name'), email: fd.get('email'), designation: fd.get('designation'), password: fd.get('password'),
      };
      const org = (fd.get('organization_name') || '').trim();
      if (org) body.organization_name = org;
      return body;
    });
  });

  const explore = document.getElementById('explore');
  explore.addEventListener('click', async () => {
    explore.disabled = true;
    showError('');
    try {
      Api.setSession(await Api.request('/api/auth/demo', { method: 'POST' }));
      location.href = '/';
    } catch (err) {
      showError(err.message);
      explore.disabled = false;
    }
  });

  // Already signed in? Go straight to the app.
  Api.refresh().then((session) => { if (session) location.href = '/'; });
})();
