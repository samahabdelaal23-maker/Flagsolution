/* SawaTech site as a book: cover with the company name, pages that turn on click, arrows, wheel or swipe.
   Uses StPageFlip (MIT, static/lib) loaded on demand. Arabic turns the book round: pages run right to left. */
(function () {
    "use strict";

    var LIB = "/sawatech_site/static/lib/page-flip.browser.js";
    var BASE_W = 520;
    var BASE_H = 720;

    function loadLib(done, fail) {
        if (window.St && window.St.PageFlip) {
            done();
            return;
        }
        var s = document.createElement("script");
        s.src = LIB;
        s.onload = done;
        s.onerror = fail;
        document.head.appendChild(s);
    }

    function init() {
        var site = document.getElementById("sawa-site");
        if (!site || site.dataset.swReady) {
            return;
        }
        site.dataset.swReady = "1";
        document.documentElement.classList.add("sw-bookmode");

        var wrap = site.querySelector("[data-sw-book-wrap]");
        var firstBook = site.querySelector("[data-sw-book]");
        var pageHTML = Array.prototype.map.call(firstBook.querySelectorAll(":scope > .sw-page"), function (p) {
            return p.outerHTML;
        });
        var N = pageHTML.length;
        var keys = {};
        pageHTML.forEach(function (html, i) {
            var m = html.match(/data-sw-key="([^"]+)"/);
            if (m) {
                keys[m[1]] = i;
            }
        });
        var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        var prevBtn = site.querySelector("[data-sw-prev]");
        var nextBtn = site.querySelector("[data-sw-next]");
        var info = site.querySelector("[data-sw-info]");
        var pf = null;
        var book = null;
        var pageW = 0;
        var portrait = false;
        var logical = site.dataset.sent ? (keys.form || 0) : 0;
        var lastW = window.innerWidth;
        var lastH = window.innerHeight;

        // ------------------------------------------------------------ page sound
        var sounds = {
            page: new Audio("/sawatech_site/static/sounds/page_flip.mp3"),
            cover: new Audio("/sawatech_site/static/sounds/cover_flip.mp3"),
        };
        sounds.page.preload = "auto";
        sounds.cover.preload = "auto";
        var soundOn = true;
        try {
            soundOn = window.localStorage.getItem("sawa_sound") !== "off";
        } catch (e) {
            /* private mode */
        }
        var soundBtn = site.querySelector("[data-sw-sound]");
        function showSound() {
            if (soundBtn) {
                soundBtn.classList.toggle("sw-off", !soundOn);
                soundBtn.setAttribute("aria-pressed", soundOn ? "true" : "false");
            }
        }
        showSound();
        if (soundBtn) {
            soundBtn.addEventListener("click", function () {
                soundOn = !soundOn;
                try {
                    window.localStorage.setItem("sawa_sound", soundOn ? "on" : "off");
                } catch (e) {
                    /* private mode */
                }
                showSound();
            });
        }
        function playFlip(hard) {
            if (!soundOn) {
                return;
            }
            var a = hard ? sounds.cover : sounds.page;
            try {
                a.currentTime = 0;
                a.volume = hard ? 0.5 : 0.4;
                a.playbackRate = 0.92 + Math.random() * 0.16; // each turn sounds a little different
                var pr = a.play();
                if (pr && pr.catch) {
                    pr.catch(function () {});
                }
            } catch (e) {
                /* the browser blocked sound until the visitor clicks */
            }
        }

        // ------------------------------------------------------------ language
        function lang() {
            return site.classList.contains("sw-lang-ar") ? "ar" : "en";
        }
        function applyLang(l) {
            site.classList.remove("sw-lang-en", "sw-lang-ar");
            site.classList.add("sw-lang-" + l);
            site.setAttribute("dir", l === "ar" ? "rtl" : "ltr");
            document.documentElement.setAttribute("lang", l);
            try {
                window.localStorage.setItem("sawa_lang", l);
            } catch (e) {
                /* private mode */
            }
        }
        function langInBook() {
            var l = lang();
            site.querySelectorAll("[data-sw-lang-input]").forEach(function (i) {
                i.value = l;
            });
            site.querySelectorAll("option[data-en]").forEach(function (o) {
                o.textContent = o.dataset[l] || o.dataset.en;
            });
        }
        applyLang(lang());

        // physical page index <-> reading order
        function phys(i) {
            return lang() === "ar" ? N - 1 - i : i;
        }

        // ------------------------------------------------------------ build the book
        // Size the pages to the screen. Pages are drawn at 720 px high and scaled; on wide screens a page
        // may grow up to 640 px wide (instead of 520) so laptops get bigger, easier to read pages.
        var MAX_BASE_W = 640;
        var WIDE_BASE_H = 660; // a wider page needs less height for the same text
        function measure() {
            var vw = window.innerWidth;
            var vh = window.innerHeight;
            portrait = vw < 900;
            var header = site.querySelector(".sw-header");
            var head = header ? header.offsetHeight : 70;
            var bottom = portrait ? 84 : (vh < 820 ? 34 : 80);
            var availH = Math.max(320, Math.min(vh - head - bottom - 12, 900));
            var maxW = portrait ? vw - 24 : (vw - 150) / 2;
            var baseW = BASE_W;
            var baseH = BASE_H;
            var scale = availH / baseH;
            if (!portrait) {
                // try the wide page first: shorter base height, so the text is drawn bigger
                var s2 = availH / WIDE_BASE_H;
                var w2 = Math.min(MAX_BASE_W, maxW / s2);
                if (w2 >= 600) {
                    baseW = w2;
                    baseH = WIDE_BASE_H;
                    scale = s2;
                } else {
                    baseW = Math.max(BASE_W, Math.min(MAX_BASE_W, maxW / scale));
                }
            }
            if (baseW * scale > maxW) {
                scale = maxW / baseW;
            }
            pageW = Math.floor(baseW * scale);
            return { w: pageW, h: Math.floor(baseH * scale), scale: scale, baseW: Math.floor(baseW), baseH: baseH };
        }

        function build() {
            if (pf) {
                try {
                    pf.destroy();
                } catch (e) {
                    /* already gone */
                }
                pf = null;
            }
            wrap.innerHTML = "";
            var size = measure();
            book = document.createElement("div");
            book.className = "sw-book" + (portrait ? " sw-portrait" : "");
            book.setAttribute("dir", "ltr");
            book.style.width = (portrait ? size.w : size.w * 2) + "px";
            book.style.height = size.h + "px";
            var order = pageHTML.slice();
            if (lang() === "ar") {
                order.reverse();
            }
            book.innerHTML = order.join("");
            wrap.appendChild(book);

            var l = lang();
            var scale = size.scale;
            book.querySelectorAll(".sw-page").forEach(function (p, idx) {
                var inner = p.querySelector(".sw-pg-in");
                inner.style.setProperty("--sw-s", scale);
                inner.style.setProperty("--sw-bw", size.baseW + "px");
                inner.style.setProperty("--sw-bh", size.baseH + "px");
                inner.setAttribute("dir", l === "ar" ? "rtl" : "ltr");
                var n = l === "ar" ? N - 1 - idx : idx;
                var no = p.querySelector("[data-sw-pgno]");
                if (no) {
                    no.textContent = n;
                }
            });
            book.querySelectorAll("[data-sw-toc-no]").forEach(function (em) {
                em.textContent = keys[em.dataset.swTocNo] || "";
            });
            langInBook();

            pf = new window.St.PageFlip(book, {
                width: size.w,
                height: size.h,
                size: "fixed",
                showCover: true,
                usePortrait: portrait,
                useMouseEvents: false,
                flippingTime: reduce ? 250 : 900,
                maxShadowOpacity: 0.45,
                drawShadow: true,
                autoSize: false,
                startPage: phys(logical),
            });
            pf.loadFromHTML(book.querySelectorAll(".sw-page"));
            pf.on("changeState", function (e) {
                if (e.data === "flipping") {
                    var p = pf.getCurrentPageIndex();
                    playFlip(!portrait && (p === 0 || p >= N - 2));
                }
            });
            pf.on("flip", function (e) {
                logical = lang() === "ar" ? N - 1 - e.data : e.data;
                update();
            });
            book.classList.add("sw-ready");
            update();
        }

        // keep a closed book centred; show where we are
        function update() {
            if (!pf) {
                return;
            }
            var p = pf.getCurrentPageIndex();
            var shift = 0;
            if (!portrait) {
                if (p === 0) {
                    shift = -pageW / 2;
                } else if (p >= N - 1) {
                    shift = pageW / 2;
                }
            }
            wrap.style.transform = "translateX(" + shift + "px)";
            logical = lang() === "ar" ? N - 1 - p : p;
            var ar = lang() === "ar";
            var atStart = logical <= 0;
            var atEnd = logical >= N - 1 || (!portrait && ((!ar && p >= N - 1) || (ar && p === 0)));
            // physical buttons: left/right. In Arabic "forward" is the left one.
            prevBtn.disabled = ar ? atEnd : atStart;
            nextBtn.disabled = ar ? atStart : atEnd;
            var label = logical === 0 ? (ar ? "الغلاف" : "Cover") : (logical >= N - 1 ? (ar ? "الغلاف الخلفي" : "Back cover") : logical + " / " + (N - 2));
            info.textContent = label;
            // the chapter shown now: the last chapter that starts on or before the visible pages
            var seen = logical + (portrait ? 0 : 1);
            var chapter = null;
            ["about", "team", "services", "products", "process", "contact"].forEach(function (k) {
                if (keys[k] !== undefined && keys[k] <= seen && logical > 0) {
                    chapter = k;
                }
            });
            site.querySelectorAll(".sw-nav [data-sw-goto]").forEach(function (a) {
                a.classList.toggle("sw-active", a.dataset.swGoto === chapter);
            });
        }

        function forward() {
            if (!pf) {
                return;
            }
            if (lang() === "ar") {
                pf.flipPrev("top");
            } else {
                pf.flipNext("top");
            }
        }
        function back() {
            if (!pf) {
                return;
            }
            if (lang() === "ar") {
                pf.flipNext("top");
            } else {
                pf.flipPrev("top");
            }
        }
        function goto(key) {
            var i = keys[key];
            if (i === undefined || !pf) {
                return;
            }
            pf.flip(phys(i), "top");
        }

        // ------------------------------------------------------------ controls
        prevBtn.addEventListener("click", function () {
            pf && pf.flipPrev("top");
        });
        nextBtn.addEventListener("click", function () {
            pf && pf.flipNext("top");
        });

        site.addEventListener("click", function (ev) {
            var go = ev.target.closest("[data-sw-goto]");
            if (go) {
                ev.preventDefault();
                goto(go.dataset.swGoto);
                return;
            }
            var vid = ev.target.closest(".sw-icon-video");
            if (vid) {
                openVideo(vid);
                return;
            }
            var page = ev.target.closest(".sw-page");
            if (!page || !book || !book.contains(page)) {
                return;
            }
            if (ev.target.closest("a, button, input, select, textarea, label, video, form")) {
                return;
            }
            if (logical === 0) {
                forward();
                return;
            }
            var r = book.getBoundingClientRect();
            if (ev.clientX < r.left + r.width / 2) {
                pf.flipPrev("top");
            } else {
                pf.flipNext("top");
            }
        });

        document.addEventListener("keydown", function (ev) {
            if (modal && !modal.hidden) {
                if (ev.key === "Escape") {
                    closeVideo();
                }
                return;
            }
            if (ev.target.closest && ev.target.closest("input, textarea, select")) {
                return;
            }
            if (ev.key === "ArrowRight") {
                pf && pf.flipNext("top");
            } else if (ev.key === "ArrowLeft") {
                pf && pf.flipPrev("top");
            } else if (ev.key === "PageDown" || ev.key === " ") {
                ev.preventDefault();
                forward();
            } else if (ev.key === "PageUp") {
                back();
            } else if (ev.key === "Home") {
                goto("cover");
            }
        });

        var wheelLock = 0;
        site.addEventListener("wheel", function (ev) {
            if (modal && !modal.hidden) {
                return;
            }
            ev.preventDefault();
            var now = Date.now();
            if (now < wheelLock || Math.abs(ev.deltaY) < 8) {
                return;
            }
            wheelLock = now + (reduce ? 400 : 1000);
            if (ev.deltaY > 0) {
                forward();
            } else {
                back();
            }
        }, { passive: false });

        var tx = null;
        var ty = null;
        wrap.addEventListener("touchstart", function (ev) {
            tx = ev.touches[0].clientX;
            ty = ev.touches[0].clientY;
        }, { passive: true });
        wrap.addEventListener("touchend", function (ev) {
            if (tx === null) {
                return;
            }
            var dx = ev.changedTouches[0].clientX - tx;
            var dy = ev.changedTouches[0].clientY - ty;
            tx = null;
            if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) {
                if (dx < 0) {
                    pf && pf.flipNext("top");
                } else {
                    pf && pf.flipPrev("top");
                }
            }
        }, { passive: true });

        site.querySelectorAll("[data-sw-lang-toggle]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                applyLang(lang() === "ar" ? "en" : "ar");
                build();
            });
        });

        var resizeT = null;
        window.addEventListener("resize", function () {
            clearTimeout(resizeT);
            resizeT = setTimeout(function () {
                var w = window.innerWidth;
                var h = window.innerHeight;
                var typing = document.activeElement && document.activeElement.closest &&
                    document.activeElement.closest("input, textarea, select");
                if (w !== lastW || (Math.abs(h - lastH) > 120 && !typing)) {
                    lastW = w;
                    lastH = h;
                    build();
                }
            }, 250);
        });

        // ------------------------------------------------------------ video player
        var modal = site.querySelector("[data-sw-modal]");
        var body = site.querySelector("[data-sw-modal-body]");
        var title = site.querySelector("[data-sw-modal-title]");
        var langBtns = site.querySelectorAll("[data-sw-video-lang]");
        var current = null;

        function embedUrl(url) {
            var m = url.match(/(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([\w-]{6,})/);
            if (m) {
                return "https://www.youtube.com/embed/" + m[1] + "?autoplay=1&rel=0";
            }
            m = url.match(/vimeo\.com\/(?:video\/)?(\d+)/);
            if (m) {
                return "https://player.vimeo.com/video/" + m[1] + "?autoplay=1";
            }
            return url;
        }
        function play(l) {
            if (!current) {
                return;
            }
            var url = current.dataset["video" + (l === "ar" ? "Ar" : "En")];
            body.innerHTML = "";
            if (/\.(mp4|webm|mov)(\?|$)/i.test(url)) {
                var v = document.createElement("video");
                v.src = url;
                v.controls = true;
                v.autoplay = true;
                v.setAttribute("playsinline", "");
                body.appendChild(v);
            } else {
                var f = document.createElement("iframe");
                f.src = embedUrl(url);
                f.allow = "autoplay; fullscreen; picture-in-picture";
                f.allowFullscreen = true;
                body.appendChild(f);
            }
            langBtns.forEach(function (b) {
                b.classList.toggle("sw-on", b.dataset.swVideoLang === l);
            });
        }
        function openVideo(btn) {
            current = btn;
            var l = lang();
            title.textContent = l === "ar" ? btn.dataset.titleAr : btn.dataset.titleEn;
            site.querySelector(".sw-modal-langs").style.display = btn.dataset.videoAr === btn.dataset.videoEn ? "none" : "";
            modal.hidden = false;
            play(l);
        }
        function closeVideo() {
            modal.hidden = true;
            body.innerHTML = "";
            current = null;
        }
        langBtns.forEach(function (b) {
            b.addEventListener("click", function () {
                play(b.dataset.swVideoLang);
            });
        });
        site.querySelectorAll("[data-sw-close]").forEach(function (b) {
            b.addEventListener("click", closeVideo);
        });
        modal.addEventListener("click", function (ev) {
            if (ev.target === modal) {
                closeVideo();
            }
        });

        // ------------------------------------------------------------ go
        loadLib(build, function () {
            // the library could not load: show the pages as a plain scrolling document
            document.documentElement.classList.remove("sw-bookmode");
            site.classList.add("sw-fallback");
            firstBook.classList.add("sw-ready");
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
