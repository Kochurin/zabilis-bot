const assert = require("assert");
const D = require("../site/dates.js");
const data = require("./dates.json");
const rules = require("../rules.json");
const cases = require("./rules_cases.json");

const now = Date.parse(data.now + "Z");
let n = 0, bad = [];
for (const mode of ["topic", "answer"]) for (const [text, want] of data[mode]) {
  let got;
  try { const at = D.parse(text, now, mode === "answer"); got = at === null ? null : new Date(at).toISOString().slice(0, 16); }
  catch (e) { got = e instanceof D.DateError ? "error" : String(e); }
  n++;
  if (got !== want) bad.push([mode, text, want, got]);
}
for (const [key, rows] of Object.entries(cases)) {
  const [field, kind] = key.split("_");
  for (const text of rows) {
    const hit = Object.values(rules).some(r => r[field].some(p => new RegExp(p).test(D.norm(text))));
    n++;
    if (hit !== (kind === "bad")) bad.push([key, text]);
  }
}
assert.deepStrictEqual(bad, []);
console.log("ok", n);
