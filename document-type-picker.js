(function () {
  let sequence = 0;
  function initialize() {
    document.querySelectorAll('.document-type-picker:not([data-ready])').forEach(root => {
      const panels = Array.from(root.querySelectorAll('[data-document-type]'));
      if (!panels.length) return;
      root.dataset.ready = 'true';
      const id = `document-types-${++sequence}`;
      const names = panels.map(panel => panel.dataset.documentType.replace(/\s*\([^()]*\)\s*$/, ''));
      const row = document.createElement('div');
      row.className = 'document-type-row';
      const label = document.createElement('label');
      const english = root.lang === 'en';
      const typeLabel = root.dataset.typeLabel || (english ? 'Bill type' : '票据类型');
      label.textContent = english ? typeLabel : `${typeLabel}：`;
      label.htmlFor = `${id}-input`;
      const control = document.createElement('div');
      control.className = 'document-type-control';
      const input = document.createElement('input');
      input.type = 'text';
      input.id = `${id}-input`;
      input.placeholder = english ? `Search for a ${typeLabel.toLowerCase()}` : `搜索并选择${typeLabel}`;
      input.setAttribute('role', 'combobox');
      input.setAttribute('aria-label', input.placeholder);
      input.setAttribute('aria-autocomplete', 'list');
      input.setAttribute('aria-controls', id);
      input.autocomplete = 'off';
      const list = document.createElement('div');
      list.id = id;
      list.className = 'document-type-options';
      list.setAttribute('role', 'listbox');
      list.setAttribute('aria-label', typeLabel);
      const empty = document.createElement('div');
      empty.className = 'document-type-empty';
      empty.textContent = english ? `No matching ${typeLabel.toLowerCase()}s` : `没有匹配的${typeLabel}`;
      empty.setAttribute('role', 'status');
      let selected = 0, active = -1, visible = [];
      const options = panels.map((panel, index) => {
        panel.id = `${id}-panel-${index}`;
        const option = document.createElement('div');
        option.id = `${id}-option-${index}`;
        option.setAttribute('role', 'option');
        option.textContent = names[index];
        option.addEventListener('mousedown', event => event.preventDefault());
        option.addEventListener('click', () => choose(index));
        list.append(option);
        return option;
      });
      list.append(empty);
      control.append(input, list);
      row.append(label, control);
      root.prepend(row);
      function close() {
        list.hidden = true;
        input.setAttribute('aria-expanded', 'false');
        input.removeAttribute('aria-activedescendant');
        input.value = names[selected];
      }
      function choose(index) {
        selected = index;
        panels.forEach((panel, i) => { panel.hidden = i !== index; });
        options.forEach((option, i) => option.setAttribute('aria-selected', String(i === index)));
        close();
      }
      function highlight(index) {
        active = index;
        options.forEach(option => option.classList.remove('is-active'));
        const option = visible[active];
        if (option) {
          option.classList.add('is-active');
          input.setAttribute('aria-activedescendant', option.id);
          option.scrollIntoView({ block: 'nearest' });
        } else input.removeAttribute('aria-activedescendant');
      }
      function open(query) {
        list.hidden = false;
        input.setAttribute('aria-expanded', 'true');
        options.forEach((option, i) => { option.hidden = !panels[i].dataset.documentType.toLowerCase().includes(query.trim().toLowerCase()); });
        visible = options.filter(option => !option.hidden);
        empty.hidden = visible.length > 0;
        highlight(-1);
      }
      input.addEventListener('focus', () => { open(''); input.select(); });
      input.addEventListener('click', () => { if (list.hidden) { open(''); input.select(); } });
      input.addEventListener('input', () => open(input.value));
      input.addEventListener('blur', close);
      input.addEventListener('keydown', event => {
        if (event.isComposing) return;
        if (event.key === 'Escape') { close(); return; }
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          event.preventDefault();
          if (list.hidden) open('');
          if (visible.length) highlight((active + (event.key === 'ArrowDown' ? 1 : -1) + visible.length) % visible.length);
        } else if (event.key === 'Enter' && !list.hidden) {
          event.preventDefault();
          const option = visible[active] || visible[0];
          if (option) choose(options.indexOf(option));
        }
      });
      const requested = new URLSearchParams(window.location.search).get('type');
      const selectedIndex = names.indexOf(requested);
      const defaultIndex = panels.findIndex(panel => panel.dataset.documentType === root.dataset.defaultType);
      choose(selectedIndex >= 0 ? selectedIndex : Math.max(0, defaultIndex));
    });
  }
  initialize();
  new MutationObserver(initialize).observe(document.documentElement, { childList: true, subtree: true });
})();
