import json,re,html,math
s=open('corpus.js').read(); d=json.loads(s[len('window.CORPUS='):s.rstrip().rfind(';')])
ANA=re.compile(r'^(Por eso|Eso|Esa|Ese|Esos|Esas|Esto|Esta|Este|Así|Además|También|Pero|Sin embargo|Aun así|De ahí|Por tanto|Es decir|En cambio|Ello|Ellos|Ellas|Ella|Él|Lo |La diferencia|Y |O |Ni |Con todo|Por su parte|A cambio|Dicho|Al día siguiente|Sobre todo|En otras|Todo ello)')
GOOD=re.compile(r'^(Un ejemplo|En \d{4}|El \d+ de|Desde |La segunda|El segundo|La tercera|El tercero|La otra|El otro|Otra|Otro|Por otro lado|Para |Cuando |Hay |Si |En la práctica|En Europa|En Estados Unidos|En China|Las |Los )')
plan=[]
for c in d['chapters']:
    n=int(c['num']); txt=html.unescape(re.sub('<[^>]+>','',c['html']))
    for m in re.finditer(r'<p>(.*?)</p>',c['html'],re.S):
        raw=m.group(1); t=html.unescape(re.sub('<[^>]+>','',raw)).strip()
        W=len(t.split())
        if W<120: continue
        # candidate boundaries
        cands=[]
        for b in re.finditer(r'(?<=[.!?»)])\s+(?=[A-ZÁÉÍÓÚÑ¿«])',t):
            pre=t[:b.start()]; nxt=t[b.end():]
            lastw=pre.split()[-1]
            if re.search(r'\d\.$',lastw) or re.search(r'^(EE\.|UU\.|etc\.|[A-Z]\.)$',lastw) : continue
            if re.search(r'cap[ií]tulos? \d+\.$',pre[-15:]) : continue
            if not re.search(r'[.!?]»?\)?$',pre): continue
            pos=len(pre.split())
            if pos<40 or W-pos<40: continue
            win=' '.join(pre.split()[-3:])+' '+' '.join(nxt.split()[:3])
            if txt.count(win)!=1: continue
            # window must be tag-free in raw html
            rw=html.escape(win,quote=False)
            if raw.count(rw)!=1 and raw.replace('&nbsp;',' ').count(rw)!=1: continue
            if re.search(r'cap[ií]tulo',win): continue
            cands.append((pos,win,nxt[:40]))
        if not cands: plan.append((n,W,t[:60],None)); continue
        k=min(3,max(2,math.ceil(W/110)))
        chosen=[]
        for j in range(1,k):
            ideal=W*j/k
            best=min(cands,key=lambda x:abs(x[0]-ideal)+(30 if ANA.match(x[2]) else 0)-(8 if GOOD.match(x[2]) else 0))
            if best not in chosen and all(abs(best[0]-c2[0])>=40 for c2 in chosen): chosen.append(best)
        chosen.sort()
        parts=[]; prev=0
        for c2 in chosen: parts.append(c2[0]-prev); prev=c2[0]
        parts.append(W-prev)
        plan.append((n,W,t[:60],[(c2[1],c2[2]) for c2 in chosen],parts))
json.dump(plan,open('splitplan.json','w'),ensure_ascii=False,indent=0)
bad=[p for p in plan if p[3] is None]
print(len(plan),'sin candidato:',len(bad))
for p in plan:
    if p[3] is None: print('  NO',p[0],p[1],p[2])
for p in plan:
    if p[3]: print(p[0],p[1],p[4],' || '.join(x[1] for x in p[3]))
