(function () {
  const FIELD_SELECTOR = '[data-testid^="api-input-"]';
  const CONTROL_SELECTOR = 'input, textarea, select, [contenteditable="true"]';
  const REQUIRED_PILL_SELECTOR = '[data-component-part="field-required-pill"]';
  const BLOCKED_ATTR = 'data-api-required-blocked';
  const FILE_SOURCE_ENDPOINT = /\/v1\/app\/doc\/(?:classify|extract\/routed)(?:\/create\/task)?$/;
  const REQUEST_SCHEMA_PARAM = 'request-schema';
  const REQUEST_SCHEMA_MAX_RETRIES = 80;
  const REQUEST_SCHEMA_TABS = {
    classification: [
      'tab-创建独立分类应用',
      'tab-Create standalone classification application',
    ],
  };
  const BLOCKED_REASON = {
    zh: '请先填写必填项',
    en: 'Fill required fields first',
  };
  const CONSTRAINT_LABELS_ZH = new Map([
    ['Minimum string length', '最小字符串长度'],
    ['Maximum string length', '最大字符串长度'],
    ['Required string length', '字符串长度要求'],
    ['Minimum array length', '最小数组长度'],
    ['Maximum array length', '最大数组长度'],
    ['Required array length', '数组长度要求'],
    ['Allowed value', '允许的值'],
    ['Pattern', '匹配规则'],
  ]);

  let scheduled = false;
  let requestSchemaScheduled = false;
  let requestSchemaRetryCount = 0;
  let requestSchemaRetryTimer;
  let requestSchemaLocationKey = '';
  let appliedSchemaTabs = new WeakSet();

  function isVisible(element) {
    if (!(element instanceof HTMLElement)) {
      return false;
    }

    const rect = element.getBoundingClientRect();
    const style = window.getComputedStyle(element);

    return (
      rect.width > 0 &&
      rect.height > 0 &&
      style.display !== 'none' &&
      style.visibility !== 'hidden'
    );
  }

  function isSendButton(element) {
    if (!(element instanceof HTMLButtonElement)) {
      return false;
    }

    const label = (element.getAttribute('aria-label') || element.textContent || '').trim();

    return /^(发送|Send)$/i.test(label);
  }

  function hasRequiredPill(field) {
    return Array.from(field.querySelectorAll(REQUIRED_PILL_SELECTOR)).some((pill) =>
      /必填|required/i.test(pill.textContent || '')
    );
  }

  function directControls(field) {
    return Array.from(field.querySelectorAll(CONTROL_SELECTOR)).filter(
      (control) =>
        control.closest(FIELD_SELECTOR) === field &&
        !control.disabled &&
        isVisible(control)
    );
  }

  function directFileControls(field) {
    return Array.from(field.querySelectorAll('input[type="file"]')).filter(
      (control) => control.closest(FIELD_SELECTOR) === field && !control.disabled
    );
  }

  function hasVisibleNestedField(field) {
    return Array.from(field.querySelectorAll(FIELD_SELECTOR)).some(
      (nestedField) => nestedField !== field && isVisible(nestedField)
    );
  }

  function controlHasValue(control) {
    if (control instanceof HTMLInputElement) {
      if (control.type === 'checkbox' || control.type === 'radio') {
        return control.checked;
      }

      if (control.type === 'file') {
        return control.files && control.files.length > 0;
      }
    }

    if (control instanceof HTMLSelectElement) {
      return control.value !== '';
    }

    if (control instanceof HTMLTextAreaElement || control instanceof HTMLInputElement) {
      return control.value.trim() !== '';
    }

    return (control.textContent || '').trim() !== '';
  }

  function missingRequiredFields() {
    return Array.from(document.querySelectorAll(FIELD_SELECTOR)).filter((field) => {
      if (!isVisible(field) || !hasRequiredPill(field)) {
        return false;
      }

      const fileControls = directFileControls(field);
      if (fileControls.length > 0) {
        return !fileControls.some(controlHasValue);
      }

      const controls = directControls(field);

      if (controls.length === 0) {
        return !hasVisibleNestedField(field);
      }

      return controls.some((control) => !controlHasValue(control));
    });
  }

  function preferredReason(button) {
    return /send/i.test(button.getAttribute('aria-label') || button.textContent || '')
      ? BLOCKED_REASON.en
      : BLOCKED_REASON.zh;
  }

  function fileSourceError(section, english) {
    const editor = section.querySelector('[data-testid="request-body-json-editor"]');
    let values;
    if (editor) {
      try {
        const body = JSON.parse(editor.value);
        values = [body?.file_url, body?.file_base64];
      } catch {
        return english ? 'Check the JSON syntax in the request body.' : '请先检查请求体的 JSON 格式。';
      }
    } else {
      // Collapsed optional fields still contribute to the request.
      values = ['file_url', 'file_base64'].map((name) =>
        section.querySelector(`[data-testid="api-input-${name}"] :is(input, textarea)`)?.value
      );
    }
    if (values.some((value) => value != null && typeof value !== 'string')) {
      return english ? 'Provide the file URL or Base64 content as a string.' : '请用字符串填写文件地址或 Base64 内容。';
    }
    const count = values.filter((value) => value?.trim()).length;
    if (!count) return english ? 'Enter a value for file_url or file_base64.' : '请在 file_url 和 file_base64 中填写一项。';
    if (count > 1) return english ? 'Use only one file source. Clear file_url or file_base64.' : '只能提供一种文件来源，请清空 file_url 或 file_base64。';
    return '';
  }

  function updateFileSourceNotice(button) {
    const modal = button.closest('[data-testid="api-playground-modal"]');
    const section = modal?.querySelector(
      '[data-testid="api-input-file_url"], [data-testid="api-input-file_base64"], [data-testid="request-body-json-editor"]'
    )?.closest('[data-testid^="api-input-section-"]');
    if (!section) return '';

    // The active method and URL appear immediately before the Send button.
    let notice = section.querySelector('[data-file-source-notice]');
    if (!FILE_SOURCE_ENDPOINT.test(button.previousElementSibling?.textContent.trim())) {
      notice?.remove();
      return '';
    }
    if (!notice) {
      notice = document.createElement('p');
      notice.setAttribute('data-file-source-notice', '');
      notice.setAttribute('role', 'status');
      notice.className = 'px-4 py-2 text-sm';
      section.firstElementChild.after(notice);
    }
    const english = window.location.pathname.startsWith('/en/');
    const error = fileSourceError(section, english);
    const text = error || (english
      ? 'Replace the sample file_url with your own URL, or clear it and enter file_base64.'
      : '请选择一种文件来源。替换 file_url 中的示例地址，或清空地址后填写 file_base64。');
    if (notice.textContent !== text) notice.textContent = text;
    notice.classList.toggle('text-red-500', Boolean(error));
    return error;
  }

  // Public-cloud playground uses a fixed tenant. Keep the value in form state
  // and use readOnly (not disabled), so it remains part of the request.
  function lockPublicTenant() {
    document.querySelectorAll('[data-testid="api-input-tenant_name"] input').forEach(input => {
      if (input.value !== 'laiye') {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, 'laiye');
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new Event('change', { bubbles: true }));
      }
      if (!input.readOnly) input.readOnly = true;
      if (input.getAttribute('aria-readonly') !== 'true') input.setAttribute('aria-readonly', 'true');
    });
  }

  function updateSendButtons() {
    scheduled = false;

    lockPublicTenant();
    const isBlocked = missingRequiredFields().length > 0;

    Array.from(document.querySelectorAll('button'))
      .filter(isSendButton)
      .forEach((button) => {
        if (!isVisible(button)) {
          return;
        }

        const reason = updateFileSourceNotice(button) || (isBlocked && preferredReason(button));
        if (reason) {
          if (button.disabled && button.title === reason && button.hasAttribute(BLOCKED_ATTR)) return;
          button.disabled = true;
          button.setAttribute('aria-disabled', 'true');
          button.setAttribute(BLOCKED_ATTR, 'true');
          button.setAttribute('title', reason);
        } else if (button.getAttribute(BLOCKED_ATTR) === 'true') {
          button.disabled = false;
          button.removeAttribute('aria-disabled');
          button.removeAttribute(BLOCKED_ATTR);
          button.removeAttribute('title');
        }
      });
  }

  function scheduleUpdate() {
    if (scheduled) {
      return;
    }

    scheduled = true;
    window.requestAnimationFrame(() => {
      if (!window.location.pathname.startsWith('/en/')) {
        localizeFieldConstraints();
        localizeChildFieldToggles();
      }
      updateFieldPathButtons();
      updateSendButtons();
    });
  }

  function localizeFieldConstraints() {
    const values = document.querySelectorAll('.api-section :is(div.prose, p) > code:only-child');
    for (const value of values) {
      // Mintlify may render the colon in a separate text node. Keep the code value intact.
      const label = value.parentNode.firstChild;
      if (label.nodeType !== Node.TEXT_NODE) continue;
      const key = label.data.replace(/:\s*$/, '');
      const translated = CONSTRAINT_LABELS_ZH.get(key);
      if (!translated) continue;

      const separator = value.previousSibling;
      if (separator !== label && separator?.textContent.trim() === ':') separator.data = '';
      label.data = translated + '：';
      const unit = value.nextSibling;
      if (key === 'Required array length' && /^\s*elements?$/.test(unit?.data)) {
        unit.data = ' 项';
      }
    }
  }

  function localizeChildFieldToggles() {
    const toggles = document.querySelectorAll(
      '.api-section summary[data-component-part="expandable-button"][aria-controls^="child-attributes-"]'
    );
    for (const toggle of toggles) {
      const label = toggle.querySelector('p');
      const text = toggle.getAttribute('aria-expanded') === 'true' ? '收起子字段' : '展开子字段';
      if (!label || label.textContent === text) continue;

      // Keep the separate text nodes that Mintlify updates when the field toggles.
      const nodes = Array.from(label.childNodes).filter((node) => node.nodeType === Node.TEXT_NODE);
      nodes.forEach((node, index) => {
        node.data = index === 0 ? text : '';
      });
    }
  }

  function updateFieldPathButtons() {
    const english = window.location.pathname.startsWith('/en/');
    const prefixes = document.querySelectorAll(
      '.mdx-content .api-section [data-component-part="field-name"] > span:first-child'
    );
    for (const prefix of prefixes) {
      if (!prefix.textContent.endsWith('.')) continue;

      // Mintlify renders the parent path in a separate span. Keep it in the DOM
      // so textContent preserves the original keys, including underscores.
      const name = prefix.parentElement;
      const path = name.textContent.trim();
      let button = name.nextElementSibling;
      if (!button?.hasAttribute('data-copy-field-path')) {
        button = document.createElement('button');
        button.type = 'button';
        // The field name itself links to the page anchor.
        name.after(button);
      }
      if (button.dataset.copyFieldPath === path) continue;
      button.dataset.copyFieldPath = path;
      button.title = english ? `Copy field path ${path}` : `复制字段路径 ${path}`;
      button.setAttribute('aria-label', button.title);
    }
  }

  function retryRequestSchemaSelection() {
    if (
      requestSchemaRetryTimer ||
      requestSchemaRetryCount >= REQUEST_SCHEMA_MAX_RETRIES
    ) {
      return;
    }

    requestSchemaRetryCount += 1;
    requestSchemaRetryTimer = window.setTimeout(() => {
      requestSchemaRetryTimer = undefined;
      scheduleRequestSchemaSelection();
    }, 100);
  }

  function selectRequestedSchema() {
    requestSchemaScheduled = false;

    const schema = new URLSearchParams(window.location.search).get(REQUEST_SCHEMA_PARAM);
    const locationKey = `${window.location.pathname}?${schema}`;
    if (locationKey !== requestSchemaLocationKey) {
      requestSchemaLocationKey = locationKey;
      requestSchemaRetryCount = 0;
      appliedSchemaTabs = new WeakSet();
    }

    if (
      !window.location.pathname.endsWith('/create-extraction-application') ||
      !Object.hasOwn(REQUEST_SCHEMA_TABS, schema)
    ) {
      return;
    }

    // The endpoint page and playground each render their own request tabs.
    const selector = REQUEST_SCHEMA_TABS[schema].map((id) => `[data-testid="${id}"]`).join(',');
    for (const label of document.querySelectorAll(selector)) {
      const tab = label.closest('[role="tab"]');
      if (!tab || appliedSchemaTabs.has(tab) || !isVisible(tab)) {
        continue;
      }
      if (tab.getAttribute('aria-selected') === 'true') {
        appliedSchemaTabs.add(tab);
      } else {
        tab.click();
        retryRequestSchemaSelection();
      }
    }
  }

  function scheduleRequestSchemaSelection() {
    if (requestSchemaScheduled) {
      return;
    }

    requestSchemaScheduled = true;
    window.requestAnimationFrame(selectRequestedSchema);
  }

  document.addEventListener(
    'click',
    (event) => {
      const button = event.target && event.target.closest && event.target.closest('button');

      if (isSendButton(button) && (updateFileSourceNotice(button) || missingRequiredFields().length > 0)) {
        event.preventDefault();
        event.stopImmediatePropagation();
        scheduleUpdate();
      }
    },
    true
  );

  document.addEventListener('input', scheduleUpdate, true);
  document.addEventListener('change', scheduleUpdate, true);
  document.addEventListener('keyup', scheduleUpdate, true);

  new MutationObserver(() => {
    scheduleUpdate();
    scheduleRequestSchemaSelection();
  }).observe(document.documentElement, {
    attributes: true,
    childList: true,
    subtree: true,
  });

  window.addEventListener('pageshow', scheduleUpdate);
  window.addEventListener('pageshow', scheduleRequestSchemaSelection);
  window.addEventListener('popstate', scheduleRequestSchemaSelection);
  scheduleUpdate();
  scheduleRequestSchemaSelection();
})();
