(function () {
  document.addEventListener('click', async function (event) {
    const button = event.target.closest?.('[data-copy-app-id]');
    if (!button || button.disabled) return;
    const value = button.getAttribute('data-copy-app-id');
    const english = window.location.pathname.startsWith('/en/');
    const title = button.title;
    const label = button.getAttribute('aria-label');
    button.disabled = true;
    try {
      await navigator.clipboard.writeText(value);
      button.dataset.copyState = 'copied';
      button.title = english ? 'Copied' : '已复制';
      button.setAttribute('aria-label', english ? 'Application ID copied' : '已复制应用 ID');
    } catch (_) {
      button.dataset.copyState = 'error';
      button.title = english ? 'Copy failed. Copy the application ID manually.' : '复制失败，请手动复制旁边的应用 ID';
      button.setAttribute('aria-label', button.title);
    } finally {
      window.setTimeout(function () {
        delete button.dataset.copyState;
        button.title = title;
        button.setAttribute('aria-label', label);
        button.disabled = false;
      }, 1600);
    }
  });
})();
