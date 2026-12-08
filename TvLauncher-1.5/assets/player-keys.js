function channelroomMovieTitle() {
    const headings = [...document.querySelectorAll('main h1, article h1, h1, [itemprop="name"]')].filter(el => !el.closest('[role="alert"], [role="dialog"], nav, header'));
    const schema = document.querySelector('[itemtype$="/Movie"] [itemprop="name"], [itemtype$="/TVEpisode"] [itemprop="name"]');
    const candidates = [schema?.textContent,
        ...headings.map(el => el.textContent.trim() || el.querySelector('img')?.alt),
        navigator.mediaSession?.metadata?.title, document.querySelector('meta[property="og:title"]')?.content, document.title, document.querySelector('main img[class*="logo" i][alt]')?.alt];
    const provider = location.hostname.split('.').filter(part => part !== 'www')[0].toLowerCase();
    for (const candidate of candidates) {
        const title = candidate?.trim().split(/\s+[|—–]\s+|\s+-\s+Watch\s+/i)[0].trim();
        if (title && !/^fly\s*stream\s*[-|–—:]\s*(?:watch|free|movies)/i.test(title) && !/notifications?|enable alerts|allow access|sign in to/i.test(title) && !/^\d+$/.test(title) && title.toLowerCase().replace(/\s/g, '') !== provider) return title;
    }
    return '';
}
window.__channelroomMovieTitle = channelroomMovieTitle;
window.__channelroomCatalogLink = () => {
    for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
        try {
            const data = JSON.parse(script.textContent);
            const item = data.mainEntity || data;
            if (!["Movie", "TVEpisode"].includes(item["@type"])) continue;
            for (const link of [item.url, ...[].concat(item.sameAs || [])]) {
                if (typeof link === "string" && /^https:\/\/(?:www\.)?themoviedb\.org\/(?:movie|tv)\//i.test(link)) return link;
            }
        } catch {}
    }
    return "";
};
function channelroomVisibleVideos() {
    return [...(document.fullscreenElement?.matches("video")
        ? [document.fullscreenElement]
        : (document.fullscreenElement || document).querySelectorAll("video"))]
        .filter(video => video.readyState >= 1 && video.checkVisibility() && video.clientWidth && video.clientHeight)
        .sort((a, b) => Number(a.paused) - Number(b.paused) || b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight);
}

function channelroomEnterFullscreen(video) {
    let root = video.closest('video-js,.video-js,.plyr,.jwplayer,.html5-video-player,[data-fullscreen-container]');
    for (let element = video.parentElement; !root && element && element !== document.body; element = element.parentElement) {
        if ([...element.querySelectorAll('button,[role="button"],[role="slider"]')].some(control =>
            /^(?:play|pause|seek|full[ -]?screen|progress|captions?|subtitles?)\b/i.test(channelroomLabel(control)))) root = element;
    }
    root ||= video.parentElement === document.body ? video : video.parentElement;
    const request = ++channelroomFullscreenRequest;
    const expand = () => {
        if (request === channelroomFullscreenRequest) channelroomExpandElement(root, video);
    };
    if (!document.fullscreenEnabled) return expand();
    root.requestFullscreen().then(() => {
        if (request !== channelroomFullscreenRequest) document.exitFullscreen().catch(() => {});
    }).catch(expand);
}

// A player frame can block the Fullscreen API. In that case fill the WebView
// with the player and expand its iframe at every level up to the top page.
const channelroomFullscreenChannel = "channelroom-playback-fullscreen";
let channelroomFullscreenRequest = 0;
let channelroomExpandedElement, channelroomExpandedVideo, channelroomFullscreenStyle;

function channelroomExpandElement(element, video) {
    channelroomExpandedElement?.removeAttribute("data-channelroom-expanded-player");
    channelroomExpandedVideo?.removeAttribute("data-channelroom-expanded-video");
    channelroomExpandedElement = element;
    channelroomExpandedVideo = video;
    element.setAttribute("data-channelroom-expanded-player", "");
    video?.setAttribute("data-channelroom-expanded-video", "");
    if (!channelroomFullscreenStyle) {
        channelroomFullscreenStyle = document.createElement("style");
        channelroomFullscreenStyle.textContent = `
            [data-channelroom-expanded-player] {
                position:fixed !important; inset:0 !important; margin:0 !important;
                width:100vw !important; height:100vh !important; max-width:none !important;
                max-height:none !important; transform:none !important; z-index:2147483646 !important;
                background:#000 !important; border:0 !important; border-radius:0 !important;
            }
            [data-channelroom-expanded-video] {
                width:100% !important; height:100% !important; object-fit:contain !important;
            }`;
        (document.head || document.documentElement).append(channelroomFullscreenStyle);
    }
    if (window === top) window.chrome?.webview?.postMessage({channelroomExpandPlayer: true});
    else parent.postMessage({channel: channelroomFullscreenChannel, mode:"expanded"}, "*");
}

window.__channelroomSetPlaybackFullscreen = enabled => {
    if (!enabled) {
        ++channelroomFullscreenRequest;
        channelroomExpandedElement?.removeAttribute("data-channelroom-expanded-player");
        channelroomExpandedVideo?.removeAttribute("data-channelroom-expanded-video");
        channelroomExpandedElement = channelroomExpandedVideo = null;
        if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    } else {
        const [video] = channelroomVisibleVideos().filter(item => !item.loop || item.controls);
        if (video) return channelroomEnterFullscreen(video);
    }
    for (const frame of document.querySelectorAll("iframe,frame")) {
        if (!enabled || (frame.checkVisibility() && frame.clientWidth >= 160 && frame.clientHeight >= 90))
            frame.contentWindow?.postMessage({channel: channelroomFullscreenChannel, mode:enabled ? "enter" : "exit"}, "*");
    }
};

window.addEventListener("message", event => {
    if (event.data?.channel !== channelroomFullscreenChannel) return;
    const {mode} = event.data;
    if (mode === "expanded") {
        const frame = [...document.querySelectorAll("iframe,frame")].find(item => item.contentWindow === event.source);
        if (frame) channelroomExpandElement(frame);
    } else if (event.source === parent && (mode === "enter" || mode === "exit")) {
        window.__channelroomSetPlaybackFullscreen(mode === "enter");
    }
});

