/* 固定离线壳执行的唯一应用脚本；识别内容始终作为数据处理。 */
"use strict";
(() => {
    const root = document.getElementById("document");
    const notice = document.getElementById("notice");
    let parts = [], configuration = {}, serial = 0;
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
            else attribute.attrValue = configuration.images[value] || "";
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
    function segments(source) {
        const result = []; let buffer = [], size = 0, fence = "", math = false, divs = 0;
        for(const line of source.split("\n")) {
            const marker = /^\s*(`{3,}|~{3,})/.exec(line);
            if(marker) { if(!fence) fence = marker[1]; else if(marker[1][0] === fence[0] && marker[1].length >= fence.length) fence = ""; }
            if(!fence) {
                if(/^\s*(?:\$\$|\\\[)\s*$/.test(line)) math = !math;
                if(/^\s*\\\]\s*$/.test(line)) math = false;
                divs += (line.match(/<div\b/gi) || []).length - (line.match(/<\/div\s*>/gi) || []).length;
            }
            buffer.push(line); size += line.length + 1;
            if(size >= 32768 && !line.trim() && !fence && !math && divs <= 0) {
                result.push(buffer.join("\n")); buffer = []; size = 0;
            }
        }
        if(buffer.length) result.push(buffer.join("\n"));
        return result;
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
    // Keep the first visible paragraph and the position within it across
    // reflow. Titles and table groups can change during final reconstruction.
    let bookmark = null;
    function remember() {
        if(!scrollY) { bookmark = null; return; }
        for(const section of root.children) {
            if(section.getBoundingClientRect().bottom <= 0) continue;
            for(const [index, block] of Array.from(section.children).entries()) {
                const box = block.getBoundingClientRect();
                if(box.bottom <= 0 || !box.height) continue;
                bookmark = {section, block, index, gap: Math.max(0, box.top),
                            fraction: Math.max(0, -box.top / box.height)};
                return;
            }
        }
    }
    function restore() {
        if(!bookmark) return;
        const {section, index, gap, fraction} = bookmark;
        let block = bookmark.block;
        if(!block.isConnected) {
            const replacement = Array.from(root.children).find(el => el.partKey === section.partKey);
            if(!replacement) { remember(); return; }
            const candidates = Array.from(replacement.children);
            const text = block.textContent;
            block = candidates[index]?.textContent === text ? candidates[index] :
                candidates.find(el => text && el.textContent === text) ||
                candidates[Math.min(index, candidates.length-1)];
            if(!block) { remember(); return; }
        }
        const box = block.getBoundingClientRect();
        window.scrollBy(0, box.top + fraction * box.height - gap);
        remember();
    }
    window.addEventListener("scroll", remember, {passive:true});
    window.addEventListener("resize", restore);
    new ResizeObserver(restore).observe(root);

    window.umiPreview = {
        ready: true, rendered: false, revision: 0,
        resetScroll() { bookmark = null; window.scrollTo(0,0); },
        clear() { serial++; parts = []; root.replaceChildren(); this.resetScroll(); notice.hidden = true; this.rendered = this.firstFrame = false; return true; },
        begin(config) {
            serial++; parts = []; this.rendered = this.firstFrame = false;
            configuration = config;
            configuration.assets = Object.assign(Object.create(null), config.assets);
            configuration.images = Object.create(null);
            this.revision = config.revision;
            theme(config.presentation);
            return true;
        },
        image(key, part) { configuration.images[key] = (configuration.images[key] || "") + part; return true; },
        append(text) { parts.push(text); return true; },
        theme,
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
                const key = img.assetKey ||= Object.keys(configuration.images).find(k => configuration.images[k]===img.getAttribute("src"));
                if(!key) continue;
                const bounds=[Math.max(0,-box.left/box.width),Math.max(0,-box.top/box.height),
                    Math.min(1,(innerWidth-box.left)/box.width),Math.min(1,(innerHeight-box.top)/box.height)];
                const size=[Math.max(1,Math.round((bounds[2]-bounds[0])*box.width*devicePixelRatio)),
                    Math.max(1,Math.round((bounds[3]-bounds[1])*box.height*devicePixelRatio))];
                const request=JSON.stringify({i,key,bounds,size,serial});
                if(img.sampling===request) continue;
                img.sampling=request;
                return request;
            }
            return "";
        },
        setTile(job,data) {
            const img=root.querySelectorAll("img[src]")[job.i];
            if(!img || job.serial!==serial || img.sampling!==JSON.stringify(job)) return;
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
        finish(spans=[]) {
            const source = parts.join(""); parts = []; const current = serial;
            const chunks = [];
            // Include any page separators and trailing text exactly once.
            let start = 0;
            for(const [page,,end] of (spans.length ? spans : [[0,0,source.length]])) {
                const chunk = source.slice(start,end);
                segments(chunk).forEach((part,i) => chunks.push([page + ":" + i, part]));
                start = end;
            }
            if(start < source.length) chunks.push(["tail", source.slice(start)]);
            const previous = new Map(Array.from(root.children, el => [el.partKey,el]));
            const sections = [];
            const assets = JSON.stringify(configuration.assets);
            let index = 0;
            const next = () => {
                if(current !== serial) return;
                while(index < chunks.length) {
                    const [key,part] = chunks[index], old = previous.get(key);
                    if(old?.sourceText !== part || (old.assetMap !== assets && old.querySelector("img"))) break;
                    sections.push(old);
                    index++;
                }
                if(index >= chunks.length) {
                    remember();
                    // Append new pages without detaching unchanged content.
                    const keep = new Set(sections);
                    for(const old of Array.from(root.children)) if(!keep.has(old)) old.remove();
                    sections.forEach((el,i) => {
                        if(root.children[i] !== el) root.insertBefore(el,root.children[i] || null);
                    });
                    if(!source.trim()) { const empty = document.createElement("p"); empty.className = "empty"; empty.textContent = configuration.presentation.empty || ""; root.append(empty); }
                    const missing = configuration.deniedAssets || root.querySelector("img:not([src])");
                    notice.textContent = missing ? configuration.presentation.blocked || "" : "";
                    notice.hidden = !notice.textContent;
                    restore();
                    this.rendered = true;
                    requestAnimationFrame(() => requestAnimationFrame(() => {
                        if (current === serial) this.firstFrame = true;
                    }));
                    return;
                }
                const [key,part] = chunks[index++], section = document.createElement("section");
                section.className = "document-section";
                section.partKey = key;
                section.sourceText = part;
                section.assetMap = assets;
                try {
                    if(part.length > 262144) {
                        const hint = document.createElement("p"), pre = document.createElement("pre");
                        hint.className = "empty"; hint.textContent = configuration.presentation.longBlock || "";
                        pre.textContent = part; section.append(hint, pre);
                    } else { section.append(sanitize(md.render(part))); typeset(section); }
                } catch (_) { const pre = document.createElement("pre"); pre.textContent = part; section.append(pre); }
                sections.push(section);
                setTimeout(next, 0);
            };
            next();
            return true;
        }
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
