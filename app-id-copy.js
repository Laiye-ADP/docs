(function () {
  document.addEventListener('click', async function (event) {
    const button = event.target.closest?.('[data-copy-app-id]');
    if (!button || button.disabled) return;
    const value = button.getAttribute('data-copy-app-id');
    const label = button.getAttribute('aria-label');
    button.disabled = true;
    try {
      await navigator.clipboard.writeText(value);
      button.dataset.copyState = 'copied';
      button.title = '已复制';
      button.setAttribute('aria-label', '已复制应用 ID');
    } catch (_) {
      button.dataset.copyState = 'error';
      button.title = '复制失败，请手动复制旁边的应用 ID';
      button.setAttribute('aria-label', button.title);
    } finally {
      window.setTimeout(function () {
        delete button.dataset.copyState;
        button.title = '复制应用 ID';
        button.setAttribute('aria-label', label);
        button.disabled = false;
      }, 1600);
    }
  });
})();
