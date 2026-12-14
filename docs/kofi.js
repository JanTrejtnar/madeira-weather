/* Ko-fi: nenápadný odkaz na dobrovolné příspěvky. Bez embed skriptů a třetích stran (výkon, soukromí), jen inline SVG + odkaz.
 *
 * Použití: do stránky vložit <div data-kofi="card|line"></div> (volitelně data-kofi-msg-cs/-en, data-kofi-cta-cs/-en)
 * a načíst <script src="kofi.js" defer></script>. Jazyk se bere z <html lang> a při jeho změně (přepínač CZ/EN) se text přepíše sám.
 * Varianty: "card" = čistá karta s jemným ohraničením (kontextové místo), "line" = jedna malá řádka do patičky
 * ({author} v textu je odkaz na autorovy stránky), "icon" = malé čtvercové tlačítko s hrníčkem do záhlaví.
 * Akcentní barva se přebírá z proměnné --acc stránky (oranžová východ / fialová západ), jinak jantarová. */
(() => {
  const URL = "https://ko-fi.com/jantrejtnar";
  const SITE = "https://www.jantrejtnar.cz"; // autorovy stránky: v patičce je jméno autora odkaz sem
  const DEFAULTS = {
    card: {
      msg: { cs: "Pomohla vám předpověď nad mraky? Pozvěte mě na Ponchu 🍹", en: "Enjoyed the sunrise above the clouds? Buy me a Poncha 🍹" },
      cta: { cs: "Podpořit na Ko-fi", en: "Support on Ko-fi" },
    },
    line: {
      msg: { cs: "Vytvořil {author} sám ·", en: "Built solo by {author} ·" },
      cta: { cs: "Podpořte tenhle bezplatný projekt na Ko-fi ☕", en: "Support this free project on Ko-fi ☕" },
    },
  };
  const CUP = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="h-5 w-5">'
    + '<path d="M3 9h14v6a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5Z"/><path d="M17 10.5h1.5a2.5 2.5 0 0 1 0 5H17"/>'
    + '<path d="M10 17.2c-1.9-1.3-2.9-2.2-2.9-3.4a1.6 1.6 0 0 1 2.9-.9 1.6 1.6 0 0 1 2.9.9c0 1.2-1 2.1-2.9 3.4Z" fill="currentColor" stroke="none"/>'
    + '<path d="M7 3.5v2M10 3v2.5M13 3.5v2"/></svg>';
  const EXT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class="h-3 w-3"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>';

  const css = document.createElement("style");
  css.textContent = ".kofi-card{transition:border-color .2s,background-color .2s}"
    + ".kofi-card:hover,.kofi-card:focus-visible{border-color:rgba(var(--acc,251,146,60),.55);background:rgba(var(--acc,251,146,60),.08)}"
    + ".kofi-card:focus-visible,.kofi-line a:focus-visible{outline:2px solid rgba(var(--acc,251,146,60),.8);outline-offset:2px}"
    + ".kofi-line a{text-decoration:underline;text-decoration-color:rgba(148,163,184,.4);text-underline-offset:2px}"
    + ".kofi-line a:hover{color:#e2e8f0;text-decoration-color:rgba(var(--acc,251,146,60),.8)}"
    + "@media (prefers-reduced-motion:reduce){.kofi-card{transition:none}}";
  document.head.appendChild(css);

  const pick = (o) => o[document.documentElement.lang === "cs" ? "cs" : "en"];

  function render(host) {
    const variant = host.dataset.kofi === "line" ? "line" : host.dataset.kofi === "icon" ? "icon" : "card";
    const l = document.documentElement.lang === "cs" ? "cs" : "en";
    if (variant === "icon") {
      const a = document.createElement("a");
      a.href = URL; a.target = "_blank"; a.rel = "noopener noreferrer";
      a.className = "kofi-card flex h-[34px] w-[34px] items-center justify-center rounded-xl border border-white/15 acc-200";
      a.title = a.ariaLabel = l === "cs" ? "Podpořit na Ko-fi" : "Support on Ko-fi";
      a.innerHTML = CUP;
      host.className = "shrink-0";
      host.replaceChildren(a);
      return;
    }
    const d = DEFAULTS[variant];
    const msg = host.dataset["kofiMsg" + (l === "cs" ? "Cs" : "En")] || pick(d.msg);
    const cta = host.dataset["kofiCta" + (l === "cs" ? "Cs" : "En")] || pick(d.cta);
    const a = document.createElement("a");
    a.href = URL; a.target = "_blank"; a.rel = "noopener noreferrer";
    const text = (s) => Object.assign(document.createElement("span"), { textContent: s });
    if (variant === "line") {
      host.className = "kofi-line flex flex-wrap items-center gap-x-1.5 text-xs text-slate-500 " + (host.dataset.kofiClass || "");
      a.className = "inline-flex min-h-8 items-center rounded font-medium text-slate-400 transition-colors";
      a.textContent = cta;
      const [before, after] = msg.split("{author}");
      if (after === undefined) return host.replaceChildren(text(msg), a);
      const me = document.createElement("a");
      me.href = SITE; me.target = "_blank"; me.rel = "noopener";
      me.textContent = "Jan";
      me.className = "text-slate-400 transition-colors";
      host.replaceChildren(text(before), me, text(after), a);
      return;
    }
    host.className = host.dataset.kofiClass || "";
    a.className = "kofi-card group flex items-center gap-3 rounded-2xl border border-white/10 bg-white/5 p-3.5 sm:p-4";
    const icon = document.createElement("span");
    icon.className = "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/5 acc-200";
    icon.innerHTML = CUP;
    const body = document.createElement("span");
    body.className = "min-w-0 flex-1";
    const m = text(msg); m.className = "block text-sm font-medium text-slate-200";
    const c = text(cta); c.className = "mt-0.5 inline-flex items-center gap-1 text-xs font-semibold acc-200";
    c.insertAdjacentHTML("beforeend", EXT);
    body.append(m, c);
    a.append(icon, body);
    host.replaceChildren(a);
  }

  const hosts = [...document.querySelectorAll("[data-kofi]")];
  hosts.forEach(render);
  // přepínač jazyka stránek nastavuje <html lang>; text se přepíše bez zásahu do kódu stránek
  new MutationObserver(() => hosts.forEach(render)).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
})();
