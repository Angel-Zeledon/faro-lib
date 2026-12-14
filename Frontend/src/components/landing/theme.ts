// The landing's design tokens and stylesheet, shared by the home page and the
// public subpages (/precios, /como-funciona, /preguntas-frecuentes, /seguridad).
// Moved here verbatim from LandingPage.tsx so every page paints from one source.

// Every colour on the page is a CSS variable, defined once in LANDING_CSS for
// the light theme and again for `[data-theme="dark"]`. The landing follows the
// same switch as the app (the `theme` key in localStorage, applied before
// first paint by app/layout.tsx), so a visitor who uses the app in dark sees
// the landing in dark too. Light stays the default — the Petróleo identity.
export const T = {
 bg: 'var(--lp-bg)',
 bg2: 'var(--lp-bg2)',
 surface: 'var(--lp-surface)',
 border: 'var(--lp-border)',
 text: 'var(--lp-text)',
 body: 'var(--lp-body)',
 muted: 'var(--lp-muted)',
 dim: 'var(--lp-dim)',
 accent: 'var(--lp-accent)',
 accentBg: 'var(--lp-accent-bg)',
 accentBd: 'var(--lp-accent-bd)',
 // Semáforo: data colours, not decoration. Same values the landing always
 // used in light; the dark set is the app's own dark semáforo.
 green: 'var(--lp-green)',
 greenBg: 'var(--lp-green-bg)',
 greenBd: 'var(--lp-green-bd)',
 red: 'var(--lp-red)',
 amber: 'var(--lp-amber)',
}

export const DISPLAY = 'var(--font-brand), system-ui, sans-serif'