const channelroomWords = value => value.replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[_-]/g, " ");

// Send only search prefixes to the local keyboard, never password fields.
const channelroomIsSearch = element => element instanceof Element && (
        element.matches('[role="searchbox"][contenteditable="true"],textarea[role="searchbox"]')
        || element instanceof HTMLInputElement && !element.disabled && !element.readOnly
        && ["text", "search"].includes(element.type)
        && (element.type === "search" || element.closest('[role="search"]')
            || /\b(?:search|find|buscar|rechercher)\b/i.test(channelroomWords([element.placeholder,
                element.name, element.id, element.title, element.getAttribute("aria-label")].filter(Boolean).join(" ")))));
const channelroomSearchPrefix = field => typeof field.value === "string"
    && field.selectionStart !== null && field.selectionStart === field.selectionEnd
    ? field.value.slice(Math.max(0, field.selectionStart-80), field.selectionStart) : "";
const channelroomWrite = message => window.chrome?.webview?.postMessage(message);
addEventListener("pointerdown", event => {
    if (event.isTrusted && event.button === 0) channelroomWrite({channelroomPageClick: true});
}, true);
const channelroomLinkIntent = event => {
    if (!event.isTrusted || event.type === "keydown" && event.key !== "Enter" ||
        event.type === "pointerdown" && event.button !== 0) return;
    const anchor = event.composedPath().find(element => element instanceof HTMLAnchorElement &&
        /^https?:/.test(element.href) && !element.hasAttribute("download"));
    if (anchor) channelroomWrite({channelroomLinkIntent: anchor.href});
};
for (const type of ["pointerdown", "click", "keydown"])
    addEventListener(type, channelroomLinkIntent, true);

let channelroomSuggestions = false;
const channelroomPlainEditor = element => element instanceof Element && (
    element.matches('textarea,[contenteditable="true"]')
    || element instanceof HTMLInputElement && ['text', 'search'].includes(element.type)
) && !element.matches('[readonly],[disabled]') && !element.matches(
    '[autocomplete*="password" i],[autocomplete*="one-time" i],[autocomplete^="cc-" i]');
addEventListener("message", event => {
    if (event.source !== parent || window === top || typeof event.data?.channelroomSuggestions !== "boolean") return;
    window.__channelroomSuggestions(event.data.channelroomSuggestions);
});
window.__channelroomSuggestions = enabled => {
    channelroomSuggestions = enabled;
    if (enabled && channelroomPlainEditor(document.activeElement)) {
        channelroomWrite({channelroomKeyboardPrefix: channelroomSearchPrefix(document.activeElement)});
    }
    for (const frame of document.querySelectorAll("iframe,frame"))
        frame.contentWindow?.postMessage({channelroomSuggestions: enabled}, "*");
};

addEventListener("keydown", event => {
    if (!event.isTrusted || event.ctrlKey || event.metaKey || event.key.length !== 1 ||
        !event.composedPath().some(element => channelroomPlainEditor(element) ||
            element instanceof HTMLInputElement && element.type === "password")) return;
    channelroomWrite({channelroomPhysicalTyping: true});
}, true);
addEventListener("input", event => {
    const field = event.composedPath().find(channelroomIsSearch);
    if (field) window.chrome?.webview?.postMessage({channelroomKeyboardPrefix: channelroomSearchPrefix(field),
        ...(event.isTrusted && window === top ? {searchAddress:location.href, searchQuery:String(field.value || "").slice(0,300)} : {})});
    else if (channelroomSuggestions) {
        const editor = event.composedPath().find(channelroomPlainEditor);
        channelroomWrite({channelroomKeyboardPrefix: editor ? channelroomSearchPrefix(editor) : null});
    }
}, true);
addEventListener("focusin", event => {
    if (channelroomSuggestions) {
        const editor = event.composedPath().find(channelroomPlainEditor);
        channelroomWrite({channelroomKeyboardPrefix: editor ? channelroomSearchPrefix(editor) : null});
    }
}, true);
addEventListener("click", event => {
    const search = window.__channelroomProviderSearch;
    if (!event.isTrusted || search?.active || performance.now() - (search?.finishedAt ?? -Infinity) < 800) return;
    const path = event.composedPath();
    const field = path.find(channelroomIsSearch);
    if (field) {
        setTimeout(() => !window.__channelroomProviderSearch?.active && window.chrome?.webview?.postMessage({channelroomSearchField: true, prefix: channelroomSearchPrefix(field),
            ...(window === top ? {searchAddress:location.href, searchQuery:String(field.value || "").slice(0,300)} : {})}), 0);
        return;
    }
    const button = path.find(element => element instanceof Element && element.matches('button,[role="button"]')
        && /^(?:open )?search(?: (?:titles|movies|shows))?$/i.test(channelroomLabel(element)));
    if (!button) return;
    let remaining = 8;
    const focusSearch = () => {
        if (window.__channelroomProviderSearch?.active) return;
        if (channelroomIsSearch(document.activeElement)) {
            window.chrome?.webview?.postMessage({channelroomSearchField: true, prefix: channelroomSearchPrefix(document.activeElement),
                ...(window === top ? {searchAddress:location.href, searchQuery:String(document.activeElement.value || "").slice(0,300)} : {})});
        }
        else if (--remaining) setTimeout(focusSearch, 75);
    };
    setTimeout(focusSearch, 0);
}, true);

let channelroomSnap = false;
let channelroomScannedAt = -Infinity;
addEventListener("message", event => {
    if (window !== top && event.source === parent && typeof event.data?.channelroomSnap === "boolean") {
        window.__channelroomCursorSnap(event.data.channelroomSnap);
    }
});
window.__channelroomCursorSnap = enabled => {
    channelroomSnap = enabled;
    for (const frame of document.querySelectorAll("iframe,frame"))
        frame.contentWindow?.postMessage({channelroomSnap: enabled}, "*");
};
addEventListener("pointermove", event => {
    if (!channelroomSnap || !event.isTrusted || event.buttons || performance.now() - channelroomScannedAt < 40) return;
    channelroomScannedAt = performance.now();
    const {clientX: x, clientY: y} = event;
    const selector = 'a[href],button,input:not([type="range"]),select,textarea,summary,[role="button"],[role="link"],[role="menuitem"],[role="tab"]';
    let offset = null;
    let distance = 42;
    for (const [dx, dy] of [[0,0],[-11,0],[11,0],[0,-11],[0,11]]) {
        const control = document.elementFromPoint(x + dx, y + dy)?.closest(selector);
        if (!control || control.matches(':disabled,[aria-disabled="true"],input[type="hidden"]')) continue;
        const box = control.getBoundingClientRect();
        const centerX = box.left + box.width / 2;
        const centerY = box.top + box.height / 2;
        const delta = Math.hypot(centerX - x, centerY - y);
        if (delta >= distance || !control.contains(document.elementFromPoint(centerX, centerY))) continue;
        offset = [centerX - x, centerY - y, devicePixelRatio];
        distance = delta;
    }
    channelroomWrite({channelroomWebSnap: offset});
}, {capture: true, passive: true});

