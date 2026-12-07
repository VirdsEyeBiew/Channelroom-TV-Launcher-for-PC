(host, title, request, duration, restore = false) => {
    const site = location.hostname.toLowerCase().replace(/^www\./, "");
    if (site !== host && !site.endsWith("." + host)) return;
    if (window.__channelroomProviderSearch?.request === request) return;
    window.__channelroomProviderSearch?.stop();

    const listeners = new AbortController();
    let timer, lastFilled, filledAt, filledAddress, inserting, allowedOpener;
    const opened = new WeakMap();
    const typed = new WeakSet();
    const end = Date.now() + duration;
    const stop = () => {
        clearTimeout(timer);
        listeners.abort();
        task.active = false;
        task.finishedAt = performance.now();
    };
    const task = window.__channelroomProviderSearch = {request, stop, active: true};
    const finish = state => {
        stop();
        task.state = state;
        window.chrome?.webview?.postMessage({channelroomProviderSearch: request, state});
    };
    const searchWord = /\b(?:search|find|buscar|rechercher)\b/i;
    const words = text => text.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[_-]/g, " ");
    const label = el => words(["aria-label", "title", "placeholder", "id", "name", "data-testid", "data-action"]
        .map(attr => el.getAttribute(attr) || "").join(" "));
    const visible = el => {
        if (el.closest('[hidden],[inert],[aria-hidden="true"]')
                || !el.checkVisibility({opacityProperty: true, visibilityProperty: true})) return false;
        const rect = el.getBoundingClientRect();
        if (rect.width <= 2 || rect.height <= 2 || rect.right <= 0 || rect.bottom <= 0
                || rect.top >= innerHeight || rect.left >= innerWidth) return false;
        const x = (Math.max(0, rect.left) + Math.min(innerWidth, rect.right)) / 2;
        const y = (Math.max(0, rect.top) + Math.min(innerHeight, rect.bottom)) / 2;
        const hit = document.elementFromPoint(x, y);
        return el === hit || el.contains(hit);
    };
    const control = 'button,a[href],[role="button"],input[type="submit"],summary';
    const searchButton = el => !el.matches(":disabled,[aria-disabled=true]") && visible(el)
        && (searchWord.test(label(el)) || /^(?:open )?(?:search|find)(?: (?:movies|shows|titles))?$/i.test(el.textContent.trim())
            || /^\/(?:[^/?#]+\/)?search(?:[/?#]|$)/i.test(el.getAttribute("href") || "")
            || el.matches('.search-icon,.search-toggle,.search-button,[data-icon="search"]')
            || el.querySelector('[data-icon="magnifying-glass"],[data-lucide="search"],.lucide-search'));
    const openSearch = element => {
        const previous = opened.get(element);
        if (previous && (previous.count >= 4 || Date.now() - previous.at < 700)) return;
        opened.set(element, {at: Date.now(), count: (previous?.count || 0) + 1});
        if (site === "movy.sx" && element.matches('[aria-expanded="false"]') && window.chrome?.webview) {
            allowedOpener = element;
            const rect = element.getBoundingClientRect();
            window.chrome.webview.postMessage({channelroomProviderSearch: request, state:"open",
                point: [rect.x + rect.width / 2, rect.y + rect.height / 2]});
        } else element.click();
    };
    function searchInput(el) {
        if (el.matches(":disabled,[readonly],[aria-disabled=true]") || !visible(el)) return false;
        if (el.form?.querySelector('input[type="password"]')) return false;
        return el.matches('input[type="search"],[role="searchbox"]')
            || !!el.closest('[role="search"],search') || searchWord.test(label(el))
            || el.matches('input[name="q"],input[name="query"]');
    }

    // Leave Channelroom's navigation available while reserving the provider page
    // for the bounded search transaction. CDP delivers the opener and title as trusted input.
    const ownInput = event => {
        if (!event.isTrusted) return;
        if (event.type === "beforeinput" && event.target === inserting && event.data === title) return;
        if (event.type !== "beforeinput" && allowedOpener?.contains(event.target)
                && /^(?:pointer|mouse|click)/.test(event.type)) {
            if (event.type === "click") allowedOpener = null;
            return;
        }
        event.preventDefault();
        event.stopImmediatePropagation();
    };
    for (const event of ["pointerdown","pointerup","mousedown","mouseup","click","keydown","keypress","keyup","beforeinput"])
        window.addEventListener(event, ownInput, {capture:true, signal:listeners.signal});

    function submit(input) {
        const liveCatalog = ["popcornmovies.st", "dramahq.tv", "vivarium.st", "movy.sx"].includes(site);
        if (restore || liveCatalog) {
            finish("search-open");
            return;
        }
        if (location.href !== filledAddress || (input.getAttribute("aria-expanded") === "true"
                && input.getAttribute("aria-controls")?.split(/\s+/).some(id =>
                    document.getElementById(id)?.querySelector('[role="option"],[role="listitem"]')))) {
            finish("done");
            return;
        }
        const form = input.form || input.closest("form");
        if (form && !form.querySelector('input[type="password"]')
                && new URL(form.action, location.href).origin === location.origin) {
            const button = [...form.querySelectorAll(control)].find(searchButton);
            finish("done");
            if (button && (!button.formAction || new URL(button.formAction).origin === location.origin)) button.click();
            else HTMLFormElement.prototype.requestSubmit.call(form);
            return;
        }
        const group = input.closest('[role="search"],search') || input.parentElement?.parentElement;
        const button = group && [...group.querySelectorAll(control)].find(el => searchButton(el)
            && !el.matches('[aria-expanded],[aria-haspopup],summary')
            && /^(?:search|find|submit search)(?: (?:titles|movies|shows))?$/i.test(
                (el.getAttribute("aria-label") || el.title || el.textContent).trim()));
        if (button && !form && (!button.href || new URL(button.href).origin === location.origin)) {
            finish("done");
            button.click();
            return;
        }
        if (window.chrome?.webview) finish("enter");
        else {
            finish("done");
            for (const type of ["keydown", "keypress", "keyup"])
                input.dispatchEvent(new KeyboardEvent(type, {key:"Enter", code:"Enter", keyCode:13, which:13, bubbles:true, cancelable:true}));
        }
    }

    function tick() {
        if (Date.now() >= end) return finish("unavailable");
        if (lastFilled && location.href !== filledAddress) return finish("done");
        const fields = [...document.querySelectorAll('input:not([type]),input[type="text"],input[type="search"],textarea[role="searchbox"],[role="searchbox"][contenteditable="true"]')]
            .filter(searchInput);
        const input = fields.includes(document.activeElement) ? document.activeElement : fields[0];
        const controls = [...document.querySelectorAll(control)];
        const collapsedSearch = controls.find(el => el.matches('[aria-expanded="false"]') && searchButton(el)
            && (!el.href || new URL(el.href).origin === location.origin));
        if (site === "movy.sx" && collapsedSearch && !lastFilled
                && !(input && input.closest('[role="dialog"],dialog,[role="search"]'))) {
            openSearch(collapsedSearch);
            timer = setTimeout(tick, 125);
            return;
        }
        if (input) {
            const current = input.isContentEditable ? input.textContent : input.value;
            if (site === "popcornmovies.st" && /what you feel like watching/i.test(input.placeholder)) {
                const scope = input.closest('[role="dialog"],dialog') || input.parentElement?.parentElement?.parentElement;
                const catalog = scope && [...scope.querySelectorAll('button,[role="tab"]')].find(el =>
                    !opened.has(el) && visible(el) && /^(?:catalog|title|titles|keyword|search|classic)$/i.test(
                        (el.getAttribute("aria-label") || el.textContent).trim()));
                if (catalog) openSearch(catalog);
            }
            if (input !== lastFilled || current !== title) {
                input.focus({preventScroll:true});
                lastFilled = input;
                filledAt = Date.now();
                filledAddress = location.href;
                if (current !== title) {
                    if (window.chrome?.webview && input.select && !typed.has(input)) {
                        typed.add(input);
                        inserting = input;
                        input.select();
                        window.chrome.webview.postMessage({channelroomProviderSearch: request, state:"fill"});
                    } else {
                        const prototype = input instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                        if (input.isContentEditable) input.textContent = title;
                        else Object.getOwnPropertyDescriptor(prototype, "value").set.call(input, title);
                        input.dispatchEvent(new InputEvent("input", {bubbles:true, composed:true, data:title, inputType:"insertReplacementText"}));
                        input.dispatchEvent(new Event("change", {bubbles:true}));
                    }
                }
            } else if (Date.now() - filledAt >= 450) {
                if (document.activeElement !== input) input.focus({preventScroll:true});
                submit(input);
                return;
            }
        } else {
            const opener = collapsedSearch || controls.find(el => searchButton(el)
                && !el.matches('[aria-expanded="true"],[role="tab"],[aria-pressed]')
                && (!el.href || new URL(el.href).origin === location.origin));
            if (opener) openSearch(opener);
        }
        timer = setTimeout(tick, 125);
    }
    tick();
}
