async function check(url, id) {
  const el = document.getElementById(id);
  el.textContent = 'Checking...';
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error('Request failed');
    const data = await response.json();
    el.textContent = data.status;
  } catch (error) {
    el.textContent = 'Connection failed';
    console.error(error);
  }
}
document.getElementById('check-api').addEventListener('click', () => check('/api/health', 'api-status'));
document.getElementById('check-db').addEventListener('click', () => check('/api/health/database', 'db-status'));
document.getElementById('theme').addEventListener('click', () => {
  document.body.classList.toggle('light');
  localStorage.setItem('theme', document.body.classList.contains('light') ? 'light' : 'dark');
});
if (localStorage.getItem('theme') === 'light') document.body.classList.add('light');