if (window === top) addEventListener("DOMContentLoaded", () => {
    channelroomWrite({channelroomPointerReady: true});
}, {once: true});

addEventListener("playing", event => {
    if (event.target instanceof HTMLVideoElement && event.target.checkVisibility() && !event.target.loop)
        window.chrome?.webview?.postMessage({channelroomPlaybackVisible: true});
}, true);

// Keep playback inside Channelroom, including players in embedded frames.
function channelroomCloseFloatingVideo() {
    if (document.pictureInPictureElement) document.exitPictureInPicture().catch(() => {});
    window.documentPictureInPicture?.window?.close();
}
addEventListener("enterpictureinpicture", channelroomCloseFloatingVideo, true);
addEventListener("pagehide", channelroomCloseFloatingVideo);
addEventListener("visibilitychange", () => {
    if (document.hidden) channelroomCloseFloatingVideo();
});
addEventListener("playing", event => {
    if (event.target instanceof HTMLVideoElement) event.target.disablePictureInPicture = true;
}, true);

// Playback may live in an embedded frame. Each document only resumes videos
// that it paused for My Lists and that still have the same source.
(() => {
    const channel = "channelroom-lists-playback-v1";
    const paused = new Map();
    let listsOpen = false;
    function pause(video) {
        if (!video.paused && !video.ended) {
            paused.set(video, video.currentSrc);
            video.pause();
        }
    }
    addEventListener("play", event => {
        if (listsOpen && event.target instanceof HTMLVideoElement) pause(event.target);
    }, true);
    addEventListener("load", event => {
        if (listsOpen && event.target instanceof HTMLIFrameElement)
            event.target.contentWindow?.postMessage({channel, open: true}, "*");
    }, true);
    function update(open) {
        if (open === listsOpen) return;
        listsOpen = open;
        if (open) {
            document.querySelectorAll("video").forEach(pause);
        } else {
            for (const [video, source] of paused) {
                if (video.isConnected && video.currentSrc === source && !video.ended) video.play().catch(() => {});
            }
            paused.clear();
        }
        for (let index = 0; index < frames.length; index++) frames[index].postMessage({channel, open}, "*");
    }
    window.__channelroomListsPlayback = update;
    addEventListener("message", event => {
        if (window !== top && event.source === parent && event.data?.channel === channel
                && typeof event.data.open === "boolean") update(event.data.open);
    });
})();

// DramaHQ's Explore filters live in the site’s UI rather than in its URL.
(() => {
    if (location.hostname.replace(/^www\./, "") !== "dramahq.tv") return;
    const key = "channelroom.dramahq.explore.v1";
    const explore = () => location.pathname.replace(/\/$/, "") === "/explore";
    const optionId = /^filter-(formats|countries|years|genres|tags|language|sort)-opt-[\w-]+$/;
    const mediaId = /^filter-types-(?:all|movie|tv)$/;
    const menuSingles = new Set(["language", "sort", "types"]);
    const button = id => document.querySelector(`[data-testid="${CSS.escape(id)}"]`);
    const genreState = element => element.querySelector(".lucide-minus") ? 2 : element.querySelector(".lucide-plus") ? 1 : 0;
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    const shown = element => element && channelroomUsable(element);
    let edits = 0;
    function read() {
        try { return JSON.parse(localStorage.getItem(key) || "{}"); } catch { return {}; }
    }
    function store(state) {
        try { localStorage.setItem(key, JSON.stringify(state)); } catch {}
    }
    addEventListener("click", event => {
        if (!event.isTrusted || !explore()) return;
        const id = event.target.closest?.("button[data-testid]")?.dataset.testid || "";
        if (id === "filter-reset-btn") {
            edits++;
            store({});
            return;
        }
        const group = mediaId.test(id) ? "types" : optionId.exec(id)?.[1];
        if (!group) return;
        edits++;
        setTimeout(() => {
            const state = read();
            state[group] ||= {};
            if (menuSingles.has(group)) state[group] = {[id]: true};
            else if (group === "genres" && button(id)) {
                const value = genreState(button(id));
                if (value) state[group][id] = value;
                else delete state[group][id];
            } else if (state[group][id]) delete state[group][id];
            else state[group][id] = true;
            store(state);
        }, 0);
    }, true);

    async function restore() {
        const state = read();
        const startingEdits = edits;
        const restoring = () => explore() && edits === startingEdits;
        for (let tries = 0; tries < 20 && restoring() && !shown(button("filter-types-all")); tries++) await wait(100);
        for (const [group, values] of Object.entries(state)) {
            if (!restoring()) return;
            const choices = Object.entries(values).filter(([id]) =>
                group === "types" ? mediaId.test(id) : optionId.exec(id)?.[1] === group);
            if (!choices.length) continue;
            const trigger = button("filter-" + group);
            if (group !== "types" && !shown(button(choices[0][0]))) {
                if (!shown(trigger)) {
                    button("filter-expand-btn")?.click();
                    await wait(120);
                }
                if (shown(trigger)) trigger.click();
                await wait(120);
            }
            for (const [id, value] of choices) {
                if (!restoring()) return;
                const element = button(id);
                if (!shown(element)) continue;
                if (group === "genres") {
                    const steps = (Number(value) - genreState(element) + 3) % 3;
                    for (let step = 0; step < steps && restoring(); step++) {
                        button(id)?.click();
                        await wait(50);
                    }
                } else if (element.getAttribute("aria-pressed") !== "true" && !element.querySelector(".lucide-check")) {
                    element.click();
                    await wait(50);
                }
            }
            if (restoring() && group !== "types" && shown(button(choices[0][0])) && shown(trigger)) trigger.click();
        }
    }
    let prior = false;
    setInterval(() => {
        const onExplore = explore();
        if (onExplore && !prior && Object.keys(read()).length) restore().catch(() => {});
        prior = onExplore;
    }, 300);
})();

