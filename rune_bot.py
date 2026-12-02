# -*- coding: utf-8 -*-
"""SIGNIEL 룬 시세 봇 - 상점알리미 시세를 복사(Ctrl+C)하면 자동으로 분석합니다."""
import re, json, os, sys, threading, urllib.request
from datetime import datetime, timezone, timedelta
import tkinter as tk

SELL_GAP = 10        # 최고가 -10 이내 = 지금 팔기
URGENT_GAP = 20      # 최고가 -20 이내 = 급할 때만 (돈 부족 · 유통기한 임박)
UPDATE_EVERY = 3     # 시세 갱신 간격(시간)
KEEP = 30
KST = timezone(timedelta(hours=9))
BASE = os.path.dirname(os.path.abspath(sys.argv[0]))
CFG, HIST = os.path.join(BASE, 'rune_bot_config.json'), os.path.join(BASE, 'rune_bot_history.json')

LABEL = {'sell': ('지금 팔기', '#ff7a45'), 'urgent': ('급할 때만', '#e8678a'), 'hold': ('보관', '#9a93b5')}
EMOJI = {'sell': '🔥', 'urgent': '🚨', 'hold': '📦'}
PAT = re.compile(r'\[\s*([^\s\]\d]+?)\s*룬?\s*(\d+)\s*~\s*(\d+)\s*\][\s\S]*?\|\s*(\d+)\s*(?:→|➔|➜|➡️?|⇒|->)\s*(\d+)')


# ---------- 로직 ----------
def parse(text):
    t = text.replace(',', '')
    return [dict(name=re.sub(r'룬$', '', m[0]) + '룬', min=int(m[1]), max=int(m[2]), prev=int(m[3]), cur=int(m[4]))
            for m in PAT.findall(t)]

def level(gap):
    return 'sell' if gap <= SELL_GAP else 'urgent' if gap <= URGENT_GAP else 'hold'

def load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def save(path, data):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass

def next_update():
    now = datetime.now(KST)
    nh = (now.hour // UPDATE_EVERY + 1) * UPDATE_EVERY
    left = (nh - now.hour) * 60 - now.minute
    return nh % 24, left

def analyze(items):
    now = datetime.now(KST)
    slot = f'{now:%Y-%m-%d}-{now.hour // UPDATE_EVERY * UPDATE_EVERY}'  # 같은 갱신 회차는 한 번만 기록
    hist = load(HIST, {})
    out = []
    for it in items:
        h = [x for x in hist.get(it['name'], []) if x['slot'] != slot]
        peak = max([it['cur']] + [x['cur'] for x in h])
        h.append(dict(slot=slot, cur=it['cur']))
        hist[it['name']] = h[-KEEP:]
        gap = it['max'] - it['cur']
        out.append(dict(it, gap=gap, level=level(gap), peak=peak))
    save(HIST, hist)
    return sorted(out, key=lambda r: r['gap'])

def gap_text(g):
    return 'MAX' if g <= 0 else f'-{g}'

def send_discord(url, results, nh):
    line = lambda r: f"> **{r['name']}**  {r['cur']}  ·  **{gap_text(r['gap'])}**"
    parts = []
    sell = [r for r in results if r['level'] == 'sell']
    urgent = [r for r in results if r['level'] == 'urgent']
    hold = [r for r in results if r['level'] == 'hold']
    parts.append('### 🔥 지금 팔기\n' + '\n'.join(map(line, sell)) if sell else '### 지금 팔 룬이 없어요')
    if urgent: parts.append('### 🚨 급할 때만\n' + '\n'.join(map(line, urgent)))
    if hold: parts.append('### 📦 보관\n' + '\n'.join(map(line, hold)))
    body = {'embeds': [{'title': '🧪 룬 시세', 'description': '\n\n'.join(parts),
                        'color': 0xff7a45 if sell else 0xe8678a if urgent else 0x7d7699,
                        'footer': {'text': f'급할 때만 = 돈 부족 · 유통기한 임박 (최고가 -{URGENT_GAP} 이내) · 다음 갱신 {nh}시'}}]}
    req = urllib.request.Request(url, json.dumps(body).encode('utf-8'),
                                 {'Content-Type': 'application/json', 'User-Agent': 'RuneBot/1.0'})
    urllib.request.urlopen(req, timeout=10).read()


# ---------- 화면 ----------
BG, PANEL, GOLD, TX, SUB = '#0d0916', '#1a1330', '#f2cf7a', '#f4eefc', '#9d92bd'

class App:
    def __init__(self, root):
        self.root, self.last, self.msg = root, '', ''
        cfg = load(CFG, {})
        root.title('SIGNIEL 룬 시세'); root.configure(bg=BG); root.geometry('460x680'); root.minsize(420, 500)
        tk.Label(root, text='SIGNIEL', bg=BG, fg='#b8862e', font=('Malgun Gothic', 10, 'bold')).pack(pady=(12, 0))
        tk.Label(root, text='✦ 연금술사 룬 시세 ✦', bg=BG, fg=GOLD, font=('Malgun Gothic', 18, 'bold')).pack()
        self.next_lb = tk.Label(root, bg=BG, fg=SUB, font=('Malgun Gothic', 10)); self.next_lb.pack(pady=(2, 8))

        box = tk.Frame(root, bg=PANEL, padx=10, pady=8); box.pack(fill='x', padx=14)
        tk.Label(box, text='디스코드 웹후크 주소', bg=PANEL, fg=SUB, font=('Malgun Gothic', 9)).pack(anchor='w')
        self.url = tk.Entry(box, bg='#0d0916', fg=TX, insertbackground=TX, relief='flat', font=('Consolas', 10))
        self.url.insert(0, cfg.get('webhook', '')); self.url.pack(fill='x', ipady=4, pady=(2, 6))
        row = tk.Frame(box, bg=PANEL); row.pack(fill='x')
        self.send = tk.BooleanVar(value=cfg.get('send', True)); self.top = tk.BooleanVar(value=cfg.get('top', False))
        for txt, var, cmd in (('디스코드로 보내기', self.send, None), ('항상 위', self.top, self.set_top)):
            tk.Checkbutton(row, text=txt, variable=var, command=cmd, bg=PANEL, fg=TX, selectcolor=BG,
                           activebackground=PANEL, activeforeground=TX, font=('Malgun Gothic', 9)).pack(side='left', padx=(0, 10))
        tk.Button(row, text='지금 클립보드 분석', command=lambda: self.run(self.clip(), force=True), bg=GOLD, fg='#2a1d05',
                  relief='flat', font=('Malgun Gothic', 9, 'bold')).pack(side='right')

        self.status = tk.Label(root, text='클립보드 감시 중 — 상점알리미 시세를 복사(Ctrl+C)하세요', bg=BG, fg=SUB,
                               font=('Malgun Gothic', 9)); self.status.pack(pady=6)
        self.out = tk.Frame(root, bg=BG); self.out.pack(fill='both', expand=True, padx=14, pady=(0, 12))
        self.set_top(); self.last = self.clip()      # 켤 때 이미 복사돼 있던 내용은 무시
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.tick(); self.poll()

    def clip(self):
        try: return self.root.clipboard_get()
        except tk.TclError: return ''

    def set_top(self): self.root.attributes('-topmost', self.top.get())

    def poll(self):
        txt = self.clip()
        if txt and txt != self.last:
            self.last = txt
            self.run(txt)
        self.root.after(800, self.poll)

    def tick(self):
        nh, left = next_update()
        self.next_lb.config(text=f'다음 시세 갱신 {nh}시 · {left // 60}시간 {left % 60}분 후')
        if self.msg: self.status.config(text=self.msg); self.msg = ''
        self.root.after(1000, self.tick)

    def run(self, txt, force=False):
        items = parse(txt or '')
        if not items:
            if force: self.status.config(text='클립보드에서 시세를 못 찾았어요')
            return
        results = analyze(items)
        self.render(results)
        if any(r['level'] == 'sell' for r in results):
            self.root.bell()
        self.status.config(text=f'{datetime.now(KST):%H:%M} 분석 완료')
        url = self.url.get().strip()
        if self.send.get() and url.startswith('http'):
            nh = next_update()[0]
            def job():
                try: send_discord(url, results, nh); self.msg = '디스코드로 보냈어요'
                except Exception as e: self.msg = f'디스코드 전송 실패: {e}'
            threading.Thread(target=job, daemon=True).start()

    def render(self, results):
        for w in self.out.winfo_children(): w.destroy()
        sm = tk.Frame(self.out, bg=PANEL, padx=12, pady=8); sm.pack(fill='x')
        tk.Label(sm, text='오늘의 추천', bg=PANEL, fg=GOLD, font=('Malgun Gothic', 11, 'bold')).pack(anchor='w')
        for lv in ('sell', 'urgent', 'hold'):
            names = ', '.join(r['name'] for r in results if r['level'] == lv) or '없음'
            tk.Label(sm, text=f'{LABEL[lv][0]}  :  {names}', bg=PANEL, fg=LABEL[lv][1], anchor='w',
                     font=('Malgun Gothic', 11, 'bold')).pack(fill='x', pady=1)
        for r in results:
            col = LABEL[r['level']][1]
            card = tk.Frame(self.out, bg='#1c1530'); card.pack(fill='x', pady=(8, 0))
            tk.Frame(card, bg=col, width=6).pack(side='left', fill='y')
            mid = tk.Frame(card, bg='#1c1530', padx=12, pady=8); mid.pack(side='left', fill='x', expand=True)
            tk.Label(mid, text=r['name'], bg='#1c1530', fg=TX, font=('Malgun Gothic', 14, 'bold')).pack(anchor='w')
            tk.Label(mid, text=f"현재 {r['cur']} · 최고 {r['max']} · 기록 최고 {r['peak']}", bg='#1c1530', fg=SUB,
                     font=('Malgun Gothic', 9)).pack(anchor='w')
            tk.Label(mid, text=LABEL[r['level']][0], bg='#1c1530', fg=col, font=('Malgun Gothic', 10, 'bold')).pack(anchor='w')
            right = tk.Frame(card, bg='#1c1530', padx=14); right.pack(side='right')
            tk.Label(right, text='최고가까지', bg='#1c1530', fg=SUB, font=('Malgun Gothic', 8)).pack()
            tk.Label(right, text=gap_text(r['gap']), bg='#1c1530', fg=col, font=('Malgun Gothic', 26, 'bold')).pack()

    def close(self):
        save(CFG, {'webhook': self.url.get().strip(), 'send': self.send.get(), 'top': self.top.get()})
        self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    App(root)
    root.mainloop()
