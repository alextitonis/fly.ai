/**
 * Fly Box drop (2026-12-03, the user: "buying 500k FLYAI from website give a chance to get 1 or 2 boxes for free";
 * 65% at least one; 48 hours). On the pages with the swap box (index, start, token, earn):
 *   - while the drop runs, a banner above the swap box says so (and counts down)
 *   - after a buy in the swap box ("flyai:bought", buy.js), asks mine to roll (POST /api/boxdrop/roll: the server checks
 *     the buy on chain, that it was made here, and rolls) and shows what came out: 2 boxes / 1 box / not this time
 * Boxes are minted to the wallet by the team's task within ~10 minutes.
 */
(function () {
  var MINE = (window.flyNav && window.flyNav.MINE_API) || "https://flyai-mine.fly.dev";
  var S = {
    en: { banner: "🎁 Buy 500k+ $FLYAI here: <b>65% chance</b> of 1 or 2 free Fly Boxes", ends: "ends in {t}",
          two: "🎁🎁 You won 2 Fly Boxes!", one: "🎁 You won a Fly Box!", none: "No box this time. Thanks for buying!",
          soon: "It lands in your wallet within ~10 minutes.", see: "See your boxes", held: "Hold what you bought to roll." },
    es: { banner: "🎁 Compra 500k+ $FLYAI aquí: <b>65% de probabilidad</b> de 1 o 2 Fly Boxes gratis", ends: "termina en {t}",
          two: "🎁🎁 ¡Ganaste 2 Fly Boxes!", one: "🎁 ¡Ganaste una Fly Box!", none: "Esta vez no hubo caja. ¡Gracias por comprar!",
          soon: "Llega a tu wallet en ~10 minutos.", see: "Ver tus cajas", held: "Mantén lo que compraste para participar." },
    ko: { banner: "🎁 여기서 $FLYAI 50만 개 이상 구매 시 <b>65% 확률</b>로 Fly Box 1~2개 무료", ends: "{t} 후 종료",
          two: "🎁🎁 Fly Box 2개 당첨!", one: "🎁 Fly Box 당첨!", none: "이번엔 박스가 없어요. 구매해 주셔서 감사합니다!",
          soon: "약 10분 안에 지갑으로 도착합니다.", see: "내 박스 보기", held: "구매한 수량을 보유해야 참여됩니다." },
    tr: { banner: "🎁 Buradan 500k+ $FLYAI al: <b>%65 şansla</b> 1 veya 2 ücretsiz Fly Box", ends: "{t} sonra bitiyor",
          two: "🎁🎁 2 Fly Box kazandın!", one: "🎁 Bir Fly Box kazandın!", none: "Bu sefer kutu çıkmadı. Aldığın için teşekkürler!",
          soon: "~10 dakika içinde cüzdanına gelir.", see: "Kutularını gör", held: "Katılmak için aldığını tutmalısın." },
    "zh-Hans": { banner: "🎁 在这里买 50 万+ $FLYAI：<b>65% 概率</b>免费获得 1 或 2 个 Fly Box", ends: "{t} 后结束",
          two: "🎁🎁 你赢得了 2 个 Fly Box！", one: "🎁 你赢得了 1 个 Fly Box！", none: "这次没有盒子。感谢购买！",
          soon: "约 10 分钟内到达你的钱包。", see: "查看你的盒子", held: "需要继续持有所买的数量才能参与。" },
    "zh-Hant": { banner: "🎁 在這裡買 50 萬+ $FLYAI：<b>65% 機率</b>免費獲得 1 或 2 個 Fly Box", ends: "{t} 後結束",
          two: "🎁🎁 你贏得了 2 個 Fly Box！", one: "🎁 你贏得了 1 個 Fly Box！", none: "這次沒有盒子。感謝購買！",
          soon: "約 10 分鐘內到達你的錢包。", see: "查看你的盒子", held: "需要繼續持有所買的數量才能參與。" },
    vi: { banner: "🎁 Mua từ 500k $FLYAI tại đây: <b>65% cơ hội</b> nhận 1 hoặc 2 Fly Box miễn phí", ends: "kết thúc sau {t}",
          two: "🎁🎁 Bạn đã trúng 2 Fly Box!", one: "🎁 Bạn đã trúng một Fly Box!", none: "Lần này chưa có hộp. Cảm ơn bạn đã mua!",
          soon: "Hộp sẽ về ví của bạn trong khoảng 10 phút.", see: "Xem hộp của bạn", held: "Hãy giữ số bạn đã mua để được tham gia." },
  };
  function tr(k, v) {
    var lang = (window.flyI18n && window.flyI18n.lang) || document.documentElement.lang || "en";
    var s = (S[lang] || S.en)[k] || S.en[k];
    if (v) for (var x in v) s = s.replace("{" + x + "}", v[x]);
    return s;
  }
  function left(ms) {
    var s = Math.max(0, Math.floor(ms / 1000)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h + "h " + m + "m";
  }
  var css = document.createElement("style");
  css.textContent = ".bd-banner{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center;justify-content:space-between;" +
    "margin:0 0 12px;padding:12px 16px;border-radius:14px;border:1px solid rgba(94,242,204,.45);background:rgba(94,242,204,.08);" +
    "color:var(--text,#fff);font-size:15px}.bd-banner b{color:#5ef2cc}.bd-banner small{color:var(--muted,#9ba5a1)}" +
    ".bd-pop{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:9999;max-width:min(420px,calc(100vw - 32px));" +
    "padding:18px 20px;border-radius:18px;background:#0a0f0e;border:1px solid #5ef2cc;color:#fff;box-shadow:0 10px 40px rgba(0,0,0,.6);" +
    "text-align:center;font:500 16px Outfit,Inter,sans-serif}.bd-pop h3{margin:0 0 6px;font-size:22px}.bd-pop p{margin:4px 0;color:#cfe3dc}" +
    ".bd-pop a{color:#5ef2cc}.bd-pop button{position:absolute;right:10px;top:6px;background:none;border:0;color:#9ba5a1;font-size:20px;cursor:pointer}";
  document.head.appendChild(css);

  var info = null;
  function banner() {
    if (!info || !info.on) return;
    var box = document.querySelector("#buy");
    if (!box || document.querySelector(".bd-banner")) return;
    var b = document.createElement("div");
    b.className = "bd-banner";
    b.innerHTML = "<span>" + tr("banner") + "</span><small></small>";
    box.parentNode.insertBefore(b, box);
    var tick = function () {
      var ms = info.end - Date.now();
      if (ms <= 0) { b.remove(); return; }
      b.querySelector("small").textContent = tr("ends", { t: left(ms) });
      setTimeout(tick, 30000);
    };
    tick();
  }
  fetch(MINE + "/api/boxdrop/0x0000000000000000000000000000000000000000").then(function (r) { return r.json(); })
    .then(function (j) { info = j; banner(); setTimeout(banner, 2000); }).catch(function () {});

  // One roll response can carry several fresh rolls; queue their popups so
  // each result is seen instead of the last one replacing the rest unseen.
  var popQueue = [];
  function pop(html) {
    if (document.querySelector(".bd-pop")) { popQueue.push(html); return; }
    var p = document.createElement("div");
    p.className = "bd-pop";
    p.innerHTML = '<button aria-label="close">×</button>' + html;
    var timer = null, closed = false;
    var close = function () {
      if (closed) return;
      closed = true;
      clearTimeout(timer);
      p.remove();
      if (popQueue.length) pop(popQueue.shift());
    };
    p.querySelector("button").onclick = close;
    document.body.appendChild(p);
    timer = setTimeout(close, 25000);
  }
  function show(r) {
    if (r.boxes === 2) pop("<h3>" + tr("two") + "</h3><p>" + tr("soon") + '</p><p><a href="/traderflies/boxes">' + tr("see") + "</a></p>");
    else if (r.boxes === 1) pop("<h3>" + tr("one") + "</h3><p>" + tr("soon") + '</p><p><a href="/traderflies/boxes">' + tr("see") + "</a></p>");
    else if (r.note === "not held") pop("<p>" + tr("held") + "</p>");
    else pop("<p>" + tr("none") + "</p>");
  }
  // after a buy: the chain and the swap log need a moment; try a few times (a buy paid on another chain lands later)
  window.addEventListener("flyai:bought", function (e) {
    var wallet = e && e.detail && e.detail.wallet;
    if (!wallet || !info || !info.on) return;
    var tries = [8000, 25000, 60000, 120000], i = 0;
    var go = function () {
      fetch(MINE + "/api/boxdrop/roll", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ wallet: wallet }) })
        .then(function (r) { return r.json(); })
        .then(function (j) {
          if (j && j.rolls && j.rolls.length) { j.rolls.forEach(show); return; }
          if (++i < tries.length) setTimeout(go, tries[i] - tries[i - 1]);
        })
        .catch(function () { if (++i < tries.length) setTimeout(go, tries[i] - tries[i - 1]); });
    };
    setTimeout(go, tries[0]);
  });
})();