// Persist only browse filter controls. Values are isolated to each web origin
// and route by WebView2's local storage and are restored through the page's UI.
(() => {
    const filter = /\b(?:filters?|genre|country|region|language|year|season|status|sort|ordering|rating|category|release)\b/i;
    const container = '[role="group"],fieldset,form,[data-filter],[class*="filter" i]';
    const controls = 'select,input[type="checkbox"],input[type="radio"],button[aria-pressed],[role="button"][aria-pressed]';
    const routeKey = () => "channelroom.filters.v1:" + location.pathname;
    function describe(element) {
        if (!element?.matches?.(controls) || element.disabled) return null;
        const scope = element.closest(container);
        const identity = element.name || element.id || element.getAttribute("aria-label")
            || (element.matches("button,[role=button]") ? channelroomLabel(element) : "");
        const label = channelroomWords([
            identity, element.getAttribute("aria-label"),
            ...[...element.labels || []].map(node => node.textContent),
            scope?.getAttribute("aria-label"), scope?.className, scope?.querySelector("legend")?.textContent,
        ].filter(Boolean).join(" "));
        if (!identity || identity.length > 160 || !filter.test(label)) return null;
        if (element.matches("input")) return [element.type + ":" + identity + ":" + element.value, element.checked];
        if (element.matches("select")) return ["select:" + identity, [...element.selectedOptions].map(option => option.value)];
        return ["button:" + identity, element.getAttribute("aria-pressed") === "true"];
    }
    function read(key) {
        try { return JSON.parse(localStorage.getItem(key) || "{}"); }
        catch { return {}; }
    }
    for (const kind of ["change", "click"]) {
        addEventListener(kind, event => {
            if (!event.isTrusted) return;
            const field = event.target.closest?.(controls);
            const key = routeKey();
            setTimeout(() => {
                const entry = describe(field);
                if (!entry) return;
                const state = {...read(key), [entry[0]]: entry[1]};
                try { localStorage.setItem(key, JSON.stringify(state)); } catch {}
            }, 0);
        }, true);
    }
    addEventListener("DOMContentLoaded", () => {
        const key = routeKey();
        const state = read(key);
        const explicit = [...new URLSearchParams(location.search).keys()].some(name => filter.test(channelroomWords(name)));
        if (!Object.keys(state).length || explicit) return;
        let tries = 16;
        const restore = () => {
            if (routeKey() !== key) return;
            for (const element of document.querySelectorAll(controls)) {
                const entry = describe(element);
                if (!entry || !Object.hasOwn(state, entry[0])) continue;
                const value = state[entry[0]];
                if (!channelroomUsable(element)) continue;
                if (Array.isArray(value)) {
                    if (!value.every(item => [...element.options].some(option => option.value === item))) continue;
                    if (JSON.stringify(value) !== JSON.stringify(entry[1])) {
                        for (const option of element.options) option.selected = value.includes(option.value);
                        element.dispatchEvent(new Event("change", {bubbles: true}));
                    }
                } else if (typeof value === "boolean" && value !== entry[1]) {
                    if (element.type === "radio" && !value) continue;
                    element.click();
                }
                delete state[entry[0]];
            }
            if (--tries && Object.keys(state).length) setTimeout(restore, 150);
        };
        setTimeout(restore, 0);
    }, {once: true});
})();

const channelroomCaptionLabel = /^(?:(?:toggle|show|hide|select|choose|change|enable|disable|turn (?:on|off))\s+)?(?:closed[ -]captions?|captions?|subtitles?|cc|audio\s*(?:&|and|\/)\s*subtitles?)\b/i;
const channelroomCaptionHeading = /^(?:subtitles?|captions?|closed captions)(?:\s*(?:&|and|\/)\s*(?:cc|subtitles?|captions?))?$/i;
const channelroomCaptionOff = /^(?:off|none|disabled?|hide|no (?:subtitles?|captions?))\b/i;
const channelroomLabel = element => (element.getAttribute("aria-label") || element.title
    || element.getAttribute("data-tooltip") || element.textContent).trim();
const channelroomUsable = element => !element.matches(':disabled,[aria-disabled="true"]')
    && !element.closest('[aria-hidden="true"],[inert]') && element.checkVisibility({visibilityProperty: true});
