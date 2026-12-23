"""PDF report of a Theory of Edge Studio vs MetaTrader gap run (folders made by gap_run.py + gap_compare.py).

  <venv>/bin/python gap_report.py <run dir> <out.pdf> --title "..." \
      --group "Label=mt5/run1" [--group ...] --examples mt5/S12-EURUSD-Orb,... \
      [--ticks report/ticks.json] [--pages report/pages.json] [--img report/img] [--min-quality 95]

Pages, in order:
  1. title and the extra pages' first entry (the summary)
  2. per group: subjects at >= min quality, the Studio's net, MetaTrader's net, ratio and the gap's parts (summary.json)
  3. the extra pages (findings, our settings vs the Studio's, open questions): JSON list of {"title", "lines"}
  4. real ticks behind a finding (ticks.json: {"key": {"what", "level", "ticks": [[time, bid, ask], ...]}}), drawn
  5. per example: proof of equal settings (MetaTrader report header vs the Studio's results file), the tester's own
     balance picture (<img>/<group>_<id>.png when fetched), both curves drawn from each side's own trade list, per year
  6. every subject, one line each
Needs matplotlib and reportlab: install them in a venv (python3 -m venv <venv>; <venv>/bin/pip install matplotlib reportlab),
never into the system python. The Studio's window cannot be screenshotted on a locked screen: its side is drawn from
its own results file."""
import argparse, csv, datetime as dt, glob, json, os, sys
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt5_report  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('run'); ap.add_argument('out'); ap.add_argument('--title', required=True)
ap.add_argument('--group', action='append', default=[]); ap.add_argument('--examples', default='')
ap.add_argument('--ticks'); ap.add_argument('--pages'); ap.add_argument('--img'); ap.add_argument('--min-quality', type=float, default=95)
a = ap.parse_args()
os.chdir(a.run)
ST = getSampleStyleSheet(); H1, H2, P = ST['Title'], ST['Heading2'], ST['BodyText']
SM = ST['BodyText'].clone('sm', fontSize=8, leading=10)
CH = os.path.join('report', 'charts'); os.makedirs(CH, exist_ok=True)


