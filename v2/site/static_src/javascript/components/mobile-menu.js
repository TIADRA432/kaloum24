const FOCUSABLE_SELECTOR = [
    'a[href]',
    'button:not([disabled])',
    'input:not([disabled])',
    'select:not([disabled])',
    'textarea:not([disabled])',
    '[tabindex]:not([tabindex="-1"])',
].join(', ');

class MobileMenu {
    static selector() {
        return '[data-mobile-menu-toggle]';
    }

    constructor(node) {
        this.node = node;
        this.body = document.querySelector('body');
        this.mobileMenu = document.querySelector('[data-mobile-menu-content]');
        this.headerLogo = document.querySelector('[data-header-logo]');
        this.handleKeydown = this.handleKeydown.bind(this);

        if (!this.mobileMenu) {
            return;
        }

        this.bindEventListeners();
    }

    bindEventListeners() {
        this.node.addEventListener('click', () => {
            if (this.isOpen()) {
                this.close(true);
            } else {
                this.open();
            }
        });
    }

    isOpen() {
        return !this.mobileMenu.classList.contains('invisible');
    }

    getFocusableElements() {
        const items = Array.from(
            this.mobileMenu.querySelectorAll(FOCUSABLE_SELECTOR),
        ).filter((el) => el.offsetParent !== null);
        return [this.node, ...items];
    }

    handleKeydown(event) {
        if (!this.isOpen()) {
            return;
        }

        if (event.key === 'Escape') {
            event.preventDefault();
            this.close(true);
            return;
        }

        if (event.key === 'Tab') {
            const focusable = this.getFocusableElements();
            if (focusable.length === 0) {
                return;
            }
            const first = focusable[0];
            const last = focusable[focusable.length - 1];
            const active = document.activeElement;

            if (event.shiftKey && active === first) {
                event.preventDefault();
                last.focus();
            } else if (!event.shiftKey && active === last) {
                event.preventDefault();
                first.focus();
            }
        }
    }

    open() {
        this.node.classList.add('mobile-menu-is-open');
        this.headerLogo?.classList.add('mobile-menu-is-open');
        this.node.setAttribute('aria-expanded', 'true');
        this.node.setAttribute('aria-label', 'Fermer le menu');
        this.body?.classList.add('no-scroll');

        // Make sure that the page is not scrollable. Only the drawer.
        document.body.style.overflowY = 'hidden';

        // Open the mobile menu. Mobile menu slides from the right.
        this.mobileMenu.setAttribute('role', 'dialog');
        this.mobileMenu.setAttribute('aria-modal', 'true');
        this.mobileMenu.classList.remove('invisible');
        this.mobileMenu.classList.remove('translate-x-full');
        this.mobileMenu.classList.add('translate-x-0');

        document.addEventListener('keydown', this.handleKeydown);

        // Focus on the first focusable item in the mobile menu.
        const firstItem = this.mobileMenu.querySelector(FOCUSABLE_SELECTOR);
        firstItem?.focus();
    }

    close(restoreFocus = false) {
        this.node.classList.remove('mobile-menu-is-open');
        this.headerLogo?.classList.remove('mobile-menu-is-open');
        this.node.setAttribute('aria-expanded', 'false');
        this.node.setAttribute('aria-label', 'Ouvrir le menu');
        this.body?.classList.remove('no-scroll');

        // Set the page to be scrollable.
        document.body.style.overflowY = 'visible';

        // Close the mobile menu.
        this.mobileMenu.removeAttribute('role');
        this.mobileMenu.removeAttribute('aria-modal');
        this.mobileMenu.classList.add('invisible');
        this.mobileMenu.classList.add('translate-x-full');
        this.mobileMenu.classList.remove('translate-x-0');

        document.removeEventListener('keydown', this.handleKeydown);

        if (restoreFocus) {
            this.node.focus();
        }
    }
}

export default MobileMenu;