const channelroomCaptionChoices = 'button,[role="button"],[role="option"],[role="menuitemradio"],[role="menuitem"],[tabindex]:not([tabindex="-1"])';
const channelroomCaptionSource = /\b(?:blu[ -]?ray|web[ .\u2010-\u2015-]?(?:dl|rip)|hdtv|dvd(?:rip)?|brrip|hdrip|synced to your copy|same kind of source)\b|\.(?:srt|vtt|ass|ssa)\b/i;
const channelroomLanguageGroup = /^[\p{L}\p{M}][\p{L}\p{M}\p{Zs}()'-]*\s+\d+\s*[›»⌄▾]?$/u;
const channelroomPause = ms => new Promise(resolve => setTimeout(resolve, ms));

function channelroomCaptionRowText(row) {
    const walker = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
    const parts = [];
    for (let text = walker.nextNode(); text; text = walker.nextNode()) {
        if (text.nodeValue.trim()) parts.push(text.nodeValue.trim());
    }
    return parts.join(" ").replace(/\s+/g, " ");
}

function channelroomGroupedCaptionPanel() {
    // Some sites mount a subtitle picker beside the player or in a portal.
    for (const search of document.querySelectorAll('input[placeholder],input[aria-label]')) {
        const label = [search.placeholder, search.getAttribute("aria-label")].filter(Boolean).join(" ");
        if (!channelroomUsable(search) || !/\b(?:find|search|filter|choose|select)\s+(?:a\s+)?(?:languages?|subtitles?|captions?)\b/i.test(label)) continue;
        for (let panel = search.parentElement; panel && panel !== document.body; panel = panel.parentElement) {
            const hasTitle = [...panel.querySelectorAll('h1,h2,h3,h4,[role="heading"],span,div')].some(element =>
                element.childElementCount === 0 && channelroomCaptionHeading.test(element.textContent.trim())
                && channelroomUsable(element));
            if (hasTitle || channelroomCaptionHeading.test(panel.getAttribute("aria-label") || "")) return panel;
        }
    }
    return [...document.querySelectorAll('[role="dialog"],[role="menu"],[role="listbox"],[role="group"],[aria-labelledby]')].find(panel =>
        channelroomUsable(panel) && channelroomCaptionHeading.test(panel.getAttribute("aria-label")
            || document.getElementById(panel.getAttribute("aria-labelledby"))?.textContent.trim() || panel.title || "")
        && panel.querySelector(channelroomCaptionChoices)) || null;
}

async function channelroomSelectGroupedCaptions(panel) {
    const attempted = new Set();
    for (let checks = 0; checks < 20 && panel.isConnected && channelroomUsable(panel); checks++) {
        const visible = [...panel.querySelectorAll(channelroomCaptionChoices)].filter(element =>
            channelroomUsable(element) && !element.querySelector(channelroomCaptionChoices));
        const source = visible.find(element => {
            const label = channelroomLabel(element);
            if (!label || channelroomCaptionOff.test(label) || element.hasAttribute("aria-expanded")) return false;
            return element.matches("[data-subtitle-id],[data-track-id]")
                || channelroomCaptionSource.test(label + " " + channelroomCaptionRowText(element));
        });
        if (source) {
            source.click();
            return true;
        }
        const group = visible.find(element => !attempted.has(element) && element.getAttribute("aria-expanded") !== "true"
            && (element.hasAttribute("data-language")
                || channelroomLanguageGroup.test(channelroomCaptionRowText(element))));
        if (!group && attempted.size === 0) {
            const flat = visible.find(element => element.matches('[role="option"],[role="menuitemradio"],[aria-checked],[data-language]')
                && channelroomLabel(element) && !channelroomCaptionOff.test(channelroomLabel(element)));
            if (flat) {
                flat.click();
                return true;
            }
        }
        // Give asynchronous language results time to render before trying another language.
        if (group && (attempted.size === 0 || checks % 8 === 0)) {
            attempted.add(group);
            group.click();
        }
        await channelroomPause(100);
    }
    return "manual";
}

function channelroomFocusSubtitles(panel) {
    const target = [...panel.querySelectorAll(channelroomCaptionChoices)].find(element => {
        const label = channelroomLabel(element);
        return channelroomUsable(element) && !element.querySelector(channelroomCaptionChoices) && label
            && !channelroomCaptionOff.test(label)
            && !/^(?:close|back|style|speed|timing|upload|subtitles?|captions?)\b|^[+-]?\d+(?:\.\d+)?\s*s?$/i.test(label);
    });
    target?.focus({preventScroll: true});
    return "manual";
}

async function channelroomFlyStreamCaptions(video, manual = false) {
    const drawer = () => [...document.querySelectorAll('[aria-label="Playback settings" i]')]
        .find(panel => !panel.matches("button,[role=button]") && channelroomUsable(panel));
    if (!drawer()) {
        const nearbyGear = [...document.querySelectorAll('button[aria-label="Settings" i],button[aria-label="Playback settings" i]')]
            .filter(channelroomUsable);
        const gear = nearbyGear.find(button => video.parentElement?.contains(button))
            || (nearbyGear.length === 1 ? nearbyGear[0] : null);
        if (!gear) return false;
        gear.click();
    }
    let openedSubtitles = false;
    for (let attempt = 0; attempt < 16; attempt++) {
        const panel = channelroomGroupedCaptionPanel();
        if (panel) return manual ? channelroomFocusSubtitles(panel) : channelroomSelectGroupedCaptions(panel);
        const settings = drawer();
        if (!openedSubtitles && settings) {
            const subtitles = [...settings.querySelectorAll("button,[role=button]")].find(button =>
                channelroomUsable(button) && /^subtitles?(?:\s|$)/i.test(channelroomLabel(button))
                && !/^subtitles?\s+\d/i.test(channelroomLabel(button)));
            if (subtitles) {
                openedSubtitles = true;
                subtitles.click();
            }
        }
        await channelroomPause(100);
    }
    return openedSubtitles ? "manual" : false;
}

async function channelroomSelectCaptions(video, retry = true, manual = false) {
    const openPanel = channelroomGroupedCaptionPanel();
    if (openPanel) return manual ? channelroomFocusSubtitles(openPanel) : channelroomSelectGroupedCaptions(openPanel);

    const tracks = [...video.textTracks].filter(track => ["captions", "subtitles"].includes(track.kind));
    if (tracks.length && !manual) {
        const selected = tracks.some(track => track.mode === "showing");
        tracks.forEach((track, index) => { track.mode = !selected && index === 0 ? "showing" : "disabled"; });
        return true;
    }
    if (retry && location.hostname.replace(/^www\./, "") === "flystream.net") {
        const result = await channelroomFlyStreamCaptions(video, manual);
        if (result) return result;
    }

    const player = video.closest('video-js,.video-js,.plyr,.jwplayer,.html5-video-player,[data-player]');
    if (!manual && player?.matches(".jwplayer") && player.id && typeof window.jwplayer === "function") {
        const jw = window.jwplayer(player.id);
        const available = jw?.getCaptionsList?.() || [];
        const first = available.findIndex(track => track.label && !channelroomCaptionOff.test(track.label));
        if (first >= 0 && typeof jw.setCurrentCaptions === "function") {
            jw.setCurrentCaptions(jw.getCurrentCaptions?.() === first ? 0 : first);
            return true;
        }
    }
    const selector = player && [...player.querySelectorAll("select")].find(element =>
        channelroomUsable(element) && channelroomCaptionLabel.test(channelroomLabel(element)));
    if (selector) {
        if (manual) {
            selector.focus({preventScroll:true});
            return "manual";
        }
        const first = [...selector.options].find(option => !option.disabled && option.value
            && !channelroomCaptionOff.test(option.text));
        if (!first) return false;
        selector.selectedIndex = first.index;
        selector.dispatchEvent(new Event("change", {bubbles: true}));
        return true;
    }

    let control, settings, settingsScope;
    let scope = player || video.parentElement;
    for (let container = scope; container && !control; container = player ? null : container.parentElement) {
        const buttons = [...container.querySelectorAll(channelroomCaptionChoices)].filter(channelroomUsable);
        control = buttons.find(element => !/\b(?:report|issue|problem|not working)\b/i.test(channelroomLabel(element))
            && (channelroomCaptionLabel.test(channelroomLabel(element))
                || /ytp-subtitles-button|jw-icon-cc|vjs-subs-caps-button|(?:^|[\s_-])(?:subtitles?|captions?|cc)(?:[\s_-]|$)/i.test(
                    [element.className, element.dataset.testid, element.dataset.plyr, element.dataset.control].filter(Boolean).join(" "))));
        if (control) scope = container;
        if (!settings && container !== document.body && container !== document.documentElement) {
            settings = buttons.find(element => /^(?:(?:player|playback) )?settings$/i.test(channelroomLabel(element)));
            if (settings) settingsScope = container;
        }
    }
    if (control) settings = null;
    else {
        control = settings;
        if (settingsScope) scope = settingsScope;
    }
    if (!control) {
        if (!retry) return false;
        await channelroomPause(500);
        return video.isConnected && channelroomSelectCaptions(video, false, manual);
    }
    const items = '[role="menuitemradio"],[role="menuitemcheckbox"],[role="menuitem"],[role="option"],[data-language],.vjs-menu-item,.jw-settings-content-item'
        + (settings ? ",button,[role=button]" : "");
    const alreadyOpen = control.getAttribute("aria-expanded") === "true";
    const existing = new Map((alreadyOpen ? [] : [...scope.querySelectorAll(items)].filter(channelroomUsable))
        .map(element => [element, channelroomLabel(element)]));
    const visibleCaptionButtons = () => [...document.querySelectorAll(channelroomCaptionChoices)].filter(element =>
        channelroomUsable(element) && channelroomCaptionLabel.test(channelroomLabel(element))
        && !element.querySelector(channelroomCaptionChoices));
    const priorCaptionButtons = new Set(settings ? visibleCaptionButtons() : []);
    if (manual && control.classList.contains("ytp-subtitles-button")) {
        control.focus({preventScroll:true});
        return "manual";
    }
    if (!alreadyOpen) control.click();
    if (control.classList.contains("ytp-subtitles-button")) return true;
    let needsSubmenu = !!settings;
    let menuControl = control;
    // Custom players may mount their caption choices asynchronously.
    for (let attempt = 0; attempt < 12; attempt++) {
        await channelroomPause(80);
        const panel = channelroomGroupedCaptionPanel();
        if (panel) return manual ? channelroomFocusSubtitles(panel) : channelroomSelectGroupedCaptions(panel);
        const id = menuControl.getAttribute("aria-controls") || control.getAttribute("aria-controls");
        const menu = id && document.getElementById(id);
        const activeMenu = menu && channelroomUsable(menu) ? menu : null;
        const candidates = [...(activeMenu || scope).querySelectorAll(activeMenu ? items + ",button" : items)]
            .filter(element => channelroomUsable(element) && (activeMenu || existing.get(element) !== channelroomLabel(element)));
        if (needsSubmenu) {
            const subtitles = candidates.find(element => channelroomCaptionLabel.test(channelroomLabel(element)))
                || visibleCaptionButtons().find(element => !priorCaptionButtons.has(element));
            if (subtitles) {
                needsSubmenu = false;
                candidates.forEach(element => existing.set(element, channelroomLabel(element)));
                menuControl = subtitles;
                subtitles.click();
            }
            continue;
        }
        const first = candidates.find(element => {
            const label = channelroomLabel(element);
            return label && existing.get(element) !== label && !channelroomCaptionOff.test(label) && !channelroomCaptionLabel.test(label)
                && !/^(?:back|auto(?:matic)?|settings|quality|speed|audio|playback speed|style|timing|upload|close|show \d+ more)$/i.test(label)
                && !/^[+-]?\d+(?:\.\d+)?\s*s$/i.test(label);
        });
        if (first) {
            if (manual) {
                first.focus({preventScroll:true});
                return "manual";
            }
            first.click();
            return true;
        }
    }
    if (settings && needsSubmenu && settings.getAttribute("aria-expanded") === "true") settings.click();
    const openMenu = document.getElementById(menuControl.getAttribute("aria-controls") || control.getAttribute("aria-controls"));
    return !needsSubmenu && (alreadyOpen || menuControl.getAttribute("aria-expanded") === "true"
                            || openMenu && channelroomUsable(openMenu))
        ? "manual" : control.hasAttribute("aria-pressed");
}

// Query visible player frames and send the request to exactly one video, even
// when an embedded player is on a different origin.
(() => {
    const channel = "channelroom-captions-v1";
    let probe, pending, timeout, busy = false;
    function visibleFrames() {
        const root = document.fullscreenElement || document;
        const elements = root.matches?.("iframe,frame") ? [root] : [...root.querySelectorAll("iframe,frame")];
        return elements.filter(element => element.contentWindow && channelroomUsable(element));
    }
    function inspect(request) {
        const video = channelroomVisibleVideos()[0];
        probe = {request, video};
        for (const frame of visibleFrames()) {
            frame.contentWindow.postMessage({channel, request, type: "probe"}, "*");
        }
        if (!video) return null;
        return {playing: Number(!video.paused), area: video.clientWidth * video.clientHeight};
    }
    const announce = (request, available) => {
        if (window !== top) {
            top.postMessage({channel, request, type: "result", available}, "*");
        } else {
            if (pending?.request !== request) return;
            clearTimeout(timeout);
            const manual = pending.manual;
            pending = null;
            busy = false;
            if (manual) {
                if (!available) window.chrome?.webview?.postMessage({channelroomCaptionsMenuUnavailable: location.href});
            } else if (available === "manual") window.chrome?.webview?.postMessage({channelroomCaptionsManual: location.href});
            else if (!available) window.chrome?.webview?.postMessage({channelroomCaptionsUnavailable: location.href});
        }
    };
    const apply = (request, manual) => {
        const video = probe?.request === request && probe.video;
        if (!video?.isConnected) return announce(request, false);
        channelroomSelectCaptions(video, true, manual).then(available => announce(request, available),
            () => announce(request, false));
    };
    function requestCaptions(manual) {
        if (window !== top || busy) return;
        busy = true;
        const request = crypto.randomUUID?.() || String(Math.random());
        const local = inspect(request);
        pending = {request, manual, best: local ? {...local, source: window} : null};
        setTimeout(() => {
            const best = pending.best;
            if (!best) return announce(request, false);
            pending.dispatched = true;
            timeout = setTimeout(() => announce(request, false), 4500);
            if (best.source === window) apply(request, manual);
            else best.source.postMessage({channel, request, type: "apply", manual}, "*");
        }, visibleFrames().length ? 180 : 0);
    }
    window.__channelroomToggleCaptions = () => requestCaptions(false);
    window.__channelroomOpenCaptions = () => requestCaptions(true);
    addEventListener("message", event => {
        const data = event.data;
        if (data?.channel !== channel || typeof data.request !== "string") return;
        if (window !== top && event.source === parent && data.type === "probe") {
            const candidate = inspect(data.request);
            if (candidate) top.postMessage({channel, request: data.request, type: "candidate", ...candidate}, "*");
        } else if (window !== top && event.source === top && data.type === "apply") {
            apply(data.request, data.manual === true);
        } else if (window === top && pending?.request === data.request) {
            if (!pending.dispatched && data.type === "candidate" && Number.isFinite(data.area) && data.area > 0) {
                const {best} = pending;
                if (!best || data.playing > best.playing || (data.playing === best.playing && data.area > best.area))
                    pending.best = {playing: data.playing, area: data.area, source: event.source};
            } else if (data.type === "result" && event.source === pending.best?.source) {
                announce(data.request, data.available === true || (data.available === "manual" && "manual"));
            }
        }
    });
})();

// Installed at document creation in the page and its player frames.
window.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey ||
        event.shiftKey || event.isComposing) return;
    const key = event.key.toLowerCase();
    if (!["f", "c", " ", "k", "m", "j", "l", "-", "="].includes(key)) return;
    if (event.composedPath().some(node => node.isContentEditable ||
        node.matches?.('input:not([type=range]), textarea, select, [role="textbox"]'))) return;
    if (key === " " && event.target.closest?.('button, a[href], summary, [role="button"], [role="link"]')) return;

    if (key === "f") {
        if (event.repeat) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        if (document.fullscreenElement || channelroomExpandedElement) {
            window.__channelroomSetPlaybackFullscreen(false);
            window.chrome?.webview?.postMessage({channelroomExitPlayer: true});
        } else window.__channelroomSetPlaybackFullscreen(true);
        return;
    }
    const [video] = channelroomVisibleVideos();
    if (!video) return;

    let control;
    if (key === "m") {
        const pattern = /^(unmute|mute)\b/i;
        let scope = video.parentElement;
        while (scope && !control) {
            control = [...scope.querySelectorAll('button,[role="button"]')].find(el =>
                !el.matches(':disabled,[aria-disabled="true"]') && el.checkVisibility() &&
                [el.getAttribute("aria-label"), el.title, el.textContent.trim()].some(label => label && pattern.test(label)));
            scope = scope.parentElement;
        }
    }
    if ((key === "j" || key === "l") && !video.seekable.length) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (event.repeat && key !== "j" && key !== "l") return;
    if (control) { control.click(); return; }
    switch (key) {
        case " ":
        case "k":
            if (video.paused) video.play().catch(() => {});
            else video.pause();
            break;
        case "-":
        case "=":
            video.volume = Math.max(0, Math.min(1, video.volume + (key === "=" ? .1 : -.1)));
            break;
        case "c":
            channelroomSelectCaptions(video).catch(() => {});
            break;
        case "m":
            if (video.muted || video.volume === 0) {
                video.muted = false;
                if (video.volume === 0) video.volume = 0.5;
            } else video.muted = true;
            break;
        default:
            video.currentTime = Math.min(video.seekable.end(video.seekable.length - 1),
                Math.max(video.seekable.start(0), video.currentTime + (key === "j" ? -10 : 10)));
    }
}, true);