def tbl(rows, widths=None, size=7.5):
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([('FONT', (0, 0), (-1, -1), 'Helvetica', size), ('FONT', (0, 0), (-1, 0), 'Helvetica-Bold', size),
                           ('GRID', (0, 0), (-1, -1), 0.25, colors.grey), ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8e8e8')),
                           ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    return t


def quality(x):
    try: return float(str(x.get('quality') or '0').split('%')[0])
    except ValueError: return 0.0


def esc(s): return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


story = [Paragraph(esc(a.title), H1), Paragraph(dt.datetime.now().strftime('Made %d %b %Y %H:%M'), SM), Spacer(1, 6)]
pages = json.load(open(a.pages)) if a.pages else []
if pages:
    story += [Paragraph(esc(pages[0]['title']), H2)] + [Paragraph(l, P) for l in pages[0]['lines']]

# 2. groups
rows = [['Group', 'subjects', 'at >= %g %%' % a.min_quality, 'Studio net', 'MT5 net', 'MT5 / Studio', 'charge back', 'price same exits',
         'exit events', 'conversion', 'commission']]
allsub = []
for g in a.group:
    label, path = g.split('=', 1)
    sj = path if path.endswith('.json') else os.path.join(path, 'summary.json')
    S = json.load(open(sj))
    ok = [x for x in S if quality(x) >= a.min_quality]
    for x in S: allsub.append((label, x))
    sn = sum(x['totals']['S_net_window'] for x in ok); mn = sum(x['totals']['M_net'] for x in ok)
    pp = {k: sum(x['L1']['parts'].get(k, 0) for x in ok) for k in ('studio_charge_back', 'price_same_exits', 'exit_events', 'conversion', 'commission')}
    rows.append([label, len(S), len(ok), f'{sn:,.0f}', f'{mn:,.0f}', f'{mn / sn:.2f}' if sn else '-'] + [f'{pp[k]:,.0f}' for k in pp])
story += [PageBreak(), Paragraph('What was measured', H2),
          Paragraph('One line per batch. Only tests whose MetaTrader report reads real ticks at a History Quality of at least '
                    f'{a.min_quality:g} % count. Money in USD at 1 lot per trade, Studio window = MetaTrader window. The parts add up '
                    'to MT5 minus Studio on the matched trades: the Studio\'s own cost charge given back, the price MetaTrader '
                    'actually got on exits at the same moment, trades that left at another time, profit conversion, commission.', SM),
          Spacer(1, 4), tbl(rows)]

# 3. extra pages
for pg in pages[1:]:
    story += [PageBreak() if pg.get('break') else Spacer(1, 8), Paragraph(esc(pg['title']), H2)]
    story += [Paragraph(l, P) for l in pg['lines']]

# 4. ticks
if a.ticks:
    T = json.load(open(a.ticks))
    story += [PageBreak(), Paragraph('Real ticks behind the findings', H2)]
    for k, v in T.items():
        ts = [x[0] for x in v['ticks']]; bid = [x[1] for x in v['ticks']]; ask = [x[2] for x in v['ticks']]
        fig, ax = plt.subplots(figsize=(10, 3.2))
        ax.step(range(len(ts)), bid, where='post', label='bid', color='#1f4e9c'); ax.step(range(len(ts)), ask, where='post', label='ask', color='#c0392b')
        if v.get('level'): ax.axhline(v['level'], color='black', ls='--', lw=1, label=f"level {v['level']}")
        ax.ticklabel_format(axis='y', useOffset=False); ax.set_xticks(range(len(ts))); ax.set_xticklabels(ts, rotation=60, fontsize=7); ax.legend(fontsize=8); ax.grid(alpha=.3)
        ax.set_title(v['what'], fontsize=9); fig.tight_layout(); f = os.path.join(CH, f'ticks-{k}.png'); fig.savefig(f, dpi=130); plt.close(fig)
        story += [Image(f, width=25 * cm, height=8 * cm),
                  tbl([['server time', 'bid', 'ask']] + [[x[0], f'{x[1]:.5f}', f'{x[2]:.5f}'] for x in v['ticks']], size=7), Spacer(1, 6)]
        if v.get('note'): story.append(Paragraph(esc(v['note']), SM))


# 5. examples
def studio_daily(tj):
    res = json.load(open(tj['results_file']))
    st = next(s for s in res['strategies'] if s['code'] == tj['code'])
    lot = float(tj['lot']); f0 = dt.date.fromisoformat(tj['from'])
    dates = [dt.date.fromisoformat(x) for x in res['dates']]
    cum = [sum(st[k][i] for k in ('cumIs', 'cumOos', 'cumUnseen') if k in st) for i in range(len(dates))]
    out, base = [], None
    for d, c in zip(dates, cum):
        if d < f0: continue
        if base is None: base = c
        out.append((d, (c - base) * lot))
    return res, out


def mt5_daily(d):
    rows = list(csv.DictReader((l for l in open(os.path.join(d, 'fills.csv')) if not l.startswith('#')), delimiter=';'))
    acc, out = 0.0, []
    for f in sorted(rows, key=lambda f: f['exit_time']):
        acc += float(f['net']); out.append((dt.datetime.fromisoformat(f['exit_time']).date(), acc))
    return out


for d in [x for x in a.examples.split(',') if x]:
    tj = json.load(open(os.path.join(d, 'test.json'))); g = json.load(open(os.path.join(d, 'gap.json')))
    rep = mt5_report.parse(next(os.path.join(d, f) for f in ('report.htm', 'report.xml', 'report.xlsx') if os.path.exists(os.path.join(d, f)))); res, sd = studio_daily(tj); md = mt5_daily(d)
    s = rep['settings']; r = rep['results']
    proof = [['', 'Theory of Edge Studio (results file)', 'MetaTrader 5 (tester report)'],
             ['Strategy', Paragraph(esc(tj['code']), SM), Paragraph(esc(s.get('Inputs', '')), SM)],
             ['Symbol, data', Paragraph(esc(f"{res['instrument']}, {res['file'].replace(chr(92), '/').split('/')[-1]} (the broker's M1 bars, the Studio's export expert)"), SM), f"{s.get('Symbol')}, {s.get('Company')}"],
             ['Window', f"{tj['from']} .. {tj['to']} (Studio data {res['first']} .. {res['last']})", s.get('Period', '')],
             ['Model', 'M1 bars (bid), one spread for all bars', r.get('History Quality', '')],
             ['Costs', f"spread {res['spread'] / res['tick']:.0f} points, slippage {res['slipTicks']} tick/side, commission {res['commission']}",
              'broker\'s own spread per tick, commission/swap of the server'],
             ['Size, account', f"{tj['lot']} lot, pointValue {res['pointValue']}", f"FixedLot 1, {s.get('Initial Deposit')} {s.get('Currency')}, {s.get('Leverage')}"],
             ['Trades, net', f"{g['totals']['S_n']}, {g['totals']['S_net_window']:,.0f}", f"{r.get('Total Trades')}, {r.get('Total Net Profit')}"]]
    fig, ax = plt.subplots(figsize=(10, 3.1))
    ax.plot([x[0] for x in sd], [x[1] for x in sd], label='Studio (its own per-day curve)', color='#1f4e9c')
    ax.plot([x[0] for x in md], [x[1] for x in md], label='MetaTrader (its own deals)', color='#c0392b')
    ax.legend(fontsize=8); ax.grid(alpha=.3); ax.set_ylabel('USD, 1 lot'); ax.set_title(f"{tj['id']} on {tj['tester']}", fontsize=9)
    fig.tight_layout(); f = os.path.join(CH, tj['id'] + '-' + os.path.basename(os.path.dirname(d.rstrip('/'))) + '.png'); fig.savefig(f, dpi=130); plt.close(fig)
    yrs = [['Year', 'Studio trades', 'Studio net', 'MT5 trades', 'MT5 net']] + [[y, v.get('S_n', 0), f"{v.get('S_net_window', v.get('S_net', 0)):,.0f}", v.get('M_n', 0), f"{v.get('M_net', 0):,.0f}"] for y, v in g['years'].items()]
    story += [PageBreak(), Paragraph(f"Example {esc(tj['id'])}: {esc(tj['describe'])}", H2), Paragraph('Proof of equal settings', ST['Heading3']),
              tbl(proof, widths=[3 * cm, 11.5 * cm, 11.5 * cm]), Spacer(1, 4), Image(f, width=19 * cm, height=5.6 * cm)]
    tag = d.replace('mt5/', '').rstrip('/').replace('/', '_')
    pic = os.path.join(a.img or '', tag + '.png')
    if a.img and os.path.exists(pic):
        story += [Paragraph("MetaTrader's own balance picture from the same test (tester report):", SM), Image(pic, width=19 * cm, height=4.4 * cm)]
    story += [tbl(yrs)]

# 6. all subjects
rows = [['Group', 'Subject', 'tester', 'quality', 'Studio n', 'MT5 n', 'Studio net', 'MT5 net', 'ratio', 'exits differ', 'engine only']]
for label, x in allsub:
    T = x['totals']; sn = T['S_net_window']
    rows.append([label, x['id'], x['tester'], (x.get('quality') or '-').replace(' real ticks', ''), T['C_n'], T['M_n'], f'{sn:,.0f}', f"{T['M_net']:,.0f}",
                 f"{T['M_net'] / sn:.2f}" if sn else '-', x['L3']['exits_differ'], x['L3']['core_only']])
story += [PageBreak(), Paragraph('Every subject', H2), Paragraph('"engine only": trades the Studio/EA engine took that MetaTrader never filled '
                                                                   '(limit orders, finding 2). Lines under the quality floor are listed and not counted.', SM), tbl(rows, size=6.5)]
SimpleDocTemplate(a.out, pagesize=landscape(A4), leftMargin=1.2 * cm, rightMargin=1.2 * cm, topMargin=1 * cm, bottomMargin=1 * cm).build(story)
print('wrote', a.out)
