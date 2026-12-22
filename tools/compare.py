"""Сверка: на каждый день за полтора года страница и бот должны называть одну и ту же дату."""
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
import dates

PHRASES = ["через неделю", "через месяц", "через полгода", "через полтора года", "к лету", "этим летом", "зимой", "до зимы", "весной", "осенью",
           "до конца года", "до конца месяца", "в начале месяца", "в середине месяца", "в середине лета", "к концу зимы", "до нового года",
           "в пятницу", "в следующую среду", "на выходных", "на следующей неделе", "завтра", "сегодня", "до 31 числа", "в мае", "к марту",
           "до 29 февраля", "в 2028 году"]


def main() -> None:
    rows = []
    day = datetime(2026, 12, 1, 9)
    while day < datetime(2028, 6, 1):
        for text in PHRASES:
            try:
                got = dates.parse(text, day)
                got = got and got.strftime("%Y-%m-%dT%H:%M")
            except dates.DateError:
                got = "error"
            rows.append([day.strftime("%Y-%m-%dT%H:%M"), text, got])
        day += timedelta(days=1, hours=7)
    js = r"""const D=require(process.argv[1]);let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const out=[];
for(const [now,text,want] of JSON.parse(s)){let got;try{const at=D.parse(text,Date.parse(now+'Z'));got=at===null?null:new Date(at).toISOString().slice(0,16)}catch(e){got='error'}
if(got!==want)out.push([now,text,want,got])}console.log(JSON.stringify(out.slice(0,8)));process.exit(out.length?1:0)})"""
    done = subprocess.run(["node", "-e", js, str(ROOT / "site" / "dates.js")], input=json.dumps(rows), text=True, encoding="utf-8", capture_output=True)
    print(len(rows), "фраз,", "расхождения: " + done.stdout if done.returncode else "расхождений нет", done.stderr)
    sys.exit(done.returncode)


main()
