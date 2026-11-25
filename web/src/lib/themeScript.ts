export const THEME_STORAGE_KEY = 'celeris-theme';

/**
 * Runs in <head> before first paint: sets data-theme from the saved choice so there is no flash of the wrong theme.
 * "System" leaves the attribute off and the stylesheet follows prefers-color-scheme. Storage may be blocked.
 */
export const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem('${THEME_STORAGE_KEY}');if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t)}catch(e){}})()`;
