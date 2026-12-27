#!/usr/bin/env python3
"""Builds the Nightmare Tour page from desktop/tour/script.json.  `--check` fails if the committed page is stale."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "desktop/tour/script.json"
OUT = ROOT / "desktop/airootfs/usr/share/nightmare/tour/index.html"

TEMPLATE = r"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tour do Nightmare OS</title>
<style>
:root{--bg:#050505;--s1:#101010;--fg:#F5F5F5;--mute:#A6A6A6;--red:#E32636;--red2:#9F1423;--org:#FF781F;--glass:rgba(16,16,16,.66);--line:rgba(255,255,255,.12)}
*{box-sizing:border-box}html{color-scheme:dark}
body{margin:0;min-height:100vh;background:radial-gradient(1200px 700px at 78% 30%,rgba(159,20,35,.38),transparent 60%),radial-gradient(900px 600px at 10% 100%,rgba(227,38,54,.14),transparent 60%),var(--bg);color:var(--fg);font:17px/1.55 Inter,"Segoe UI",system-ui,sans-serif;display:flex;flex-direction:column}
header{display:flex;align-items:center;gap:12px;padding:18px 32px}
header img{width:34px;height:34px}header b{letter-spacing:.22em;font-size:13px}header b i{font-style:normal;color:var(--red)}
.who{margin-left:auto;color:var(--mute);font-size:14px}
main{flex:1;display:grid;grid-template-columns:minmax(300px,5fr) minmax(300px,6fr);gap:40px;padding:8px 32px 20px;align-items:center;max-width:1500px;width:100%;margin:0 auto}
.kicker{color:var(--org);font-size:13px;letter-spacing:.16em;text-transform:uppercase;margin:0 0 10px}
h1{font-size:clamp(30px,4.4vw,56px);line-height:1.05;margin:0 0 22px;letter-spacing:-.01em}
ul{list-style:none;margin:0;padding:0;display:grid;gap:10px}
li{padding:12px 16px;border:1px solid var(--line);background:var(--glass);border-radius:14px;backdrop-filter:blur(14px)}
li::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--red);margin-right:12px}
.visual{border:1px solid var(--line);border-radius:22px;background:var(--glass);backdrop-filter:blur(18px);overflow:hidden;display:grid;place-items:center;min-height:320px;aspect-ratio:16/10}
.visual img.shot{width:100%;height:100%;object-fit:cover;display:block}
.visual img.mark{width:42%;max-width:260px;filter:drop-shadow(0 0 40px rgba(227,38,54,.45))}
.tag{position:absolute}
.figure{position:relative}
.note{position:absolute;left:14px;bottom:12px;font-size:12px;color:#fff;background:rgba(0,0,0,.62);padding:3px 9px;border-radius:99px}
.cap{margin:0 auto 28px;max-width:1100px;padding:14px 20px;border:1px solid var(--line);border-radius:16px;background:var(--glass);backdrop-filter:blur(14px);color:#e9e9e9;font-size:16px;min-height:4.6em}
.cap small{display:block;color:var(--org);letter-spacing:.14em;font-size:11px;margin-bottom:2px}
footer{display:flex;gap:12px;align-items:center;justify-content:center;padding:16px 32px 26px;flex-wrap:wrap}
button{font:inherit;color:var(--fg);background:var(--glass);border:1px solid var(--line);border-radius:99px;padding:10px 20px;min-height:44px;cursor:pointer}
button:hover{border-color:var(--red)}button.pri{background:var(--red);border-color:var(--red);font-weight:600}button.pri:hover{background:var(--red2)}
button[disabled]{opacity:.4;cursor:default}:focus-visible{outline:2px solid var(--org);outline-offset:2px}
.dots{display:flex;gap:7px}.dots span{width:9px;height:9px;border-radius:50%;background:#333}.dots span.on{background:var(--red);width:26px;border-radius:99px}
@media(max-width:900px){main{grid-template-columns:1fr}}
@media(prefers-reduced-motion:no-preference){.slide{animation:in .35s ease both}@keyframes in{from{opacity:0;transform:translateY(8px)}}}
</style></head><body>
<header><img src="emblem.svg" alt=""><b>NIGHTMARE <i>OS</i></b><span class="who">Tour com o Night</span></header>
<main id="stage" aria-live="polite"></main>
<div style="padding:0 32px"><p class="cap" id="cap"></p></div>
<footer><button id="prev">Voltar</button><div class="dots" id="dots" aria-hidden="true"></div><button id="speak" aria-pressed="false">Ler em voz alta</button><button class="pri" id="next">Avançar</button></footer>
<script>
const SLIDES=__DATA__;let i=0,speak=false;
const $=s=>document.querySelector(s);
function el(t,c,x){const n=document.createElement(t);if(c)n.className=c;if(x!=null)n.textContent=x;return n}
function render(){const s=SLIDES[i],st=$("#stage");st.replaceChildren();
 const left=el("section","slide");left.append(el("p","kicker",s.kicker),el("h1","",s.title));const ul=el("ul");s.bullets.forEach(b=>ul.append(el("li","",b)));left.append(ul);
 const fig=el("div","figure"),v=el("div","visual");
 if(s.image){const im=el("img","shot");im.src=s.image;im.alt="Ilustração: "+s.title;v.append(im);fig.append(v);fig.append(el("span","note",s.image.startsWith("menu")?"Ilustração (mockup), não é captura do desktop real":"Captura da loja renderizada em teste"))}
 else{const im=el("img","mark");im.src="emblem.svg";im.alt="";v.append(im);fig.append(v)}
 st.append(left,fig);
 $("#cap").replaceChildren(el("small","","NIGHT"),document.createTextNode(s.text));
 $("#prev").disabled=i===0;$("#next").textContent=i===SLIDES.length-1?"Concluir":"Avançar";
 $("#dots").replaceChildren(...SLIDES.map((_,k)=>el("span",k===i?"on":"")));
 if(speak&&window.speechSynthesis){speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(s.text);u.lang="pt-BR";const v2=speechSynthesis.getVoices().find(x=>x.lang&&x.lang.toLowerCase().startsWith("pt"));if(v2)u.voice=v2;speechSynthesis.speak(u)}}
function go(d){if(d>0&&i===SLIDES.length-1){window.close();$("#cap").textContent="Tour concluído. Pode fechar esta janela.";return}i=Math.max(0,Math.min(SLIDES.length-1,i+d));render()}
$("#prev").onclick=()=>go(-1);$("#next").onclick=()=>go(1);
$("#speak").onclick=()=>{if(!window.speechSynthesis||!speechSynthesis.getVoices().some(v=>v.lang&&v.lang.toLowerCase().startsWith("pt"))){$("#speak").textContent="Sem voz em português neste navegador";$("#speak").disabled=true;return}speak=!speak;$("#speak").setAttribute("aria-pressed",speak);$("#speak").textContent=speak?"Voz ligada":"Ler em voz alta";if(speak)render();else speechSynthesis.cancel()};
document.addEventListener("keydown",e=>{if(e.key==="ArrowRight")go(1);if(e.key==="ArrowLeft")go(-1)});
render();
</script></body></html>
"""


def build() -> str:
    data = json.load(SRC.open(encoding="utf-8"))["slides"]
    slim = [{k: s.get(k) for k in ("id", "title", "kicker", "bullets", "text", "image") if s.get(k)} for s in data]
    payload = json.dumps(slim, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", payload)


def main(argv: list[str]) -> int:
    html = build()
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != html:
            print("tour page is stale: run python3 scripts/gen_tour.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(html)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