// Let site-specific widgets handle keys first, then navigate ordinary page controls.
(() => {
    const controls = 'a[href],button,input,select,textarea,summary,[tabindex],[role="button"],[role="link"]';
    const actions = 'a[href],button,summary,[role="button"],[role="link"]';
    let hovered = null;
    document.addEventListener("pointermove", e => {
        hovered = e.target.closest?.(controls);
    }, {passive: true});
    window.addEventListener("keydown", e => {
        if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.isComposing) return;
        const active = document.activeElement;
        if (active?.isContentEditable || active?.closest('input,textarea,select,[role="slider"],[role="textbox"]')) return;
        if (e.key === " " && active?.matches(actions) && !active.matches(':disabled,[aria-disabled="true"]')) {
            e.preventDefault();
            if (!e.repeat) active.click();
            return;
        }
        const direction = {ArrowLeft: [-1,0], ArrowRight: [1,0], ArrowUp: [0,-1], ArrowDown: [0,1]}[e.key];
        if (!direction || active?.matches("video,audio")) return;
        const root = document.fullscreenElement || document;
        const origin = hovered?.isConnected && root.contains(hovered) ? hovered : active;
        hovered = null;
        const anchor = origin?.matches(controls) ? origin.getBoundingClientRect() : null;
        const [dx, dy] = direction;
        let best, bestScore = Infinity;
        for (const el of root.querySelectorAll(controls)) {
            if (el === origin || el.closest('[inert],[aria-hidden="true"],[aria-disabled="true"]') ||
                el.matches(':disabled') || (el.tabIndex < 0 && !el.matches(actions)) || !el.checkVisibility({visibilityProperty:true})) continue;
            const r = el.getBoundingClientRect();
            if (!r.width || !r.height) continue;
            let score;
            if (anchor) {
                const x = r.left+r.width/2-anchor.left-anchor.width/2;
                const y = r.top+r.height/2-anchor.top-anchor.height/2;
                const forward = dx*x+dy*y;
                if (forward <= 1 || forward < Math.abs(dx ? y : x) * 0.4) continue;
                const gap = dx ? Math.max(0,r.top-anchor.bottom,anchor.top-r.bottom) :
                                 Math.max(0,r.left-anchor.right,anchor.left-r.right);
                score = (gap ? 1e6 : 0) + forward + 4*gap + 0.35*Math.abs(dx ? y : x);
            } else {
                if (r.bottom<=0 || r.top>=innerHeight || r.right<=0 || r.left>=innerWidth) continue;
                score = Math.max(0,r.top)*innerWidth + Math.max(0,r.left);
            }
            if (score < bestScore) {best = el; bestScore = score;}
        }
        if (!best) return;
        if (!best.hasAttribute("tabindex") && best.tabIndex < 0) best.tabIndex = -1;
        best.focus({preventScroll:true});
        if (document.activeElement !== best) return;
        e.preventDefault();
        best.scrollIntoView({block:"nearest",inline:"nearest"});
        if (!document.getElementById("channelroom-keyboard-focus")) {
            const style = document.createElement("style");
            style.id = "channelroom-keyboard-focus";
            style.textContent = ":focus-visible {outline:3px solid #a9c9ff !important;outline-offset:-3px !important;}";
            document.head?.append(style);
        }
    });
})();

