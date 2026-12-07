(title, season, episode, request) => {
    const previous = window.__channelroomEpisodeScan;
    if (previous?.request === request) return;
    previous?.stop();
    const normalized = text => text.normalize("NFKC").toLowerCase()
        .replace(/[^\p{L}\p{N}]+/gu, " ").trim();
    const expected = normalized(title);
    if (!expected) return;
    const sameTitle = text => normalized(text.replace(/\s*\((?:19|20)\d\d\)\s*$/, "")) === expected;
    const numbered = /\b(?:season\s*|s)(\d{1,3})[\s._•·:–—-]*(?:episode|ep|e)[\s.]*(\d{1,4})\b/i;
    const visible = node => node.checkVisibility({visibilityProperty: true})
        && !node.closest('[inert],[aria-hidden="true"]');
    let timer, timeout;
    const observer = new MutationObserver(schedule);
    const stop = () => {
        observer.disconnect();
        clearTimeout(timer);
        clearTimeout(timeout);
    };
    window.__channelroomEpisodeScan = {request, stop};
    function scan() {
        timer = undefined;
        const page = new URL(location.href);
        const onShow = !/(?:^|\/)search(?:\/|$)/i.test(page.pathname)
            && !["q", "query", "search"].some(key => page.searchParams.has(key))
            && [...document.querySelectorAll('h1,[role="heading"][aria-level="1"]')]
            .some(node => visible(node) && sameTitle(node.textContent.trim()));
        const links = new Set();
        for (const anchor of document.querySelectorAll('a[href]')) {
            if (!visible(anchor)) continue;
            const target = new URL(anchor.href);
            if (target.origin !== location.origin || target.href === location.href
                    || target.username || target.password) continue;
            const label = (anchor.getAttribute("aria-label") || anchor.textContent).trim().replace(/\s+/g, " ");
            const match = numbered.exec(label);
            const inlineTitle = match && sameTitle(label.slice(0, match.index).replace(/[\s|:–—•·-]+$/, ""));
            if (!onShow && !inlineTitle) continue;
            const selectedSeason = anchor.closest("[data-season]")?.dataset.season;
            const selectedEpisode = /^(?:episode|ep\.?|e)\s*(\d{1,4})\b/i.exec(label)?.[1];
            const pair = match ? match.slice(1) : [target.searchParams.get("season") ?? selectedSeason,
                target.searchParams.get("episode") ?? selectedEpisode];
            if (pair.every(n => /^\d+$/.test(n ?? "")) && Number(pair[0]) === season && Number(pair[1]) === episode)
                links.add(target.href);
        }
        if (links.size !== 1) return;
        stop();
        window.chrome?.webview?.postMessage({channelroomEpisodeMatch: request, page: location.href, link: [...links][0]});
    }
    function schedule() {
        if (timer === undefined) timer = setTimeout(scan, 250);
    }
    observer.observe(document.body, {subtree: true, childList: true, characterData: true, attributes: true,
        attributeFilter: ["href", "hidden", "aria-hidden", "data-season", "aria-label"]});
    timeout = setTimeout(stop, 45000);
    scan();
}
