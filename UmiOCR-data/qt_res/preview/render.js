/* 固定离线壳执行的唯一应用脚本；识别内容始终作为数据处理。 */
"use strict";
(() => {
    const root = document.getElementById("document");
    const notice = document.getElementById("notice");
    let configuration = {}, serial = 0, transfer = "";
    const mathOptions = {trust: false, strict: "ignore", throwOnError: true, maxExpand: 256, maxSize: 16};
    const md = window.markdownit({html: true, linkify: true, breaks: false,
        highlight(code, language) {
            if(code.length < 65536 && language && hljs.getLanguage(language)) {
                try { return hljs.highlight(code, {language, ignoreIllegals: true}).value; } catch (_) {}
            }
            return md.utils.escapeHtml(code);
        }
    });
    md.inline.ruler.before("escape", "umi_math", (state, silent) => {
        const start = state.pos, source = state.src;
        let open = "", close = "";
        if(source.startsWith("\\(", start)) { open = "\\("; close = "\\)"; }
        else if(source[start] === "$") open = close = source.startsWith("$$", start) ? "$$" : "$";
        if(!open) return false;
        let end = start + open.length;
        do { end = source.indexOf(close, end); if(end < 0 || end - start > 8192) return false; }
        while(source[end - 1] === "\\" && ++end);
        const value = source.slice(start + open.length, end);
        if(value.includes("\n") || !value.trim() || value.includes("\x60")) return false;
        // "$12 or $20" and "$12 and $ x $" must not consume the next opener.
        if(open === "$" && /^\s*\d/.test(value) &&
            (/\d/.test(source[end+1] || "") || /^\s*[\d.,]+\s+[^+\-*/=^\\]/.test(value.trim()))) return false;
        if(!silent) {
            const token = state.push("umi_math", "span", 0);
            token.content = value.trim();
            token.block = open === "$$";
        }
        state.pos = end + close.length;
        return true;
    });
    md.block.ruler.before("fence", "umi_math_block", (state, startLine, endLine, silent) => {
        const start = state.bMarks[startLine] + state.tShift[startLine];
        const first = state.src.slice(start, state.eMarks[startLine]).trim();
        const open = first.startsWith("$$") ? "$$" : first.startsWith("\\[") ? "\\[" : "";
        if(!open) return false;
        const close = open === "$$" ? "$$" : "\\]";
        let line = startLine, end = state.src.indexOf(close, start + open.length);
        if(end < 0 || end - start > 65536) return false;
        while(line < endLine && state.eMarks[line] < end + close.length) line++;
        if(line >= endLine || state.src.slice(end + close.length, state.eMarks[line]).trim()) return false;
        if(silent) return true;
        const token = state.push("umi_math_block", "div", 0);
        token.content = state.src.slice(start + open.length, end).trim();
        token.block = true;
        token.map = [startLine, line + 1];
        state.line = line + 1;
        return true;
    });
    const mathToken = (tokens, index) => '<span class="umi-math' + (tokens[index].block ? ' umi-display' : '')
        + '">' + md.utils.escapeHtml(tokens[index].content) + "</span>";
    md.renderer.rules.umi_math = mathToken;
    md.renderer.rules.umi_math_block = mathToken;
    // Auto-render is also used in raw HTML tables. Keep it from reinterpreting
    // escaped dollars and currency that the inline Markdown parser left alone.
    md.renderer.rules.text = (tokens, i) =>
        md.utils.escapeHtml(tokens[i].content).replaceAll("$", "<span>$</span>");

    const originalLink = md.validateLink;
    md.validateLink = url => Object.hasOwn(configuration.assets, url) || originalLink(url);
    DOMPurify.addHook("uponSanitizeAttribute", (node, attribute) => {
        if(attribute.attrName === "src") {
            let value = configuration.assets[attribute.attrValue];
            if(!value) { try { value = configuration.assets[decodeURI(attribute.attrValue)]; } catch (_) {} }
            if(node.tagName !== "IMG" || !value) attribute.keepAttr = false;
            else attribute.attrValue = "data:,umi-" + value;
        } else if(attribute.attrName === "href") {
            if(node.tagName !== "A" || !attribute.attrValue.startsWith("#")) attribute.keepAttr = false;
        }
    });
    const sanitize = html => DOMPurify.sanitize(html, {
        RETURN_DOM_FRAGMENT: true,
        ALLOWED_TAGS: ["p", "div", "span", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "table", "thead", "tbody", "tfoot", "tr", "td", "th", "blockquote", "pre", "code", "strong", "em", "b", "i", "s", "del", "sup", "sub", "br", "hr", "a", "img", "dl", "dt", "dd"],
        ALLOWED_ATTR: ["class", "href", "src", "alt", "title", "colspan", "rowspan", "align", "start"],
        ALLOW_DATA_ATTR: false,
    });
    function typeset(container) {
        for(const element of container.querySelectorAll(".umi-math")) {
            const tex = element.textContent;
            try {
                if(tex.length > 65536) throw new Error("formula budget");
                katex.render(tex, element, {...mathOptions, displayMode: element.classList.contains("umi-display")});
            }
            catch (error) { element.textContent = tex; element.classList.add("katex-error"); element.title = String(error.message || error); }
        }
        renderMathInElement(container, {...mathOptions, delimiters: [
            {left: "$$", right: "$$", display: true}, {left: "\\[", right: "\\]", display: true},
            {left: "\\(", right: "\\)", display: false}, {left: "$", right: "$", display: false}
        ], ignoredClasses: ["umi-math", "katex"], errorCallback() {}});
        for(const table of container.querySelectorAll("table")) {
            const wrapper = document.createElement("div"); wrapper.className = "table-scroll";
            table.before(wrapper); wrapper.append(table);
        }
        for(const pre of container.querySelectorAll("pre")) {
            const code = pre.querySelector("code"); if(!code) continue;
            const count = code.textContent.replace(/\n$/, "").split("\n").length;
            if(count > 1 && count <= 2000) {
                const lines = document.createElement("span"); lines.className = "code-lines";
                lines.setAttribute("aria-hidden", "true");
                lines.textContent = Array.from({length: count}, (_, index) => index + 1).join("\n");
                pre.classList.add("numbered"); pre.prepend(lines);
            }
        }
    }
    function theme(presentation) {
        configuration.presentation = presentation || {};
        const p = configuration.presentation, style = document.documentElement.style;
        for(const [key, value] of Object.entries({paper: p.background, ink: p.foreground, muted: p.muted, link: p.link, rule: p.border}))
            if(value) style.setProperty("--" + key, value);
        if(p.font) style.setProperty("--font", JSON.stringify(p.font) + ", sans-serif");
        if(p.fontSize > 0) style.setProperty("--size", Math.max(10, p.fontSize) + "px");
        document.documentElement.dataset.dark = p.dark ? "true" : "false";
        document.getElementById("highlight-light").disabled = !!p.dark;
        document.getElementById("highlight-dark").disabled = !p.dark;
    }
    // Unmounted sections retain only a height. Keep DOM, math, highlighting and
    // raster work bounded even when the user drags the scrollbar across a book.
    let sections = [], live = new Set(), wanted = [], bookmark = null, frame = 0, lastScroll = 0;
    function firstVisible(y) {
        let lo = 0, hi = sections.length;
        while(lo < hi) {
            const mid = (lo + hi) >>> 1;
            if(sections[mid].getBoundingClientRect().bottom <= y) lo = mid + 1;
            else hi = mid;
        }
        return Math.min(lo, sections.length - 1);
    }
    function remember() {
        bookmark = null;
        if(!scrollY || !sections.length) return;
        const section = sections[firstVisible(0)];
        const rect = section.getBoundingClientRect();
        bookmark = {section, top: rect.top, end: scrollY + innerHeight >= document.documentElement.scrollHeight - 2};
        for(const block of section.children) {
            const box = block.getBoundingClientRect();
            if(box.bottom <= 0 || !box.height) continue;
            Object.assign(bookmark, {block, gap: Math.max(0, box.top), fraction: Math.max(0, -box.top / box.height)});
            break;
        }
    }
    function restore() {
        if(!bookmark || !bookmark.section.isConnected) return;
        const {section, block, top, end, gap, fraction} = bookmark;
        if(end) { window.scrollTo(0, document.documentElement.scrollHeight); return; }
        let target = block;
        if(block && !block.isConnected && section.children.length)
            target = Array.from(section.children).find(el => el.textContent === block.textContent);
        let delta = section.getBoundingClientRect().top - top;
        if(target?.isConnected) {
            const box = target.getBoundingClientRect();
            delta = box.top + fraction * box.height - gap;
        }
        if(Math.abs(delta) >= 1) window.scrollBy(0, delta);
    }
    function unmount(section) {
        section.style.height = section.offsetHeight + "px";
        section.replaceChildren();
        live.delete(section);
    }
    function viewport() {
        frame = 0;
        lastScroll = scrollY;
        if(!sections.length) return;
        const first = firstVisible(0), last = firstVisible(innerHeight);
        const from = Math.max(0, first - 1), to = Math.min(sections.length - 1, last + 1);
        // Visible sections first, then one neighbour in each direction.
        wanted = sections.slice(first, last + 1);
        if(to > last) wanted.push(sections[to]);
        if(from < first) wanted.push(sections[from]);
        for(const section of live) {
            if(section.index < from || section.index > to) unmount(section);
        }
    }
    function schedule() {
        if(!frame) frame = requestAnimationFrame(viewport);
    }
    window.addEventListener("scroll", () => { remember(); schedule(); }, {passive:true});
    window.addEventListener("resize", () => { restore(); schedule(); });
    new ResizeObserver(() => { restore(); schedule(); }).observe(root);

    function blocked() {
        notice.textContent = configuration.presentation.blocked || "";
        notice.hidden = !notice.textContent;
    }
    function firstFrame() {
        if(umiPreview.rendered) return;
        umiPreview.rendered = true;
        // The native view is initially parked outside the client area. Chromium can
        // suspend animation frames there, so reveal it after the first layout.
        root.getBoundingClientRect();
        umiPreview.firstFrame = true;
    }
    function mount(section, part) {
        if(!wanted.includes(section) || live.has(section)) return;
        if(!bookmark?.block || bookmark.block.isConnected || bookmark.section !== section) remember();
        try {
            if(part.length > 262144) {
                const hint = document.createElement("p"), pre = document.createElement("pre");
                hint.className = "empty"; hint.textContent = configuration.presentation.longBlock || "";
                pre.textContent = part; section.append(hint, pre);
            } else {
                const fragment = sanitize(md.render(part));
                for(const img of fragment.querySelectorAll("img")) {
                    const src = img.getAttribute("src");
                    img.removeAttribute("src");
                    if(src?.startsWith("data:,umi-")) img.assetKey = src.slice(10);
                    else blocked();
                }
                section.append(fragment);
                typeset(section);
            }
        } catch (_) {
            const pre = document.createElement("pre");
            pre.textContent = part; section.replaceChildren(pre);
        }
        section.style.height = "";
        live.add(section);
        restore();
        remember();
        schedule();
        firstFrame();
    }
    function loadImage(key, data) {
        if(!data) blocked();
        for(const section of live) {
            for(const img of section.querySelectorAll("img:not([src])")) {
                if(img.assetKey !== key) continue;
                if(data) {
                    img.addEventListener("error", blocked, {once:true});
                    img.src = data;
                } else img.assetKey = null;
            }
        }
    }

    window.umiPreview = {
        ready: true, rendered: false, firstFrame: false, revision: 0,
        resetScroll() { bookmark = null; window.scrollTo(0,0); schedule(); },
        clear() {
            serial++; sections = []; live.clear(); wanted = []; transfer = "";
            root.replaceChildren(); this.resetScroll(); notice.hidden = true;
            this.rendered = this.firstFrame = false;
            return true;
        },
        begin(config, extend) {
            if(scrollY !== lastScroll || !bookmark) remember();
            else restore();
            if(bookmark) bookmark.end = false; // Appending a new page must not jump to it.
            transfer = "";
            serial = this.revision = config.revision;
            this.rendered = this.firstFrame = false;
            const reuseImages = extend && Object.entries(configuration.assets || {}).every(
                ([ref, key]) => Object.hasOwn(config.assets, ref) && config.assets[ref] === key);
            configuration.assets = Object.assign(Object.create(null), config.assets);
            notice.hidden = true;
            notice.textContent = "";
            const previous = new Map(sections.map(el => [el.partKey,el]));
            const lineHeight = parseFloat(getComputedStyle(root).lineHeight) || 28;
            const columns = Math.max(12, root.clientWidth / (lineHeight / 1.75));
            const current = new Set();
            sections = config.sections.map(([key, digest, length, lines, images], index) => {
                let el = previous.get(key);
                if(!el) {
                    el = document.createElement("section");
                    el.className = "document-section";
                    el.partKey = key;
                    const rows = Math.max(1, lines * 0.75, length / columns);
                    el.style.height = Math.ceil(rows * lineHeight + images * 240) + "px";
                } else if(live.has(el) && (el.digest !== digest || (!reuseImages && el.querySelector("img")))) {
                    unmount(el);
                }
                if(reuseImages && live.has(el)) {
                    for(const img of el.querySelectorAll("img")) {
                        if(!img.assetKey) blocked();
                        img.sampling = null;
                    }
                }
                el.digest = digest;
                el.index = index;
                current.add(el);
                return el;
            });
            for(const el of previous.values()) {
                if(!current.has(el)) { live.delete(el); el.remove(); }
            }
            for(const el of sections)
                if(root.children[el.index] !== el) root.insertBefore(el, root.children[el.index] || null);
            restore();
            viewport();
            if(!sections.length || live.has(sections[firstVisible(0)])) firstFrame();
        },
        theme,
        reflow() { restore(); schedule(); },
        nextRequest(allowImages) {
            if(transfer) return "";
            if(scrollY !== lastScroll) remember();
            if(frame || scrollY !== lastScroll) { cancelAnimationFrame(frame); viewport(); }
            for(const section of wanted) {
                if(!live.has(section)) return JSON.stringify({kind:"section",revision:serial,index:section.index});
            }
            if(!allowImages) return "";
            for(const section of wanted) {
                for(const img of section.querySelectorAll("img:not([src])")) {
                    if(img.assetKey) return JSON.stringify({kind:"image",revision:serial,key:img.assetKey});
                }
            }
            if(sections.length <= 1 && !root.querySelector("img[src]")) return "sleep";
            return this.nextTile();
        },
        receive([kind, job], part, last) {
            if(job.revision !== serial) return;
            transfer += part;
            if(!last) return;
            const value = transfer;
            transfer = "";
            if(kind === "section") mount(sections[job.index], value);
            else if(kind === "image") loadImage(job.key, value);
        },
        nextTile() {
            const images = root.querySelectorAll("img[src]");
            for(let i=0;i<images.length;i++){
                const img = images[i], box = img.getBoundingClientRect();
                if(!img.naturalWidth || !box.width || !box.height) continue;
                if(box.bottom<=0 || box.right<=0 || box.left>=innerWidth || box.top>=innerHeight){
                    if(img.overlay) img.overlay.style.backgroundImage="";
                    img.sampling=null;
                    continue;
                }
                const key = img.assetKey;
                if(!key) continue;
                const bounds=[Math.max(0,-box.left/box.width),Math.max(0,-box.top/box.height),
                    Math.min(1,(innerWidth-box.left)/box.width),Math.min(1,(innerHeight-box.top)/box.height)];
                const size=[Math.max(1,Math.round((bounds[2]-bounds[0])*box.width*devicePixelRatio)),
                    Math.max(1,Math.round((bounds[3]-bounds[1])*box.height*devicePixelRatio))];
                const request=JSON.stringify({kind:"tile",revision:serial,i,key,bounds,size});
                if(img.sampling===request) continue;
                img.sampling=request;
                return request;
            }
            return "";
        },
        setTile(job,data) {
            const img=Array.from(root.querySelectorAll("img[src]")).find(el => el.sampling === JSON.stringify(job));
            if(!img || job.revision!==serial) return;
            if(!img.overlay) {
                const wrapper=document.createElement("span");
                wrapper.className="figure-preview";
                img.replaceWith(wrapper);
                img.overlay=document.createElement("span");
                wrapper.append(img,img.overlay);
            }
            const [x,y,r,b]=job.bounds;
            Object.assign(img.overlay.style,{left:x*100+"%",top:y*100+"%",
                width:(r-x)*100+"%",height:(b-y)*100+"%",
                backgroundImage:"url(data:image/png;base64,"+data+")"});
        },
    };
    for (const type of ["dragover","drop","contextmenu"])
        document.addEventListener(type, event => event.preventDefault());
    document.addEventListener("click", event => {
        const link = event.target.closest("a");
        if(link && link.getAttribute("href")?.startsWith("#")) {
            event.preventDefault(); document.getElementById(link.getAttribute("href").slice(1))?.scrollIntoView();
        }
    });
})();