// The top document identifies the episode even when the video lives in a shared embed.
(() => {
    let pageKey, topUrl, bookmark, freshStart, previousVideo, recordingKey, lastWrite = 0;
    const channel = 'channelroom-playback-v1';
    function visitFrames(key, mark, fresh) {
        pageKey = key;
        bookmark = mark;
        freshStart = fresh;
        for (let i = 0; i < frames.length; i++)
            frames[i].postMessage({channel, key, mark, fresh}, '*');
    }
    function initializeTop(mark) {
        if (window !== top || mark.url !== location.href) return;
        if (topUrl !== location.href) pageKey = null;
        topUrl = location.href;
        // Use a per-document token so embeds receive no parent URL or query parameters.
        visitFrames(pageKey || crypto.randomUUID?.() || String(Math.random()), mark.saved, mark.fresh === true);
        if (freshStart) track([...document.querySelectorAll('video')].find(video => !video.paused && !video.loop));
    }
    window.__channelroomInitialize = initializeTop;
    window.chrome?.webview?.addEventListener('message', e => initializeTop(e.data));
    function report(progress) {
        if (window !== top) return top.postMessage({channel, progress}, '*');
        if (topUrl !== location.href || progress.key !== pageKey) return;
        const result = {...progress,key:topUrl,title:channelroomMovieTitle(),catalog:window.__channelroomCatalogLink()};
        if (!result.thumbnail && window.__channelroomProgress?.key === topUrl)
            window.__channelroomProgress = {...result, thumbnail:window.__channelroomProgress.thumbnail};
        else window.__channelroomProgress = result;
        window.chrome?.webview?.postMessage({channelroomProgress: result});
    }
    addEventListener('message', e => {
        if (e.data?.channel !== channel) return;
        if (window !== top && e.source === parent && typeof e.data.key === 'string') {
            visitFrames(e.data.key, e.data.mark, e.data.fresh === true);
            if (freshStart) track([...document.querySelectorAll('video')].find(video => !video.paused && !video.loop));
        }
        if (window === top && e.data.progress?.key === pageKey && e.data.progress)
            report(e.data.progress);
    });
    const playbackOwners = new WeakMap();
    const captured = new WeakMap();
    function captureVideo(video) {
        const marker = [pageKey, video.currentSrc, Math.floor(video.currentTime / 30)].join('|');
        if (captured.get(video) === marker || !video.videoWidth) return;
        captured.set(video, marker);
        const canvas = document.createElement('canvas');
        canvas.width = Math.min(800, video.videoWidth);
        canvas.height = Math.max(1, Math.min(800, Math.round(canvas.width * video.videoHeight / video.videoWidth)));
        try {
            canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
            return canvas.toDataURL('image/jpeg', .78);
        } catch (_) { return undefined; }
    }
    function track(video) {
        if ((window === top && topUrl !== location.href) || !(video instanceof HTMLVideoElement) || !pageKey ||
            !Number.isFinite(video.duration) || video.duration <= 0 || !video.seekable.length) return;
        const owner = playbackOwners.get(video);
        const source = video.currentSrc;
        if (owner && owner.source === source && owner.key !== pageKey) return;
        if (!owner || owner.source !== source) {
            if ((video.paused && !bookmark) || video.loop || !video.getClientRects().length) return;
            playbackOwners.set(video, {source, key:pageKey});
        }
        if ((!video.checkVisibility() || document.hidden) && !document.pictureInPictureElement) return;
        if ((video.autoplay || video.muted) && !navigator.userActivation?.hasBeenActive && !bookmark) return;
        const duration = video.duration;
        const key = channel + ':' + pageKey + ':' + Math.round(duration);
        if (previousVideo !== video || recordingKey !== key) {
            if (freshStart && video.currentTime > 2) {
                video.currentTime = video.seekable.start(0);
            } else if (bookmark && Math.abs(duration-bookmark.duration) < (bookmark.transferred ? Math.min(90,duration*.02) : 1) && bookmark.position < duration) {
                if (video.seekable.end(video.seekable.length-1) < bookmark.position) return;
                video.currentTime = bookmark.position;
                video.play().catch(() => {});
            }
            previousVideo = video;
            recordingKey = key;
            if (freshStart) report({key: pageKey, position: 0, duration});
        }
        if (freshStart) return;
        if (video.loop || video.seeking || video.currentTime <= 0 || !video.played.length) return;
        const progress = {key: pageKey, position: video.currentTime, duration, thumbnail:captureVideo(video)};
        report(progress);
    }
    function tick() {
        if (window === top && topUrl !== location.href) {
            pageKey = null;
            window.chrome?.webview?.postMessage({channelroomInitialize:location.href});
            return;
        }
        if (window === top) visitFrames(pageKey,bookmark,freshStart);
        const videos = [...document.querySelectorAll('video')];
        track(videos.find(v => !v.paused) || videos[0]);
    }
    for (const event of ['timeupdate','pause','seeked','ended'])
        document.addEventListener(event, e => {
            if (event === 'timeupdate' && Date.now()-lastWrite < 1000) return;
            lastWrite = Date.now();
            track(e.target);
        }, true);
    setInterval(tick, 2000);
})();
