#!/usr/bin/env python3
"""Plot actual calculated loop ranges with their conditional scope."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
def main():
    data=json.loads((ROOT/'reports/b23b/continuity_checks.json').read_text())
    names=['normal_on','normal_off','pack_normal','core_normal','switch_signal_open','switch_return_open','switch_short_ground','switch_short_supply','pack_supply_open','core_return_open']
    labels=['Switch ON','Switch OFF','Pack loop healthy','Core loop healthy','Switch signal open','Switch return open','Switch short to GND','Switch short to supply','Pack module supply open*','Core module return open*']
    fig,ax=plt.subplots(figsize=(10.5,7.2))
    fig.subplots_adjust(left=.30,right=.98,top=.91,bottom=.24)
    ax.set_facecolor('#faf9f4');fig.set_facecolor('#faf9f4')
    ax.axvspan(.22,.67,color='#d8ebe2',alpha=.8,label='Conservative study acceptance interior')
    ax.axvline(.4167,color='#9580b5',linestyle='--',linewidth=1,label='Nominal switch decode threshold')
    for i,(name,label) in enumerate(zip(names,labels)):
        r=data['ranges'][name];a,b=r['ratio_min'],r['ratio_max'];color='#286c5c' if i<4 else '#b25335'
        ax.plot([a,b],[i,i],color=color,linewidth=5,solid_capstyle='round');ax.scatter([(a+b)/2],[i],color=color,s=18,zorder=4)
    ax.set_yticks(range(len(names)),labels);ax.invert_yaxis();ax.set_xlim(-.05,1.08)
    ax.set_xlabel('Calculated receiver voltage / battery voltage')
    ax.grid(axis='x',alpha=.2);ax.spines[['top','right','left']].set_visible(False)
    ax.set_title('B2.3b supervised-loop sensitivity ranges',loc='left',fontsize=15,pad=16)
    fig.legend(*ax.get_legend_handles_labels(),loc='lower center',bbox_to_anchor=(.64,.105),fontsize=8,frameon=False)
    fig.text(.5,.035,'Reduced DC model only. *Power-loss cases assume fail-off and no alternate return.\nNo SPICE, hardware, low-voltage interface or safety qualification.',ha='center',fontsize=9,color='#80503c')
    out=ROOT/'output/electronics/B23b';out.mkdir(exist_ok=True)
    for suffix in ['png','svg']:fig.savefig(out/('loop_ranges.'+suffix),dpi=180,bbox_inches='tight')
    plt.close(fig);print('Calculated loop-range PNG/SVG rendered.')
if __name__=='__main__':main()
