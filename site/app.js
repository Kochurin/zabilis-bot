"use strict";
const $ = id => document.getElementById(id);
const CFG = window.CFG, AD = CFG.ad;
const STAKES = ["печёт блины на всех", "поёт в голосовом один куплет", "неделю ходит со смешной аватаркой", "пишет победителю оду из 8 строк", "месяц первым моет посуду"];
let RULES = null, logo = null, current = null, canvas = null;

const nowLocal = () => Date.now() - new Date().getTimezoneOffset() * 6e4;
const short = ms => { const p = Dates.parts(ms), z = n => String(n).padStart(2, "0"); return `${z(p.d)}.${z(p.m)}.${p.y}`; };

// реклама: одна настройка выключает всю
document.querySelectorAll("[data-ad]").forEach(el => { el.hidden = !AD; });
document.querySelectorAll("[data-adlink]").forEach(a => { a.href = "https://t.me/SkyrimVPN_bot?start=zabilis"; });
if (CFG.bot) { $("bot").hidden = false; $("botLink").href = `https://t.me/${CFG.bot}?start=site`; }

function refuse(text, field) {
  const t = Dates.norm(text);
  const rule = Object.values(RULES).find(r => r[field].some(p => new RegExp(p).test(t)));
  return rule ? rule.text : null;
}

