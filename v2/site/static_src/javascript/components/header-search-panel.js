import { hideDropdownElement, showDropdownElement } from './utils';

class HeaderSearch {
    static selector() {
        return '[data-toggle-search-panel]';
    }

    constructor(node) {
        this.searchToggleButton = node;
        this.searchDropdown = document.querySelector('[data-search-panel]');
        this.searchDropdownContent = this.searchDropdown?.querySelector(
            '[data-search-content]',
        );
        this.searchInput = this.searchDropdown?.querySelector(
            '[data-search-input]',
        );
        this.handleKeydown = this.handleKeydown.bind(this);
        this.handleGlobalShortcut = this.handleGlobalShortcut.bind(this);

        if (!this.searchDropdown || !this.searchDropdownContent) {
            return;
        }

        this.bindEvents();
    }

    isOpen() {
        return !this.searchDropdown.classList.contains('invisible');
    }

    openSearch() {
        showDropdownElement(this.searchDropdown);
        this.searchToggleButton.setAttribute('aria-expanded', 'true');
        this.searchToggleButton.setAttribute(
            'aria-label',
            'Fermer la recherche',
        );

        // Make sure that the page is not scrollable.
        document.body.style.overflowY = 'hidden';
        document.addEventListener('keydown', this.handleKeydown);

        // Focus on the input.
        this.searchInput?.focus();
    }

    closeSearch(restoreFocus = false) {
        hideDropdownElement(this.searchDropdown);
        this.searchToggleButton.setAttribute('aria-expanded', 'false');
        this.searchToggleButton.setAttribute(
            'aria-label',
            'Afficher la recherche',
        );

        // Set the page to be scrollable.
        document.body.style.overflowY = 'visible';
        document.removeEventListener('keydown', this.handleKeydown);

        if (restoreFocus) {
            this.searchToggleButton.focus();
        }
    }

    handleKeydown(event) {
        if (event.key === 'Escape' && this.isOpen()) {
            event.preventDefault();
            this.closeSearch(true);
        }
    }

    handleGlobalShortcut(event) {
        if (
            (event.ctrlKey || event.metaKey) &&
            event.key.toLowerCase() === 'k'
        ) {
            const target = event.target;
            const isEditable =
                target &&
                (target.tagName === 'INPUT' ||
                    target.tagName === 'TEXTAREA' ||
                    target.tagName === 'SELECT' ||
                    target.isContentEditable);
            if (!isEditable || this.isOpen()) {
                event.preventDefault();
                if (this.isOpen()) {
                    this.closeSearch(true);
                } else {
                    this.openSearch();
                }
            }
        }
    }

    bindEvents() {
        this.searchToggleButton.addEventListener('click', (e) => {
            e.preventDefault();

            if (!this.isOpen()) {
                this.openSearch();
            } else {
                this.closeSearch(true);
            }
        });

        this.searchDropdown.addEventListener('click', (e) => {
            // Close the dropdown if clicking anywhere else on the page
            if (!this.searchDropdownContent.contains(e.target)) {
                this.closeSearch(false);
            }
        });

        document.addEventListener('keydown', this.handleGlobalShortcut);
    }
}

export default HeaderSearch;