// ── Stylesheet ────────────────────────────────────────────────────────────────
// Injected with dangerouslySetInnerHTML rather than as text children: React
// escapes quotes and ampersands in a text child on the server but not on the
// client, so the two copies stopped matching and hydration failed for the
// whole page over one quoted word in a comment. As raw HTML it is passed
// through byte for byte on both sides.
//
// Motion budget. One orchestrated moment on load — the headline set word by
// word, then the lead, the buttons and the product frame settling — and, further
// down, the engine diagram playing once as it scrolls in (engine.tsx), plus the
// scroll reveal and hover answers. Transform and opacity only (the diagram also
// draws its lines with stroke-dashoffset), and prefers-reduced-motion turns all
// of it off (content fully visible, static).
//
// Removed 2026-10-01 as decoration, at the owner's team's request (nothing on
// the page only to fill it): the two drifting glows behind the hero, the light
// sweep across the screenshot, the glow under it, the pill-and-dot section
// tags and the radial washes on the dark bands.
export const LANDING_CSS = `
/* One easing for every movement on the landing (load, reveal, hover, dialogs),
   so nothing on the page moves with a different feel from its neighbour: a
   fast start that settles softly. Theme-independent, hence on :root alone. */
:root { --lp-ease: cubic-bezier(0.16, 1, 0.3, 1); }
:root, [data-theme="light"] {
 --lp-bg: #ffffff;
 --lp-bg2: #F5F7F6;
 --lp-surface: #EEF2F1;
 --lp-border: #DFE6E4;
 --lp-border-strong: #C2CFCC;
 --lp-text: #16262A;
 --lp-body: #3A4D50;
 --lp-muted: #566A6D;
 --lp-dim: #6F8285;
 --lp-accent: #0F766E;
 --lp-accent-bg: rgba(15,118,110,0.08);
 --lp-accent-bd: rgba(15,118,110,0.24);
 --lp-beam: #4CC3B5;
 --lp-cta-bg: #0C3A40;
 --lp-cta-fg: #ffffff;
 --lp-cta-hover: #0F4C53;
 --lp-nav: #ffffff;
 --lp-glass: rgba(255,255,255,0.66);
 --lp-shadow: rgba(12,58,64,0.16);
 --lp-strip: #0C3A40;
 --lp-grid: rgba(12,58,64,0.10);
 --lp-glow-a: rgba(76,195,181,0.30);
 --lp-glow-b: rgba(15,118,110,0.16);
 --lp-red: #dc2626;
 --lp-amber: #d97706;
 --lp-green: #059669;
 --lp-green-bg: #f0fdf4;
 --lp-green-bd: #a7f3d0;
}
[data-theme="dark"] {
 --lp-bg: #0A1517;
 --lp-bg2: #0D1B1E;
 --lp-surface: #152528;
 --lp-border: #1E3236;
 --lp-border-strong: #2C464B;
 --lp-text: #E3EBEA;
 --lp-body: #B2C3C1;
 --lp-muted: #93A8A6;
 --lp-dim: #7D9395;
 --lp-accent: #2BA79A;
 --lp-accent-bg: rgba(43,167,154,0.12);
 --lp-accent-bd: rgba(43,167,154,0.34);
 --lp-beam: #4CC3B5;
 --lp-cta-bg: #2BA79A;
 --lp-cta-fg: #04201D;
 --lp-cta-hover: #35BAAC;
 --lp-nav: #0A1517;
 --lp-glass: rgba(16,29,32,0.66);
 --lp-shadow: rgba(0,0,0,0.45);
 --lp-strip: #0B2E33;
 --lp-grid: rgba(227,235,234,0.07);
 --lp-glow-a: rgba(43,167,154,0.22);
 --lp-glow-b: rgba(76,195,181,0.10);
 --lp-red: #ef4444;
 --lp-amber: #f59e0b;
 --lp-green: #22c55e;
 --lp-green-bg: rgba(34,197,94,0.12);
 --lp-green-bd: rgba(34,197,94,0.32);
}

* { box-sizing: border-box; }
body { margin: 0; background: var(--lp-bg); color: var(--lp-text); font-family: system-ui, -apple-system, Segoe UI, sans-serif; }
html { scroll-behavior: smooth; }
.lp { overflow-x: clip; background: var(--lp-bg); color: var(--lp-text); -webkit-font-smoothing: antialiased; }
.lp ::selection { background: rgba(76,195,181,0.30); }
.lp a:focus-visible, .lp button:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 3px; }
/* Plain inline links get a softened ring; buttons keep their own corners (a radius here used to reshape a focused button). */
.lp a:not([class]):focus-visible { border-radius: 4px; }
/* globals.css gives every focused element a 4px radius; that would reshape a rounded button the moment it is focused, so these keep their own corners. */
.lp .btn-primary:focus-visible, .lp .btn-ghost:focus-visible { border-radius: 12px; }
.lp .btn-sm:focus-visible, .lp .nav-signup:focus-visible { border-radius: 10px; }
.lp .final-btn:focus-visible { border-radius: 11px; }
.lp .case-tab:focus-visible { border-radius: 9px; }
/* Dark surfaces: the teal ring is invisible on petroleum, so it turns light. */
.lp .strip-shell :focus-visible, .lp .final-sec :focus-visible, .lp .gd-callout.is-takeaway :focus-visible, .lp .price-card.is-paid :focus-visible { outline-color: var(--lp-beam); }

/* The nav is fixed, so an anchor jump parks the target under it: click Precio
   in the menu and the eyebrow and half the headline are behind the bar. The
   offset is the bar height plus a little air, and it belongs on the TARGET,
   not on the scroll — scroll-margin is the one mechanism that also fixes the
   keyboard focus jump and the browser restoring a #hash on reload. */
section[id], #demo { scroll-margin-top: 88px; }
@media (max-width: 900px) { section[id], #demo { scroll-margin-top: 76px; } }

/* ── Nav ── */
.nav-shell {
 position: fixed; top: 0; left: 0; right: 0; z-index: 100;
 display: flex; align-items: center; justify-content: space-between;
 padding: 0 48px; height: 64px;
 background: transparent; isolation: isolate;
}
/* Solid, never see-through (owner, 2026-11-10): the translucent bar let the
   page's text and screenshots show through it while scrolling and got in the
   way of reading. The background is the page's own, so over the hero it still
   reads as one composition; only the bottom rule appears once the page moves.
   No backdrop-filter: nothing behind the bar is ever visible. */
.nav-shell::before {
 content: ''; position: absolute; inset: 0; z-index: -1; pointer-events: none;
 background: var(--lp-nav); border-bottom: 1px solid transparent;
 transition: border-color 240ms ease;
}
.nav-shell.is-scrolled::before { border-bottom-color: var(--lp-border); }
.nav-links { display: flex; align-items: center; gap: 4px; }
.nav-link {
 font-size: 13.5px; color: var(--lp-muted); text-decoration: none; font-weight: 500;
 padding: 8px 12px; border-radius: 8px; transition: color 160ms ease, background-color 160ms ease;
}
.nav-link:hover { color: var(--lp-text); background: var(--lp-accent-bg); }
/* The section you are in, on every page below it. The home page has none.
   A tinted pill, not just a darker word: on a help page three levels down it
   is the one mark that says where in the site you are. */
.nav-link[aria-current="page"] { color: var(--lp-text); font-weight: 600; background: var(--lp-accent-bg); }
.nav-cta { display: flex; align-items: center; gap: 14px; }
.nav-tap { font-size: 13.5px; font-weight: 600; color: var(--lp-muted); text-decoration: none; transition: color 160ms ease; }
.nav-tap:hover { color: var(--lp-text); }
.nav-search { all: unset; cursor: pointer; display: grid; place-items: center; width: 36px; height: 36px; border-radius: 10px; color: var(--lp-muted); transition: color 160ms ease, background 160ms ease; }
.nav-search:hover { color: var(--lp-text); background: var(--lp-bg2); }
.nav-search:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.nav-signup {
 display: inline-flex; align-items: center; font-size: 13.5px; font-weight: 600;
 color: var(--lp-cta-fg); text-decoration: none; padding: 9px 18px; border-radius: 10px;
 background: var(--lp-cta-bg); transition: background-color 160ms ease, transform 160ms ease;
}
.nav-signup:hover { background: var(--lp-cta-hover); transform: translateY(-1px); }
.lp-lang { display: flex; align-items: center; gap: 2px; border: 1px solid var(--lp-border); border-radius: 9px; padding: 2px; background: var(--lp-glass); }
.lp-lang button, .lp-lang a {
 border: none; cursor: pointer; border-radius: 6px; padding: 4px 9px;
 font-size: 11.5px; font-weight: 700; letter-spacing: 0.03em; line-height: normal; text-decoration: none;
 display: inline-flex; align-items: center; justify-content: center;
 background: transparent; color: var(--lp-muted); transition: background-color 160ms ease, color 160ms ease;
}
.lp-lang button.is-on, .lp-lang a.is-on { background: var(--lp-text); color: var(--lp-bg); }

/* The mobile menu button. Hidden above 900px, where the inline link row is
   the navigation; below it, it is the only navigation there is. */
.nav-burger { display: none; }

/* ── Buttons ── */
.btn-primary, .btn-ghost {
 position: relative; display: inline-flex; align-items: center; justify-content: center; gap: 8px;
 padding: 13px 24px; border-radius: 12px; cursor: pointer; text-decoration: none;
 font-size: 14.5px; font-weight: 700; letter-spacing: -0.005em; white-space: nowrap;
 transition: transform 200ms var(--lp-ease), background-color 160ms ease, border-color 160ms ease, color 160ms ease, box-shadow 200ms ease;
}
.btn-primary {
 border: none; color: var(--lp-cta-fg); background: var(--lp-cta-bg);
 box-shadow: 0 1px 0 rgba(255,255,255,0.12) inset, 0 8px 24px -10px var(--lp-shadow);
}
.btn-primary:hover { background: var(--lp-cta-hover); transform: translateY(-1px); box-shadow: 0 1px 0 rgba(255,255,255,0.12) inset, 0 14px 30px -12px var(--lp-shadow); }
.btn-ghost {
 color: var(--lp-text); border: 1px solid var(--lp-border-strong); background: var(--lp-glass);
}
.btn-ghost:hover { border-color: var(--lp-accent); color: var(--lp-accent); transform: translateY(-1px); }
.btn-primary:active, .btn-ghost:active { transform: translateY(0); }
.btn-sm { padding: 11px 20px; font-size: 13.5px; border-radius: 10px; }

/* ── Type ── */
.lp-h1 {
 font-family: var(--font-brand), system-ui, sans-serif;
 font-size: clamp(32px, 4.2vw, 48px); font-weight: 600; line-height: 1.02;
 letter-spacing: -0.045em; color: var(--lp-text); margin: 0 0 22px; max-width: 920px; text-wrap: balance;
}
/* Sized so the headline breaks into the SAME number of lines with the
   fallback face as with Space Grotesk, at every width from 320 to 1440 in
   both languages (measured 2026-10-02 by blocking the font file and
   comparing). A different line count when the brand font swaps in is a
   layout shift of the whole page below the fold line: at 360px the old
   sizing went from five lines to six and moved everything ~40px (CLS 0.05).
   If the headline copy changes, re-check this. */
@media (max-width: 640px) { .lp-h1 { font-size: clamp(26px, 7.4vw, 38px); } }
.lp-h2 {
 font-family: var(--font-brand), system-ui, sans-serif;
 font-size: clamp(24px, 2.8vw, 32px); font-weight: 600; line-height: 1.1;
 letter-spacing: -0.035em; color: var(--lp-text); margin: 0 0 16px; text-wrap: balance;
}
.lp-h3 { font-family: var(--font-brand), system-ui, sans-serif; font-size: 18px; font-weight: 600; color: var(--lp-text); margin: 0 0 16px; letter-spacing: -0.02em; line-height: 1.3; }
.lp-lead { font-size: 15.5px; color: var(--lp-body); line-height: 1.7; margin: 0 0 48px; text-wrap: pretty; }
.lp-tag { display: block; margin-bottom: 14px; font-size: 13.5px; font-weight: 600; color: var(--lp-accent); letter-spacing: 0; }
.lp-tag-dot { display: none; }
.lp-label { font-size: 12px; font-weight: 600; color: var(--lp-dim); letter-spacing: 0.01em; }

/* ── Sections ── */
.sec { position: relative; background: var(--lp-bg); padding: 104px 0; }
.sec-alt { background: var(--lp-bg2); }
.sec-alt::before {
 content: ''; position: absolute; inset: 0 0 auto; height: 1px;
 background: linear-gradient(90deg, transparent, var(--lp-border) 20%, var(--lp-border) 80%, transparent);
}
.sec-inner { position: relative; max-width: 1120px; margin: 0 auto; padding: 0 48px; }

/* Cards. Hover lifts by a pixel or two and warms the border; the shadow
   lives on a pseudo-element so only its opacity animates. */
.lp-card {
 position: relative; background: var(--lp-bg); border: 1px solid var(--lp-border);
 border-radius: 14px; padding: 24px 26px;
 transition: transform 260ms var(--lp-ease), border-color 200ms ease;
}
.lp-card::after {
 content: ''; position: absolute; inset: 0; border-radius: inherit; pointer-events: none;
 box-shadow: 0 18px 40px -22px var(--lp-shadow); opacity: 0; transition: opacity 260ms ease;
}
/* Only with a real pointer. On touch, :hover sticks to whatever the thumb
   last landed on, and a card that stays lifted mid-scroll reads as a glitch. */
@media (hover: hover) and (pointer: fine) {
 .lp-card:hover { transform: translateY(-2px); border-color: var(--lp-border-strong); }
 .lp-card:hover::after { opacity: 1; }
}
.lp-card-soft { background: var(--lp-bg2); }
.sec-alt .lp-card { background: var(--lp-bg); }
/* The soft card is the tinted one wherever it sits, including on an alternate band. */
.sec-alt .lp-card.lp-card-soft { background: var(--lp-surface); }
.lp-card-title { font-size: 15px; font-weight: 700; color: var(--lp-text); margin-bottom: 8px; line-height: 1.4; letter-spacing: -0.01em; }
.lp-card-body { font-size: 13.5px; color: var(--lp-body); line-height: 1.68; }
.lp-bar { width: 28px; height: 3px; border-radius: 2px; margin-bottom: 18px; background: linear-gradient(90deg, var(--lp-accent), var(--lp-beam)); }
.lp-step {
 width: 38px; height: 38px; border-radius: 11px; flex-shrink: 0;
 display: flex; align-items: center; justify-content: center;
 font-family: var(--font-brand), system-ui, sans-serif; font-size: 14px; font-weight: 700;
 color: var(--lp-accent); background: var(--lp-accent-bg); border: 1px solid var(--lp-accent-bd);
}

/* ── Hero ── */
.hero-sec { position: relative; min-height: 100vh; padding-top: 136px; background: var(--lp-bg); display: flex; flex-direction: column; align-items: center; isolation: isolate; overflow: hidden; }
/* Backdrop: a dot grid that fades out toward the edges. Static. */
.hero-bg { position: absolute; inset: 0; z-index: -1; pointer-events: none; }
.hero-grid {
 position: absolute; inset: 0;
 background-image: radial-gradient(var(--lp-grid) 1px, transparent 1px);
 background-size: 22px 22px;
 -webkit-mask-image: radial-gradient(ellipse 70% 55% at 50% 30%, black 30%, transparent 75%);
 mask-image: radial-gradient(ellipse 70% 55% at 50% 30%, black 30%, transparent 75%);
}

.hero-inner { max-width: 1120px; width: 100%; margin: 0 auto; padding: 0 48px; }
.hero-eyebrow { margin: 0 0 22px; font-size: 14px; font-weight: 600; color: var(--lp-accent); max-width: 60ch; }
.hero-lead { font-size: clamp(15px, 1.4vw, 17px); color: var(--lp-body); line-height: 1.65; max-width: 590px; margin: 0 0 36px; text-wrap: pretty; }
.hero-ctas { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.hero-note { display: flex; align-items: center; gap: 8px; margin: 16px 0 64px; font-size: 13px; color: var(--lp-muted); line-height: 1.5; }

/* Hero layout. Stacked (copy, then the product frame) until 1000px; from there
   two columns, so the first screen holds the headline AND the product at once.
   The headline is smaller in two columns (a 66px headline in half the width
   was what pushed the frame under the fold), and its size is re-tuned for the
   rule in the comment above .lp-h1: same line count with the fallback face as
   with Space Grotesk. The frame's image carries width/height, so its box is
   reserved before it loads. */
.hero-cols { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0; align-items: center; }
.hero-copy { min-width: 0; }

/* The product frame: a 1px rim, a chrome bar and the real screenshot. */
.hero-stage { position: relative; perspective: 1800px; }
.lp-frame {
 position: relative; border-radius: 18px; padding: 1px;
 background: var(--lp-border-strong);
 box-shadow: 0 40px 90px -30px var(--lp-shadow), 0 12px 30px -18px var(--lp-shadow);
 transform-origin: 50% 0;
}
.lp-frame-in { border-radius: 17px; overflow: hidden; background: var(--lp-bg2); position: relative; }
.lp-chrome { display: flex; align-items: center; gap: 7px; padding: 12px 16px; border-bottom: 1px solid var(--lp-border); background: var(--lp-bg); }
.lp-chrome i { width: 10px; height: 10px; border-radius: 50%; background: var(--lp-border-strong); display: block; }
.lp-chrome span { margin-left: 10px; font-size: 12px; color: var(--lp-dim); font-weight: 500; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.lp-frame img { display: block; width: 100%; height: auto; }

.hero-pills { display: flex; align-items: center; gap: 10px; margin-top: 40px; padding-bottom: 80px; flex-wrap: wrap; }
.hero-pill { font-size: 12.5px; font-weight: 500; color: var(--lp-muted); padding: 5px 13px; border-radius: 999px; border: 1px solid var(--lp-border); background: var(--lp-glass); }

/* Load sequence, one time. The headline is set word by word: each word rises
   inside its own clipping box (.lp-w), so the line reads as being typeset
   rather than fading in. The descender room (padding + negative margin) keeps
   the clip from shaving the g and the q without moving the line. Then the
   lead, the buttons and the note follow. Word delays are counted via --i. */
.lp-h1 .lp-w { display: inline-block; overflow: hidden; vertical-align: top; padding-bottom: 0.12em; margin-bottom: -0.12em; }
.lp-h1 .lp-wi { display: inline-block; animation: lp-word 800ms var(--lp-ease) both; animation-delay: calc(60ms + var(--i) * 45ms); }
@keyframes lp-word { from { transform: translate3d(0, 108%, 0); } to { transform: none; } }
.lp-rise { animation: lp-rise 760ms var(--lp-ease) both; }
.lp-d1 { animation-delay: 0ms; } .lp-d2 { animation-delay: 420ms; } .lp-d3 { animation-delay: 500ms; } .lp-d4 { animation-delay: 580ms; } .lp-d5 { animation-delay: 760ms; }
@keyframes lp-rise { from { opacity: 0; transform: translate3d(0, 18px, 0); } to { opacity: 1; transform: none; } }
/* The screenshot is the largest thing on the first screen, so it is never
   hidden: it starts fully opaque and only settles from a slight tilt. An
   element at opacity 0 does not count as painted, and the old fade-in held
   back the page's largest paint. */
.lp-frame.lp-land { animation: lp-land 1300ms var(--lp-ease) 120ms both; }
@keyframes lp-land { from { transform: translate3d(0, 36px, 0) rotateX(10deg) scale(0.97); } to { transform: none; } }

/* ── Stats strip ── */
.strip-shell { position: relative; background: var(--lp-strip); padding: 48px 48px; overflow: hidden; isolation: isolate; }
.strip-grid { max-width: 1120px; margin: 0 auto; display: grid; grid-template-columns: repeat(4, 1fr); }
.strip-cell { text-align: center; padding: 0 28px; border-right: 1px solid rgba(255,255,255,0.10); }
.strip-cell:last-child { border-right: none; }
.strip-value { font-family: var(--font-brand), system-ui, sans-serif; font-size: 32px; font-weight: 600; color: #fff; letter-spacing: -0.04em; margin-bottom: 8px; line-height: 1; }
.strip-label { font-size: 13px; color: rgba(231,240,239,0.66); line-height: 1.45; max-width: 26ch; margin: 0 auto; }

/* ── Tour ── */
.tour-chapter { border-top: 1px solid var(--lp-border); padding-top: 18px; margin-bottom: 44px; max-width: 640px; position: relative; }
.tour-chapter::before { content: ''; position: absolute; top: -1px; left: 0; width: 64px; height: 2px; background: linear-gradient(90deg, var(--lp-accent), var(--lp-beam)); }
.tour-shot {
 direction: ltr; position: relative; border-radius: 14px; padding: 1px; overflow: hidden;
 background: linear-gradient(160deg, var(--lp-border-strong), var(--lp-border) 50%, var(--lp-accent-bd));
 box-shadow: 0 24px 50px -30px var(--lp-shadow);
}
.tour-shot-in { border-radius: 13px; overflow: hidden; background: var(--lp-bg2); }
.tour-shot img { display: block; width: 100%; height: auto; transition: transform 700ms var(--lp-ease); transform-origin: 50% 30%; }
.tour-row:hover .tour-shot img { transform: scale(1.015); }
.tour-dot { flex-shrink: 0; width: 6px; height: 6px; border-radius: 999px; background: var(--lp-accent); margin-top: 8px; }

/* ── Tables ── */
.lp-scroller { overflow-x: auto; -webkit-overflow-scrolling: touch; }
.lp-table { border-radius: 14px; overflow: hidden; border: 1px solid var(--lp-border); background: var(--lp-bg); }
.lp-table-head { background: var(--lp-surface); padding: 13px 24px; border-bottom: 1px solid var(--lp-border); }
.lp-table-row { padding: 16px 24px; align-items: center; border-bottom: 1px solid var(--lp-border); transition: background-color 160ms ease; }
.lp-table-row:last-child { border-bottom: none; }
.lp-table-row:hover { background: var(--lp-bg2); }
.lp-signal { display: inline-flex; align-items: center; gap: 9px; font-size: 12.5px; font-weight: 800; letter-spacing: 0.02em; }
.lp-signal i { width: 8px; height: 8px; border-radius: 50%; background: currentColor; box-shadow: 0 0 0 4px color-mix(in srgb, currentColor 16%, transparent); display: block; }

/* ── Industries tabs ── */
.case-tabs { display: inline-flex; gap: 4px; margin-bottom: 28px; flex-wrap: wrap; padding: 4px; border-radius: 12px; background: var(--lp-surface); border: 1px solid var(--lp-border); max-width: 100%; }
.case-tab {
 all: unset; cursor: pointer; display: inline-flex; align-items: center; padding: 8px 16px; border-radius: 9px;
 font-size: 13px; font-weight: 600; color: var(--lp-muted); transition: background-color 180ms ease, color 180ms ease, box-shadow 180ms ease;
}
.case-tab:hover { color: var(--lp-text); }
.case-tab.is-on { background: var(--lp-bg); color: var(--lp-accent); box-shadow: 0 1px 2px rgba(12,58,64,0.10), 0 0 0 1px var(--lp-border); }
.case-tab:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.lp-swap { animation: lp-swap 420ms var(--lp-ease) both; }
@keyframes lp-swap { from { opacity: 0; transform: translate3d(0, 8px, 0); } to { opacity: 1; transform: none; } }

/* ── Pricing ── */
/* /precios: the plans open the page, right under its hero. */
.sec-plans-first { padding-top: 56px; }
.sec-plans-first .price-grid, .sec-plans-first .corp-card, .sec-plans-first .upg-card { max-width: none; }
.price-grid { display: grid; grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr); gap: 16px; max-width: 920px; margin-bottom: 20px; align-items: stretch; }
.price-card { padding: 30px 28px; border-radius: 14px; }
/* The full plan: petroleum, white type, a beam-coloured rule on top. Same
   surface in both themes (like the closing band), so it reads as the
   premium object on the page either way. */
.sec-alt .lp-card.price-card.is-paid, .lp-card.price-card.is-paid {
 background: var(--lp-strip); border-color: rgba(76,195,181,0.35); color: #fff; padding: 34px 32px;
 box-shadow: 0 30px 60px -34px rgba(12,58,64,0.55);
}
.price-card.is-paid::before { content: ''; position: absolute; top: -1px; left: 32px; right: 32px; height: 2px; border-radius: 2px; background: linear-gradient(90deg, var(--lp-beam), transparent); }
.price-card.is-paid .price-amount { color: #fff; font-size: 34px; }
.price-card.is-paid .price-per { color: rgba(231,240,239,0.7); }
.price-card.is-paid .price-row { color: rgba(231,240,239,0.78); border-bottom-color: rgba(255,255,255,0.12); }
.price-paid-label { font-size: 13px; font-weight: 700; color: var(--lp-beam); margin-bottom: 10px; }
.price-paid-note { font-size: 14px; color: rgba(231,240,239,0.8); line-height: 1.7; margin-bottom: 12px; }
.price-paid-link { display: inline-flex; align-items: center; min-height: 32px; margin-bottom: 14px; font-size: 13.5px; font-weight: 700; color: #fff; text-decoration: underline; text-decoration-color: var(--lp-beam); text-underline-offset: 4px; text-decoration-thickness: 2px; }
.price-paid-link:hover { color: var(--lp-beam); }
.lp .price-paid-link:focus-visible { outline-color: var(--lp-beam); }
.price-paid-val { font-weight: 700; color: #fff; white-space: nowrap; }
.corp-card { display: grid; grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr); gap: 32px; max-width: 920px; padding: 30px 28px; border-radius: 14px; margin-bottom: 20px; }
.corp-card::before { content: ''; position: absolute; top: -1px; left: 32px; width: 64px; height: 2px; border-radius: 2px; background: linear-gradient(90deg, var(--lp-accent), var(--lp-beam)); }
.corp-billing { font-size: 13px; font-weight: 700; color: var(--lp-accent); margin: 6px 0 12px; }
.corp-lead { font-size: 13.5px; line-height: 1.7; margin: 0; color: var(--lp-body); }
.corp-items { list-style: none; margin: 0 0 14px; padding: 0; display: grid; gap: 10px; }
.corp-items li { display: flex; align-items: flex-start; gap: 8px; font-size: 13.5px; line-height: 1.5; font-weight: 600; color: var(--lp-text); }
.corp-items li svg { flex: none; margin-top: 2px; }
.corp-pending { font-size: 13px; line-height: 1.65; margin: 0 0 16px; font-style: italic; color: var(--lp-muted); }
.corp-foot { font-size: 12.5px; line-height: 1.6; margin: 14px 0 0; color: var(--lp-muted); }
.value-list { list-style: none; margin: 0 0 48px; padding: 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0 32px; max-width: 1020px; }
@media (max-width: 900px) {
 .price-grid { grid-template-columns: minmax(0, 1fr); }
 .corp-card { grid-template-columns: minmax(0, 1fr); gap: 20px; padding: 22px 20px; }
 .value-list { grid-template-columns: minmax(0, 1fr); margin-bottom: 36px; }
}
.price-per { font-family: system-ui, -apple-system, Segoe UI, sans-serif; font-size: 15px; font-weight: 500; letter-spacing: 0; color: var(--lp-muted); }
.price-amount { font-family: var(--font-brand), system-ui, sans-serif; font-size: 28px; font-weight: 600; color: var(--lp-text); letter-spacing: -0.03em; margin-bottom: 6px; line-height: 1.1; }
.price-row { display: flex; justify-content: space-between; gap: 12px; font-size: 13.5px; color: var(--lp-body); border-bottom: 1px solid var(--lp-border); padding-bottom: 9px; }
.price-row:last-child { border-bottom: none; }
/* Free / Pro / Max / Corporate: four cards in a row, two on a tablet, one on
   a phone. Each card is a column so its button sits on the same line as its
   neighbours' whatever the tagline's length. Pro wears the petroleum
   "is-paid" surface: it is the plan most companies start paying on. */
.plan-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin: 8px 0 28px; align-items: stretch; }
.plan-grid .price-card { display: flex; flex-direction: column; padding: 26px 22px; }
.sec-alt .plan-grid .lp-card.price-card.is-paid, .plan-grid .lp-card.price-card.is-paid { padding: 26px 22px; }
.plan-name { font-size: 13px; font-weight: 700; color: var(--lp-accent); margin-bottom: 10px; letter-spacing: 0.01em; }
.price-card.is-paid .plan-name { color: var(--lp-beam); }
.plan-tagline { font-size: 13.5px; line-height: 1.6; color: var(--lp-body); margin: 6px 0 16px; min-height: 4.8em; }
.price-card.is-paid .plan-tagline { color: rgba(231,240,239,0.8); }
.plan-sub { font-size: 12.5px; font-weight: 700; color: var(--lp-accent); margin: 2px 0 0; }
.price-card.is-paid .plan-sub { color: var(--lp-beam); }
.plan-facts { list-style: none; margin: 0 0 20px; padding: 0; display: grid; gap: 9px; flex: 1; align-content: start; }
.plan-pre { font-size: 12px; font-weight: 600; color: var(--lp-muted); min-height: 1.4em; margin-bottom: 2px; }
.price-card.is-paid .plan-pre { color: rgba(231,240,239,0.7); }
.plan-grid .price-amount { white-space: nowrap; }
.price-card.is-paid .plan-cta .btn-primary { background: var(--lp-beam); border-color: var(--lp-beam); color: #0C3A40; }
.plan-facts li { display: flex; align-items: flex-start; gap: 8px; font-size: 13.5px; line-height: 1.45; color: var(--lp-text); }
.price-card.is-paid .plan-facts li { color: #fff; }
.plan-facts li svg { flex: none; margin-top: 2px; }
.plan-cta { display: grid; gap: 8px; }
.plan-cta .btn-primary, .plan-cta .btn-ghost { width: 100%; justify-content: center; text-align: center; box-sizing: border-box; }
.plan-note { font-size: 12px; line-height: 1.55; color: var(--lp-muted); margin: 4px 0 0; }
.price-card.is-paid .plan-note { color: rgba(231,240,239,0.7); }
.plan-table-title { margin: 8px 0 14px; }
.plan-table .lp-table-head, .plan-table .lp-table-row { display: grid; grid-template-columns: minmax(170px, 1.3fr) repeat(4, minmax(0, 1fr)); gap: 12px; }
.plan-table .lp-table-row span { font-size: 13.5px; color: var(--lp-body); }
.plan-table .lp-table-row span:first-child { font-weight: 600; color: var(--lp-text); }
.plan-table .is-no { color: var(--lp-muted); }
.src-card { max-width: 920px; margin-top: 8px; }
@media (max-width: 1100px) { .plan-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 640px) { .plan-grid { grid-template-columns: minmax(0, 1fr); } .plan-tagline { min-height: 0; } }

/* ── FAQ ── */
.faq-q {
 all: unset; cursor: pointer; width: 100%; box-sizing: border-box; display: flex; justify-content: space-between; align-items: center;
 padding: 22px 0; gap: 16px; min-height: 44px;
}
.faq-q:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; border-radius: 6px; }
.faq-q-text { font-size: 15px; font-weight: 600; color: var(--lp-text); line-height: 1.45; text-align: left; transition: color 160ms ease; }
.faq-q:hover .faq-q-text { color: var(--lp-accent); }
.faq-icon {
 flex-shrink: 0; width: 26px; height: 26px; border-radius: 50%; background: var(--lp-surface); border: 1px solid var(--lp-border);
 display: flex; align-items: center; justify-content: center; font-size: 17px; color: var(--lp-muted); line-height: 1;
 transition: transform 320ms var(--lp-ease), background-color 200ms ease, color 200ms ease;
}
.faq-icon.is-open { transform: rotate(45deg); background: var(--lp-accent-bg); color: var(--lp-accent); }
.faq-a { font-size: 14.5px; color: var(--lp-body); line-height: 1.72; padding-bottom: 22px; max-width: 64ch; animation: lp-swap 360ms var(--lp-ease) both; }

/* ── Footer ── */
.foot-head { font-size: 13px; font-weight: 700; color: var(--lp-text); margin-bottom: 14px; }
.foot-link { display: block; font-size: 13.5px; color: var(--lp-muted); text-decoration: none; margin-bottom: 10px; transition: color 160ms ease; width: fit-content; max-width: 100%; }
.foot-link:hover { color: var(--lp-accent); }

/* Scroll reveal. The resting state is visible; useScrollReveal adds
   .reveal-armed only after it confirms it can also remove it. A short
   travel and a quick settle: the block is already in place by the time the
   eye gets to it, so scrolling never feels like waiting for the page. */
.reveal-armed { opacity: 0; transform: translate3d(0, 14px, 0); }
.reveal-in {
 opacity: 1; transform: none;
 transition: opacity 560ms var(--lp-ease), transform 640ms var(--lp-ease);
}

/* Narrow viewports: collapse the fixed grid columns instead of overflowing.
   Nothing here changes colour, type or shadow — only how many columns fit. */
@media (max-width: 1024px) {
 .nav-shell { padding: 0 28px; }
 .nav-links { gap: 0; margin: 0 12px; }
 .nav-link { padding: 8px 8px; font-size: 13px; }
 .nav-cta { gap: 10px; }
}
@media (max-width: 900px) {
 .nav-links { display: none; }
 .nav-shell { padding: 0 20px; height: 60px; }
 .grid-2, .grid-3 { grid-template-columns: 1fr !important; }
 .split { grid-template-columns: 1fr !important; gap: 32px !important; }
 .faq-side { position: static !important; }

 .nav-burger {
 display: flex; align-items: center; justify-content: center;
 width: 44px; height: 44px; margin-right: -10px;
 background: none; border: none; padding: 0; cursor: pointer;
 color: var(--lp-text); border-radius: 8px;
 }
 .nav-burger:focus-visible { outline: 2px solid var(--lp-text); outline-offset: 2px; }

 /* Both auth actions in a 20px gutter is tight, and the sheet carries both
    anyway, so only the primary one stays up here — signing up should not
    require opening a menu first.
    With the link row hidden, space-between is left with three children and
    strands the button in the middle of the bar, which reads as a mistake.
    Pushing it right parks it beside the menu button, where it belongs. */
 .nav-cta .nav-tap { display: none; }
 .nav-cta { margin-left: auto; margin-right: 10px; gap: 10px; }

 .nav-sheet {
 position: fixed; inset: 60px 0 0; z-index: 99;
 background: rgba(10, 21, 23, 0.35);
 backdrop-filter: blur(2px); -webkit-backdrop-filter: blur(2px);
 animation: nav-sheet-in 180ms ease-out both;
 }
 .nav-sheet-inner {
 background: var(--lp-bg); border-bottom: 1px solid var(--lp-border);
 padding: 8px 20px 20px;
 display: flex; flex-direction: column;
 box-shadow: 0 18px 40px -24px rgba(10,21,23,0.45);
 animation: nav-sheet-slide 260ms var(--lp-ease) both;
 }
 .nav-sheet-inner a {
 display: flex; align-items: center; min-height: 48px;
 font-size: 15px; font-weight: 500; color: var(--lp-body); text-decoration: none;
 border-bottom: 1px solid var(--lp-border);
 }
 .nav-sheet-inner a[aria-current="page"] { color: var(--lp-text); font-weight: 700; box-shadow: inset 3px 0 0 var(--lp-accent); padding-left: 12px; }
 .nav-sheet-inner a:last-child { border-bottom: none; }
 .nav-sheet-sep { height: 12px; }
 .nav-sheet-lang { display: flex; align-items: center; min-height: 48px; border-bottom: 1px solid var(--lp-border); }
 .nav-sheet-lang .lp-lang button { min-height: 44px; min-width: 52px; }
 /* The switch's letters are links: undo the sheet's menu-row link style. */
 .nav-sheet-lang .lp-lang a {
 min-height: 44px; min-width: 52px; border-bottom: none; justify-content: center;
 font-size: 11.5px; font-weight: 700; color: var(--lp-muted);
 }
 .nav-sheet-lang .lp-lang a.is-on { color: var(--lp-bg); }
 .nav-sheet-inner a.nav-sheet-cta {
 justify-content: center; margin-top: 12px; border-bottom: none;
 background: var(--lp-cta-bg); color: var(--lp-cta-fg); font-weight: 700; border-radius: 12px;
 }
 .tour-row { grid-template-columns: 1fr !important; direction: ltr !important; gap: 22px !important; margin-bottom: 48px !important; }
 .strip-grid { grid-template-columns: repeat(2, 1fr); row-gap: 32px; }
 .strip-cell { border-right: none; padding: 0 12px; }
}
@keyframes nav-sheet-in { from { opacity: 0 } to { opacity: 1 } }
@keyframes nav-sheet-slide { from { transform: translate3d(0, -10px, 0); opacity: 0.6 } to { transform: none; opacity: 1 } }

@media (max-width: 760px) {
 .sec-inner, .hero-inner { padding: 0 20px; }
 .strip-shell { padding: 40px 20px; }
 .strip-value { font-size: 36px; }
 .card-pad, .lp-card { padding: 22px 20px !important; }
 .footer-shell { padding: 44px 20px !important; }
 .footer-grid { grid-template-columns: 1fr 1fr !important; gap: 28px !important; }
 .footer-grid > :first-child { grid-column: 1 / -1; }
 .footer-bottom { flex-direction: column; align-items: flex-start !important; gap: 8px; }
 .lp-lead { font-size: 15.5px; margin-bottom: 36px; }

 /* 104px of air above and below every section is a desktop rhythm. Stacked
    into one column on a phone it turned the page into 22,000px — roughly
    29 screens — and the gaps read as the page having ended. */
 .sec { padding: 60px 0; }

 /* The hero reserves a full viewport plus a nav offset, which on a short
    phone screen pushes the first real section below two swipes of mostly
    empty space. */
 .hero-sec { min-height: 0; padding-top: 100px; }
 .hero-note { margin-bottom: 44px; align-items: flex-start; }
 .hero-pills { padding-bottom: 56px; margin-top: 28px; }
 .lp-frame, .lp-frame-in { border-radius: 12px; }

 /* Anything tappable clears 44px. These are 36px chips and 17-20px inline
    links today — fine with a cursor, a coin toss with a thumb. */
 .btn-primary, .btn-ghost { min-height: 50px; padding: 14px 20px; width: 100%; white-space: normal; text-align: center; }
 .hero-ctas { flex-direction: column; align-items: stretch; }
 .case-tabs { display: flex; }
 .case-tab { min-height: 44px; box-sizing: border-box; }
 .lp-lang button, .lp-lang a { min-height: 40px; min-width: 42px; }
 .nav-signup { min-height: 44px; padding: 0 14px; }
 .foot-link { display: flex; align-items: center; min-height: 44px; margin-bottom: 0; }
 .cta-link { min-height: 44px; display: inline-flex; align-items: center; }
 /* Links that sit inside flowing paragraph text are left alone on purpose:
    padding them to 44px would tear holes in the line spacing around them,
    and the paragraph itself is the target the reader is already aiming at. */
}
@media (max-width: 380px) {
 .nav-cta .lp-lang { display: none; }
}

/* ── Pricing: promises and how it grows ── */
.no-strings { list-style: none; margin: -24px 0 36px; padding: 0; display: flex; flex-wrap: wrap; gap: 10px 22px; }
.src-list { list-style: none; margin: 0 0 4px; padding: 0; display: grid; gap: 12px; }
.src-list li { display: flex; align-items: flex-start; gap: 12px; font-size: 14.5px; line-height: 1.55; color: var(--lp-text); }
.src-list li svg { margin-top: 3px; }
.no-strings li { display: inline-flex; align-items: center; gap: 8px; font-size: 14px; font-weight: 600; color: var(--lp-text); }
.upg-card { max-width: 920px; padding: 30px 32px; border-radius: 14px; }
.upg-steps { list-style: none; margin: 0 0 26px; padding: 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 24px; position: relative; }
/* The thread between the three numbers: it is a sequence, so it reads as one. */
.upg-steps::before { content: ''; position: absolute; top: 19px; left: 38px; right: 12%; height: 1px; background: linear-gradient(90deg, var(--lp-accent-bd), var(--lp-border)); }
.upg-step { display: flex; flex-direction: column; gap: 14px; position: relative; }
.upg-step .lp-step { background: var(--lp-bg); position: relative; }
.sec-alt .upg-step .lp-step { background: var(--lp-bg); }
.upg-foot { display: flex; flex-wrap: wrap; gap: 10px; padding-top: 22px; border-top: 1px solid var(--lp-border); }

/* ── Your morning: the day as a numbered sequence ── */
.day-list { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 40px 36px; counter-reset: none; }
.day-step { display: grid; grid-template-columns: 40px minmax(0, 1fr); gap: 16px; align-items: start; }
.day-num {
 width: 40px; height: 40px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
 font-family: var(--font-brand), system-ui, sans-serif; font-size: 15px; font-weight: 700;
 color: var(--lp-cta-fg); background: var(--lp-cta-bg);
}
.day-when { margin: 8px 0 6px; font-size: 13px; font-weight: 600; color: var(--lp-accent); }
.day-title { font-family: var(--font-brand), system-ui, sans-serif; font-size: 18px; font-weight: 600; letter-spacing: -0.015em; line-height: 1.3; color: var(--lp-text); margin: 0 0 8px; }
.day-desc { font-size: 14px; color: var(--lp-body); line-height: 1.68; margin: 0; }

/* ── Features, grouped ── */
.feat-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 44px 40px; }
.feat-group { border-top: 2px solid var(--lp-text); padding-top: 18px; }
.feat-name { font-family: var(--font-brand), system-ui, sans-serif; font-size: 19px; font-weight: 600; letter-spacing: -0.02em; color: var(--lp-text); margin: 0 0 14px; }
.feat-items { list-style: none; margin: 0; padding: 0; }
.feat-items li { display: flex; gap: 10px; align-items: flex-start; font-size: 14px; color: var(--lp-body); line-height: 1.55; padding: 7px 0; }
.feat-items li svg { margin-top: 2px; }
.lp a.lp-more:hover { text-decoration-thickness: 2px; text-underline-offset: 5px; }
.lp-more { display: inline-flex; align-items: center; min-height: 44px; margin-top: 8px; font-size: 14.5px; font-weight: 700; color: var(--lp-accent); text-decoration: underline; text-underline-offset: 4px; text-decoration-thickness: 1px; }

/* The Excel / gut / StockAI table: four columns that hold on a phone by
   scrolling inside their own box (Scroller), never the page. */
.cmp-row { display: grid; grid-template-columns: minmax(0, 1fr) 150px 150px 160px; gap: 8px; }

@media (max-width: 900px) {
 .day-list { grid-template-columns: minmax(0, 1fr); gap: 28px; position: relative; }
 .day-list::before { content: ''; position: absolute; left: 19px; top: 20px; bottom: 20px; width: 2px; background: linear-gradient(180deg, var(--lp-accent-bd), var(--lp-border)); }
 .day-num { position: relative; z-index: 1; }
 .feat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 36px 28px; }
}
@media (max-width: 600px) {
 .feat-grid { grid-template-columns: minmax(0, 1fr); }
}

/* ── Trust ── */
.trust-list { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 40px; }
.trust-item { padding: 22px 0 24px; border-top: 1px solid var(--lp-border); position: relative; }
.trust-item::before { content: ''; position: absolute; top: -1px; left: 0; width: 28px; height: 2px; background: linear-gradient(90deg, var(--lp-accent), var(--lp-beam)); }
.trust-title { font-family: var(--font-brand), system-ui, sans-serif; font-size: 17px; font-weight: 600; letter-spacing: -0.015em; color: var(--lp-text); margin: 0 0 8px; line-height: 1.35; }
.trust-desc { font-size: 14px; color: var(--lp-body); line-height: 1.68; margin: 0; }
.trust-link { display: inline-flex; align-items: center; min-height: 32px; margin-top: 8px; font-size: 13.5px; font-weight: 600; color: var(--lp-accent); text-decoration: underline; text-underline-offset: 3px; text-decoration-thickness: 1px; }

/* ── Closing band ── */
.final-sec { position: relative; background: var(--lp-strip); padding: 96px 0 88px; overflow: hidden; isolation: isolate; scroll-margin-top: 88px; }
.final-inner { max-width: 1120px; margin: 0 auto; padding: 0 48px; }
.final-title { color: #fff; max-width: 18ch; }
.final-lead { font-size: 16.5px; color: rgba(231,240,239,0.74); line-height: 1.65; margin: 0 0 44px; max-width: 56ch; }
.final-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0; border-top: 1px solid rgba(255,255,255,0.14); }
.final-path { padding: 28px 28px 8px 0; display: flex; flex-direction: column; align-items: flex-start; }
.final-path + .final-path { padding-left: 28px; border-left: 1px solid rgba(255,255,255,0.10); }
.final-path h3 { font-family: var(--font-brand), system-ui, sans-serif; font-size: 20px; font-weight: 600; letter-spacing: -0.02em; color: #fff; margin: 0 0 10px; }
.final-path p { font-size: 14px; color: rgba(231,240,239,0.72); line-height: 1.68; margin: 0 0 22px; flex: 1; }
.final-btns { display: flex; flex-wrap: wrap; gap: 8px; }
.final-btn {
 display: inline-flex; align-items: center; justify-content: center; min-height: 44px; padding: 0 18px; border-radius: 11px;
 font-size: 13.5px; font-weight: 700; text-decoration: none; color: #fff;
 border: 1px solid rgba(255,255,255,0.28); background: rgba(255,255,255,0.04);
 transition: background-color 160ms ease, border-color 160ms ease, transform 200ms var(--lp-ease);
}
.final-btn:hover { border-color: #4CC3B5; background: rgba(76,195,181,0.12); transform: translateY(-1px); }
.final-btn.is-main { background: #fff; color: #0C3A40; border-color: #fff; }
.final-btn.is-main:hover { background: #E3F4F1; }
.lp .final-btn:focus-visible { outline-color: #4CC3B5; }
.final-made { margin: 40px 0 0; font-size: 13px; color: rgba(231,240,239,0.6); }
.final-reach { margin: 14px 0 0; font-size: 13.5px; color: rgba(231,240,239,0.74); line-height: 1.6; }
.final-reach a { color: #fff; text-decoration: underline; text-underline-offset: 3px; text-decoration-thickness: 1px; overflow-wrap: anywhere; }

@media (max-width: 900px) {
 .trust-list { grid-template-columns: 1fr; }
 .upg-steps { grid-template-columns: 1fr; gap: 18px; }
 .upg-steps::before { top: 19px; bottom: 19px; left: 19px; right: auto; width: 1px; height: auto; background: linear-gradient(180deg, var(--lp-accent-bd), var(--lp-border)); }
 .upg-step { flex-direction: row; }
 .final-grid { grid-template-columns: 1fr; }
 .final-path, .final-path + .final-path { padding: 24px 0 8px; border-left: none; }
 .final-path + .final-path { border-top: 1px solid rgba(255,255,255,0.10); }
}
@media (max-width: 760px) {
 .final-sec { padding: 64px 0 56px; }
 .final-inner { padding: 0 20px; }
 .upg-card { padding: 22px 20px !important; }
 .upg-foot .btn-primary, .upg-foot .btn-ghost { width: 100%; }
 .final-btn, .final-btns { width: 100%; }
 .no-strings { margin-top: -16px; }
}

/* ── Responsive: public pages (R26) ──
   Touch widths (phone and tablet, below 1280px): every bar control is 44px,
   the footer and inline CTA links are 44px, and nothing is under 12px. */
@media (width < 1280px) {
 .nav-brand { min-width: var(--tap-min, 44px); min-height: var(--tap-min, 44px); justify-content: center; }
 .nav-link { display: inline-flex; align-items: center; justify-content: center; min-height: var(--tap-min, 44px); min-width: var(--tap-min, 44px); padding: 0 6px; box-sizing: border-box; }
 .nav-search { width: var(--tap-min, 44px); height: var(--tap-min, 44px); }
 .nav-tap { display: inline-flex; align-items: center; min-height: var(--tap-min, 44px); }
 .nav-signup { min-height: var(--tap-min, 44px); box-sizing: border-box; padding: 0 16px; }
 .lp-lang button, .lp-lang a { min-height: var(--tap-min, 44px); min-width: var(--tap-min, 44px); font-size: 12px; box-sizing: border-box; }
 .foot-link { display: flex; align-items: center; min-height: var(--tap-min, 44px); margin-bottom: 0; }
 .cta-link { min-height: var(--tap-min, 44px); display: inline-flex; align-items: center; }
 .sub-crumbs a { display: inline-flex; align-items: center; min-height: var(--tap-min, 44px); min-width: var(--tap-min, 44px); }
 .sub-toc a { min-height: var(--tap-min, 44px); display: inline-flex; align-items: center; }
}
/* The language toggle moves into the menu sheet on a phone (it is already
   there): four 44px controls plus the brand, search and menu do not fit in a
   360px bar. */
@media (width < 700px) {
 .nav-cta .lp-lang { display: none; }
}

/* Reduced motion: everything visible and still. */
@media (prefers-reduced-motion: reduce) {
 html { scroll-behavior: auto; }
 .reveal-armed, .reveal-in { opacity: 1 !important; transform: none !important; transition: none !important; }
 .lp-rise, .lp-h1 .lp-wi, .lp-frame.lp-land, .lp-swap, .faq-a, .nav-sheet, .nav-sheet-inner { animation: none !important; }
 .lp-card, .lp-card::after, .btn-primary, .btn-ghost, .nav-signup, .tour-shot img, .faq-icon, .final-btn { transition: none !important; }
 .final-btn:hover { transform: none !important; }
 .lp-card:hover, .btn-primary:hover, .btn-ghost:hover, .nav-signup:hover, .tour-row:hover .tour-shot img { transform: none !important; }
}
`