// ссылка: всё после #, на сервер не уходит
function encode(o) {
  const bytes = new TextEncoder().encode(JSON.stringify([1, o.topic, o.a, o.r, o.yes ? 1 : 0, o.stake, o.due, o.made, o.win]));
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function decode(code) {
  if (code.length > 2500) throw 0;
  const bytes = Uint8Array.from(atob(code.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
  const v = JSON.parse(new TextDecoder().decode(bytes));
  const str = (s, n) => { if (typeof s !== "string" || s.length > n) throw 0; return s; };
  const num = x => { if (!Number.isFinite(x) || x < 0 || x > 4e12) throw 0; return x; };
  if (v[0] !== 1) throw 0;
  const o = { topic: str(v[1], 200), a: str(v[2], 40), r: str(v[3], 40), yes: !!v[4], stake: str(v[5], 100), due: num(v[6]), made: num(v[7]), win: ["a", "r", "draw"].includes(v[8]) ? v[8] : "" };
  // ссылку могли собрать руками, проверяем так же, как форму
  if (refuse(o.topic, "topic") || refuse(o.stake, "stake") || refuse(o.a, "topic") || refuse(o.r, "topic")) throw 0;
  return o;
}
const linkFor = o => location.origin + location.pathname + "#" + encode(o);

function render(o) {
  const names = o.yes ? [o.a, o.r] : [o.r, o.a];
  if (!o.win || o.win === "draw") {
    return Cards.receipt({ topic: o.topic, yes: names[0], no: names[1], due: Dates.human(o.due, true), stake: o.stake || "просто признаёт, что был неправ", made: short(o.made), sealed: !!o.r }, logo, AD);
  }
  const winA = o.win === "a";
  return Cards.diploma({ winner: winA ? o.a : o.r, loser: winA ? o.r : o.a, topic: o.topic, said: winA === o.yes ? "не будет" : "так и будет", span: `${short(o.made)} – ${short(o.due)}`, how: "Итог записали сами спорщики" }, logo, AD);
}

function show(o, note) {
  current = o;
  canvas = render(o);
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", `${o.win && o.win !== "draw" ? "Грамота" : "Расписка"}: ${o.topic}. Срок ${Dates.human(o.due, true)}`);
  $("card").replaceChildren(canvas);
  for (const id of ["make", "join", "how"]) $(id).hidden = true;
  document.body.classList.add("viewing");
  $("result").hidden = false;
  const winner = o.win === "a" ? o.a : o.r;
  $("resultTitle").textContent = o.win === "draw" ? "Ничья" : o.win ? `Правота за ${winner}` : o.r ? "Забились!" : "Расписка готова";
  $("resultHint").textContent = note || (o.win === "draw" ? "Никто никому ничего не должен." : o.win ? (o.stake ? `${o.win === "a" ? o.r : o.a} по уговору ${o.stake}.` : "Отправьте грамоту в чат.") :
    o.r ? `Отправьте расписку другу. Вскрываем ${Dates.human(o.due, true)}: откройте эту же ссылку.` : "Отправьте другу ссылку. Он впишет имя и нажмёт «Забились».");
  $("share").textContent = o.win ? "Отправить в чат" : "Отправить другу";
  $("calendar").hidden = !!o.win || !o.r;
  $("judge").hidden = !!o.win || !o.r;
  if (!$("judge").hidden) {
    $("early").textContent = nowLocal() < o.due ? `Рано: срок ${Dates.human(o.due, true)}. Но если всё уже ясно, отмечайте.` : "Срок вышел. Договоритесь и нажмите.";
    $("winYes").textContent = `Прав: ${o.a}`;
    $("winNo").textContent = `Прав: ${o.r}`;
  }
  $("status").textContent = "";
  remember(o);
  $("result").focus({ preventScroll: true });
  scrollTo(0, 0);
}
function go(o, note) {
  history.pushState(null, "", "#" + encode(o));
  show(o, note);
}

// список расписок только на этом устройстве
const stored = () => { try { const v = JSON.parse(localStorage.zabilis || "[]"); return Array.isArray(v) ? v : []; } catch { return []; } };
const store = v => { try { localStorage.zabilis = JSON.stringify(v); } catch { /* приватный режим */ } };
function remember(o) {
  const same = x => x.topic === o.topic && x.made === o.made;
  store([{ topic: o.topic, made: o.made, due: o.due, done: !!o.win, code: encode(o) }, ...stored().filter(x => !same(x))].slice(0, 20));
  list();
}
function list() {
  const rows = stored();
  $("mine").hidden = !rows.length;
  $("mineList").replaceChildren(...rows.map(x => {
    const li = document.createElement("li"), a = document.createElement("a");
    a.href = "#" + x.code;
    a.textContent = x.topic;
    const left = Math.ceil((x.due - nowLocal()) / 864e5);
    li.append(a, x.done ? ", итог есть" : left > 0 ? `, осталось дней: ${left}` : ", пора вскрывать");
    return li;
  }));
}

// форма
function readDue() {
  const own = $("due").value.trim(), now = nowLocal();
  const at = own ? Dates.parse(own, now, true) : Dates.parse($("topic").value, now);
  if (!at) throw new Dates.DateError(own ? "Не понял срок. Например: через месяц, до 1 июня, к лету" : "Напишите, когда вскрываем");
  return at;
}
function preview() {
  try { $("when").textContent = "Вскрываем " + Dates.human(readDue()); }
  catch { $("when").textContent = ""; }
}
function chips(box, words, input) {
  $(box).replaceChildren(...words.map(w => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = w;
    b.onclick = () => { $(input).value = w; preview(); };
    return b;
  }));
}
const year = () => { const p = Dates.parts(nowLocal()); return p.m < 12 ? p.y : p.y + 1; };
chips("dueChips", [`до конца ${year()} года`, "к лету", "через месяц", "через неделю"], "due");
chips("stakeChips", STAKES, "stake");
$("topic").oninput = $("due").oninput = preview;

$("form").onsubmit = e => {
  e.preventDefault();
  const topic = $("topic").value.replace(/\s+/g, " ").trim(), stake = $("stake").value.trim(), a = $("name").value.trim();
  const fail = (text, id) => { $("error").textContent = text; $(id).focus(); };
  if (!topic) return fail("Напишите, о чём спорите", "topic");
  let why = refuse(topic, "topic");
  if (why) return fail(why, "topic");
  let due;
  try { due = readDue(); } catch (err) { return fail(err.message, "due"); }
  if (!a) return fail("Впишите своё имя, оно будет в расписке", "name");
  if ((why = refuse(a, "topic"))) return fail(why, "name");
  if ((why = refuse(stake, "stake"))) return fail(why, "stake");
  $("error").textContent = "";
  go({ topic, a, r: "", yes: !$("against").checked, stake, due, made: nowLocal(), win: "" });
};

$("joinForm").onsubmit = e => {
  e.preventDefault();
  const r = $("rival").value.trim(), why = r ? refuse(r, "topic") : "Впишите имя";
  if (why) { $("joinError").textContent = why; return; }
  go({ ...current, r, made: nowLocal() }, "Расписка с печатью. Отправьте эту ссылку обратно другу, чтобы она была у обоих.");
};

$("winYes").onclick = () => go({ ...current, win: "a" });
$("winNo").onclick = () => go({ ...current, win: "r" });
$("draw").onclick = () => go({ ...current, win: "draw" });

const file = () => new Promise(done => canvas.toBlob(b => done(new File([b], current.win && current.win !== "draw" ? "gramota.png" : "raspiska.png", { type: "image/png" })), "image/png"));
function download(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
async function copy() {
  const url = linkFor(current);
  try { await navigator.clipboard.writeText(url); $("status").textContent = "Ссылка скопирована"; }
  catch { $("status").textContent = url; }
}
$("copy").onclick = copy;
$("save").onclick = async () => { const f = await file(); download(f, f.name); $("status").textContent = "Картинка сохранена"; };
$("share").onclick = async () => {
  const url = linkFor(current), text = current.win ? "Спор закрыт" : current.r ? "Мы забились. Храни расписку" : "Забьёмся? Открой и впиши имя";
  if (!navigator.share) return copy();
  const f = await file();
  const data = { title: "Забились", text: `${text}\n${url}` };
  if (navigator.canShare?.({ files: [f] })) data.files = [f]; else { data.text = text; data.url = url; }
  try { await navigator.share(data); } catch (err) { if (err.name !== "AbortError") copy(); }
};
$("calendar").onclick = () => {
  const stamp = ms => new Date(ms).toISOString().replace(/[-:]|\.\d{3}|Z/g, "");
  const esc = s => s.replace(/[\\;,]/g, "\\$&").replace(/[\r\n]+/g, " ");
  const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//zabilis//RU", "BEGIN:VEVENT", `UID:${current.made}@zabilis`, `DTSTAMP:${stamp(Date.now())}Z`,
    `DTSTART:${stamp(current.due)}`, `DTEND:${stamp(current.due + 36e5)}`, `SUMMARY:${esc("Вскрываем спор: " + current.topic)}`, `DESCRIPTION:${esc(linkFor(current))}`,
    "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Забились", "TRIGGER:PT0M", "END:VALARM", "END:VEVENT", "END:VCALENDAR"].join("\r\n");
  download(new Blob([ics], { type: "text/calendar" }), "spor.ics");
};
$("forget").onclick = () => { store([]); list(); };

function demos() {
  const made = Date.UTC(2026, 11, 22), due = Date.UTC(2027, 5, 1, 12), base = { topic: "До лета Ваня не бросит курить", a: "Аня", r: "Ваня", yes: false, stake: "печёт блины на всех", due, made };
  for (const [id, win, label] of [["demoReceipt", "", "Пример расписки с печатью"], ["demoDiploma", "a", "Пример грамоты"]]) {
    const c = render({ ...base, win });
    c.setAttribute("role", "img");
    c.setAttribute("aria-label", label);
    $(id).replaceChildren(c);
  }
}

function route() {
  const code = location.hash.slice(1);
  for (const id of ["join", "result"]) $(id).hidden = true;
  $("make").hidden = $("how").hidden = false;
  $("error").textContent = "";
  document.body.classList.remove("viewing");
  list();
  if (!code) return;
  let o;
  try { o = decode(code); } catch { $("error").textContent = "Ссылка повреждена или с таким условием спорить нельзя. Начните спор заново."; return; }
  if (o.r || stored().some(x => x.code === code)) return show(o);
  current = o;
  $("make").hidden = $("how").hidden = true;
  $("join").hidden = false;
  document.body.classList.add("viewing");
  const c = render(o);
  c.setAttribute("role", "img");
  c.setAttribute("aria-label", `${o.a} предлагает спор: ${o.topic}. Срок ${Dates.human(o.due, true)}. ${o.stake ? "Кто неправ, " + o.stake : ""}`);
  $("joinCard").replaceChildren(c);
  if (o.due < nowLocal()) { $("joinForm").hidden = true; $("join").querySelector("h1").textContent = "Срок этого вызова уже вышел"; }
}

async function start() {
  RULES = await (await fetch("rules.json")).json();
  logo = new Image();
  logo.src = "vpn-logo.png";
  await Promise.all([logo.decode(), document.fonts.load("40px Head"), document.fonts.load("700 40px Hand", "абв"), document.fonts.load("500 40px Body", "абв")]);
  addEventListener("popstate", route);
  route();
  demos();
  document.body.dataset.ready = "1";
}
start();
