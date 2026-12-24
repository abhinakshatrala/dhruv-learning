(function() {
  'use strict';
  const THEME_KEY = 'ls_studio_theme';
  const VALID = ['editorial', 'cobalt', 'nordic', 'midnight'];

  function getStudioTheme() {
    try {
      const saved = localStorage.getItem(THEME_KEY);
      if (saved && VALID.includes(saved)) return saved;
    } catch (e) {}
    return 'editorial';
  }

  function applyStudioTheme(name) {
    const theme = VALID.includes(name) ? name : 'editorial';
    document.documentElement.setAttribute('data-theme', theme);
    try { localStorage.setItem(THEME_KEY, theme); } catch (e) {}
    document.querySelectorAll('[data-theme-select]').forEach(sel => {
      if (sel.value !== theme) sel.value = theme;
    });
    document.querySelectorAll('[data-theme-pick]').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.themePick === theme);
    });
  }

  // Apply immediately before paint
  applyStudioTheme(getStudioTheme());

  window.getStudioTheme = getStudioTheme;
  window.setStudioTheme = applyStudioTheme;

  window.addEventListener('DOMContentLoaded', () => {
    applyStudioTheme(getStudioTheme());
    document.querySelectorAll('[data-theme-select]').forEach(sel => {
      sel.addEventListener('change', () => applyStudioTheme(sel.value));
    });
    document.querySelectorAll('[data-theme-pick]').forEach(btn => {
      btn.addEventListener('click', () => applyStudioTheme(btn.dataset.themePick));
    });
  });

  window.addEventListener('storage', (e) => {
    if (e.key === THEME_KEY && e.newValue) applyStudioTheme(e.newValue);
  });
})();
