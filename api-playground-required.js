(function () {
  const FIELD_SELECTOR = '[data-testid^="api-input-"]';
  const CONTROL_SELECTOR = 'input, textarea, select, [contenteditable="true"]';
  const REQUIRED_PILL_SELECTOR = '[data-component-part="field-required-pill"]';
  const BLOCKED_ATTR = 'data-api-required-blocked';
  const FILE_SOURCE_ENDPOINT = /\/v1\/app\/doc\/(?:classify|extract\/routed)(?:\/create\/task)?$/;
  const SHOW_CHILD_ATTRIBUTES_PATTERN = /^(Show child attributes|显示子属性)$/i;
  const REQUEST_SCHEMA_PARAM = 'request-schema';
  const REQUEST_SCHEMA_MAX_RETRIES = 80;
  const APP_LIST_CAPABILITIES = [
    ['1425', '高速版自定义抽取', 'High-speed custom extraction'],
    ['1426', '独立分类', 'Standalone classification'],
    ['1406', '标准版自定义抽取', 'Standard custom extraction'],
    ['1423', '海外发票和收据（高速版，国际通用）', 'Overseas invoices and receipts (high-speed, global)'],
    ['1424', '海外发票和收据（东南亚版）', 'Overseas invoices and receipts (Southeast Asia)'],
    ['1427', '送货单', 'Delivery notes'],
    ['1428', '收货单', 'Goods receipt notes'],
  ];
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

  let scheduled = false;
  let childAttributesScheduled = false;
  let requestSchemaScheduled = false;
  let requestSchemaRetryCount = 0;
  let requestSchemaRetryTimer;
  let requestSchemaLocationKey = '';
  let appliedSchemaTabs = new WeakSet();
  const expandedChildAttributeButtons = new WeakSet();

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
      updateAppListCapabilityFilter();
      updateSendButtons();
    });
  }

  function updateAppListCapabilityFilter() {
    if (!window.location.pathname.endsWith('/list-applications-by-capability')) {
      return;
    }
    const input = document.querySelector('[data-testid="api-playground-modal"] [data-testid="api-input-ai_function"] input[type="number"]');
    if (!input) {
      return;
    }

    let select = input.previousElementSibling;
    if (!select?.classList.contains('app-list-capability')) {
      const english = window.location.pathname.startsWith('/en/');
      select = document.createElement('select');
      select.className = 'app-list-capability';
      select.setAttribute('aria-label', english ? 'Filter by capability' : '按能力筛选');
      select.add(new Option(english ? 'No capability filter' : '不指定能力', ''));
      for (const [code, zh, en] of APP_LIST_CAPABILITIES) {
        select.add(new Option(`${code} · ${english ? en : zh}`, code));
      }
      select.add(new Option(english ? 'Other capability code…' : '其他能力编号…', 'other'));
      input.before(select);

      select.addEventListener('change', () => {
        if (select.value === 'other') {
          input.hidden = false;
          input.focus();
          return;
        }
        // Update Mintlify's controlled input so both the request and its preview change.
        const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
        setValue.call(input, select.value);
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.hidden = true;
      });
    }

    if (select.value !== 'other') {
      select.value = Array.from(select.options).some((option) => option.value === input.value)
        ? input.value
        : 'other';
    }
    const hideInput = select.value !== 'other';
    if (input.hidden !== hideInput) {
      input.hidden = hideInput;
    }
  }

  function isShowChildAttributesButton(element) {
    if (!(element instanceof HTMLElement)) {
      return false;
    }

    const label = (element.getAttribute('aria-label') || element.textContent || '')
      .replace(/\s+/g, ' ')
      .trim();

    return SHOW_CHILD_ATTRIBUTES_PATTERN.test(label);
  }

  function childAttributesControls() {
    const controls = new Set();

    Array.from(document.querySelectorAll('*'))
      .filter(isShowChildAttributesButton)
      .forEach((element) => {
        controls.add(
          element.closest('button, [role="button"], [tabindex], summary') || element
        );
      });

    return Array.from(controls);
  }

  function expandChildAttributes() {
    childAttributesScheduled = false;

    childAttributesControls().forEach((control) => {
      if (expandedChildAttributeButtons.has(control)) {
        return;
      }

      expandedChildAttributeButtons.add(control);
      control.click();
    });
  }

  function scheduleChildAttributesExpansion() {
    if (childAttributesScheduled) {
      return;
    }

    childAttributesScheduled = true;
    window.requestAnimationFrame(expandChildAttributes);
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
    scheduleChildAttributesExpansion();
    scheduleRequestSchemaSelection();
  }).observe(document.documentElement, {
    attributes: true,
    childList: true,
    subtree: true,
  });

  window.addEventListener('pageshow', scheduleUpdate);
  window.addEventListener('pageshow', scheduleChildAttributesExpansion);
  window.addEventListener('pageshow', scheduleRequestSchemaSelection);
  window.addEventListener('popstate', scheduleRequestSchemaSelection);
  scheduleUpdate();
  scheduleChildAttributesExpansion();
  scheduleRequestSchemaSelection();
})();
