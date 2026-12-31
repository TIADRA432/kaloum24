class ThemeToggle {
    static selector() {
        return '[data-theme-toggle]';
    }

    static getPreferredTheme() {
        try {
            const stored = localStorage.getItem('theme');
            if (stored === 'dark' || stored === 'light') {
                return stored;
            }
        } catch (e) {
            // Storage unavailable (private mode, restricted context).
        }
        return window.matchMedia &&
            window.matchMedia('(prefers-color-scheme: dark)').matches
            ? 'dark'
            : 'light';
    }

    static applyTheme(theme, persist = false) {
        const root = document.documentElement;
        const isDark = theme === 'dark';

        root.classList.add('theme');
        root.classList.toggle('dark', isDark);
        root.classList.toggle('light', !isDark);

        document.querySelectorAll(ThemeToggle.selector()).forEach((input) => {
            input.checked = isDark;
        });

        if (persist) {
            try {
                localStorage.setItem('theme', isDark ? 'dark' : 'light');
            } catch (e) {
                // Ignore storage quota / access errors.
            }
        }
    }

    constructor(node) {
        this.toggleSwitch = node;
        this.switchTheme = this.switchTheme.bind(this);

        ThemeToggle.applyTheme(ThemeToggle.getPreferredTheme(), false);
        this.bindEvents();
    }

    bindEvents() {
        this.toggleSwitch.addEventListener('change', this.switchTheme, false);

        if (!ThemeToggle.mediaListenerBound && window.matchMedia) {
            const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
            const onSystemChange = (event) => {
                let stored = null;
                try {
                    stored = localStorage.getItem('theme');
                } catch (e) {
                    stored = null;
                }
                if (stored !== 'dark' && stored !== 'light') {
                    ThemeToggle.applyTheme(
                        event.matches ? 'dark' : 'light',
                        false,
                    );
                }
            };
            if (typeof mediaQuery.addEventListener === 'function') {
                mediaQuery.addEventListener('change', onSystemChange);
            } else if (typeof mediaQuery.addListener === 'function') {
                mediaQuery.addListener(onSystemChange);
            }
            ThemeToggle.mediaListenerBound = true;
        }
    }

    switchTheme(e) {
        ThemeToggle.applyTheme(e.target.checked ? 'dark' : 'light', true);
    }
}

ThemeToggle.mediaListenerBound = false;

export default ThemeToggle;
