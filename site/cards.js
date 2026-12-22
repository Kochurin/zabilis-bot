// Расписка и грамота на canvas. Те же размеры, что в card.py.
(function () {
  const W = 1080, PLATE = 170;
  const INK = "#1f3a93", RED = "#c8322b", GOLD = "#b98a2f", CREAM = "#fbf3dd", BROWN = "#4a2f1b", NAVY = "#13233f";
  const F = { hand: "Hand", text: "Body", head: "Head" };
  const font = (name, size, weight = 400) => `${weight} ${size}px ${F[name]}`;
  const clean = (t, spare) => (t || "").replace(/[^\u0020-\u007e\u00a0-\u00ff\u0400-\u045f\u0490\u0491\u2013\u2014\u2018-\u201e\u2026№]/g, "").replace(/\s+/g, " ").trim() || spare;

  function sheet(h, fill) {
    const c = document.createElement("canvas");
    c.width = W; c.height = h;
    const d = c.getContext("2d");
    d.fillStyle = fill; d.fillRect(0, 0, W, h);
    return [c, d];
  }
  // y как в Pillow с якорем "la": верх выносных элементов
  function text(d, x, y, s, f, color, align = "left") {
    d.font = f; d.fillStyle = color; d.textAlign = align; d.textBaseline = "alphabetic";
    d.fillText(s, x, y + d.measureText("Нgдй").fontBoundingBoxAscent);
  }
  function at(d, x, y, s, f, color, align = "left", base = "alphabetic") {
    d.font = f; d.fillStyle = color; d.textAlign = align; d.textBaseline = base; d.fillText(s, x, y);
  }
  function wrap(d, s, width) {
    const lines = []; let line = "";
    for (let word of s.split(" ")) {
      while (d.measureText(word).width > width) {
        let i = word.length;
        while (i > 1 && d.measureText(word.slice(0, i)).width > width) i--;
        if (line) { lines.push(line); line = ""; }
        lines.push(word.slice(0, i)); word = word.slice(i);
      }
      const probe = (line + " " + word).trim();
      if (d.measureText(probe).width <= width) line = probe; else { lines.push(line); line = word; }
    }
    if (line) lines.push(line);
    return lines;
  }
  function block(d, x, y, s, name, size, width, rows, color, weight, align = "left", lead = 1.02, low = 30) {
    let lines;
    for (;;) {
      d.font = font(name, size, weight);
      lines = wrap(d, s, width);
      if (lines.length <= rows || size <= low) break;
      size -= 4;
    }
    if (lines.length > rows) { lines = lines.slice(0, rows); lines[rows - 1] = lines[rows - 1].slice(0, -1).trimEnd() + "…"; }
    for (const l of lines) { text(d, x, y, l, font(name, size, weight), color, align); y += Math.trunc(size * lead); }
    return y;
  }
  function line(d, x, y, s, name, size, width, color, weight, align = "left", low = 36) {
    d.font = font(name, size, weight);
    while (size > low && d.measureText(s).width > width) d.font = font(name, size -= 2, weight);
    if (d.measureText(s).width > width) {
      while (d.measureText(s + "…").width > width) s = s.slice(0, -1);
      s += "…";
    }
    at(d, x, y, s, d.font, color, align);
  }
  function stamp(d, x, y, r, top, mid, angle = -14) {
    d.save(); d.translate(x, y); d.rotate(angle * Math.PI / 180); d.globalAlpha = .82; d.strokeStyle = RED;
    for (const [rad, w] of [[r, 7], [r - 16, 3]]) { d.lineWidth = w; d.beginPath(); d.arc(0, 0, rad - w / 2, 0, 7); d.stroke(); }
    let size = 60; d.font = font("head", size);
    while (d.measureText(top).width > r * 1.62) d.font = font("head", size -= 2);
    at(d, 0, -14, top, d.font, RED, "center", "middle");
    at(d, 0, 42, mid, font("text", 30, 600), RED, "center", "middle");
    d.restore();
  }
  function plate(src, logo, ad) {
    if (!ad) return src;
    const [c, d] = sheet(src.height + PLATE, NAVY);
    d.drawImage(src, 0, 0);
    const h = src.height;
    d.drawImage(logo, 48, h + 16, 138, 138);
    at(d, 204, h + 78, "SkyrimVPN", font("head", 70), "#fff");
    at(d, 206, h + 134, "@SkyrimVPN_bot, 3 дня бесплатно", font("text", 38, 600), "#ffd98a");
    at(d, W - 48, h + 58, "Реклама", font("text", 30, 500), "#d5deee", "right");
    return c;
  }

  function receipt({ topic, yes, no, due, stake, made, sealed }, logo, ad) {
    const h = 1230, [c, d] = sheet(h, "#fbfaf4");
    d.fillStyle = "#c9dcea";
    for (let p = 0; p < h; p += 45) { d.fillRect(p - 1, 0, 2, h); d.fillRect(0, p - 1, W, 2); }
    d.fillStyle = "#e79a94"; d.fillRect(943, 0, 4, h);
    text(d, 80, 62, "Расписка", font("head", 104), INK);
    text(d, 84, 196, sealed ? "Мы, нижеподписавшиеся, забились:" : "Нужен тот, кто не согласен:", font("text", 34, 500), "#56607a");
    let y = block(d, 80, 250, `«${clean(topic, "спор без слов")}»`, "hand", 96, 830, 4, INK, 700, "left", .9, 52);
    y = Math.max(y + 34, 560);
    for (const [label, name] of [["Так и будет:", yes], ["Не будет:", no]]) {
      text(d, 84, y + 22, label, font("text", 34, 500), "#56607a");
      if (name) line(d, 344, y + 66, clean(name, "Участник"), "hand", 72, 555, INK, 700);
      else line(d, 344, y + 62, "кто смелый?", "hand", 56, 555, "#9aa5c0", 700);
      d.fillStyle = INK; d.fillRect(336, y + 77, 569, 2);
      y += 104;
    }
    y += 14;
    text(d, 84, y + 16, "Вскрываем:", font("text", 34, 500), "#56607a");
    text(d, 340, y, due, font("hand", 68, 700), RED);
    y += 100;
    if (stake) {
      text(d, 84, y + 6, "Кто неправ,", font("text", 34, 500), "#56607a");
      block(d, 340, y - 8, clean(stake, ""), "hand", 62, 560, 2, INK, 700, "left", .86, 40);
    }
    if (sealed) stamp(d, 790, 1080, 124, "ЗАБИЛИСЬ", made);
    return plate(c, logo, ad);
  }

  function diploma({ winner, topic, loser, said, span, how }, logo, ad) {
    const h = 1350, [c, d] = sheet(h, CREAM), mid = W / 2;
    d.strokeStyle = RED; d.lineWidth = 16; d.strokeRect(36, 36, W - 72, h - 72);
    d.strokeStyle = GOLD; d.lineWidth = 4; d.strokeRect(58, 58, W - 116, h - 116);
    const rhomb = (x, y, r, fill, edge) => {
      d.beginPath(); d.moveTo(x, y - r); d.lineTo(x + r, y); d.lineTo(x, y + r); d.lineTo(x - r, y); d.closePath();
      d.fillStyle = fill; d.fill(); if (edge) { d.strokeStyle = edge; d.lineWidth = 4; d.stroke(); }
    };
    for (const [x, y] of [[56, 56], [W - 56, 56], [56, h - 56], [W - 56, h - 56]]) { rhomb(x, y, 34, CREAM, GOLD); rhomb(x, y, 16, RED); }
    d.fillStyle = GOLD;
    for (let i = 0; i < 9; i++) {
      const t = (100 + i * 17) * Math.PI / 180;
      for (const side of [1, -1]) {
        const x = mid + side * Math.cos(t) * 118, y = 218 + Math.sin(t) * 104, a = t + Math.PI / 2;
        for (const bend of [.55, -.55]) {
          d.save(); d.translate(x, y); d.rotate(side === 1 ? a + bend : Math.PI - a - bend);
          d.beginPath(); d.moveTo(0, 0); d.quadraticCurveTo(22, -18, 44, 0); d.quadraticCurveTo(22, 18, 0, 0); d.fill(); d.restore();
        }
      }
    }
    at(d, mid, 214, "1:0", font("head", 92), RED, "center", "middle");
    at(d, mid, 420, "ГРАМОТА", font("head", 158), RED, "center", "middle");
    at(d, mid, 540, "вручается за правоту в споре", font("text", 36, 500), BROWN, "center", "middle");
    line(d, mid, 690, clean(winner, "Участник"), "head", 128, 860, BROWN, 400, "center", 50);
    d.fillStyle = GOLD; d.fillRect(150, 735, W - 300, 3);
    let y = block(d, mid, 770, `«${clean(topic, "спор без слов")}»`, "hand", 76, 850, 3, INK, 700, "center", .92, 46);
    y = Math.max(y + 24, 980);
    block(d, mid, y, `${clean(loser, "Соперник")} в ответ: «${said}». Время рассудило`, "text", 34, 840, 2, BROWN, 500, "center", 1.35, 26);
    at(d, 110, 1185, span, font("text", 30, 500), BROWN, "left", "middle");
    at(d, 110, 1232, how, font("text", 30, 500), BROWN, "left", "middle");
    stamp(d, 860, 1165, 108, "ПРАВОТА", "доказана", -10);
    return plate(c, logo, ad);
  }
  window.Cards = { receipt, diploma };
})();
