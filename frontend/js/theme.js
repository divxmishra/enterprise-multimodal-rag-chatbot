(function () {
  if (localStorage.getItem('theme') === 'light') document.body.classList.add('light');
  const btn = document.getElementById('theme');
  if (!btn) return;
  btn.addEventListener('click', () => {
    document.body.classList.toggle('light');
    localStorage.setItem('theme', document.body.classList.contains('light') ? 'light' : 'dark');
  });
})();
