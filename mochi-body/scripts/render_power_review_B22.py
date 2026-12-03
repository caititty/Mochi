#!/usr/bin/env python3
"""Render pin-network review sheets and recorded reference-model trace."""
from pathlib import Path
import json
import csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]


def table(ax, rows, columns, widths):
    ax.axis('off')
    tab=ax.table(cellText=rows,colLabels=columns,colWidths=widths,cellLoc='left',loc='center')
    tab.auto_set_font_size(False);tab.set_fontsize(8.5);tab.scale(1,1.5)
    for (r,_),cell in tab.get_celld().items():
        cell.set_edgecolor('#dddcd3');cell.set_linewidth(.5)
        cell.set_facecolor('#dfe8df' if r==0 else '#fbfaf6')
    return tab


def pins(ax,c):
    rows=[[p,c.get('pin_names',{}).get(p,'terminal'),net or 'NC (intentional)'] for p,net in c['pins'].items()]
    table(ax,rows,['Pin','Signal','Connected net'],[.10,.27,.63])
    ax.set_title(c['ref']+'  '+c['part'],fontsize=12,pad=12,loc='left')


def main():
    data=json.loads((ROOT/'electronics/power_network_B22.json').read_text());parts={x['ref']:x for x in data['components']}
    out=ROOT/'output/electronics';out.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'figure.facecolor':'#faf8f2','axes.facecolor':'#faf8f2'})
    fig,axes=plt.subplots(1,2,figsize=(14,10),layout='constrained')
    pins(axes[0],parts['U1'])
    refs=['R1','R2','R3','L1','C1','C2','C3','C4','C5','C6','C7']
    rows=[]
    for ref in refs:
        c=parts[ref]
        if 'value_ohm' in c:value=f'{c["value_ohm"]:g} ohm'
        elif 'value_H' in c:value=f'{c["value_H"]*1e6:g} uH'
        else:value=f'{c["value_F"]*1e6:g} uF / {c["voltage_rating_V"]:g} V'
        rows.append([ref,value,' / '.join(c['pins'].values())])
    table(axes[1],rows,['Ref','Candidate value','Net pair'],[.10,.28,.62])
    axes[1].set_title('Charger support network',loc='left',pad=12)
    fig.suptitle('Mochi Body B2.2 | Charger pin-network review | INCOMPLETE / NOT ERC',fontsize=16)
    fig.supxlabel('Pins follow archived B209. Passive MPN, ratings/DC-bias, layout, NTC return and isolated I2C remain open.',fontsize=10)
    for ext in ['png','svg']:fig.savefig(out/f'B22_charger_pins.{ext}',dpi=160)
    plt.close(fig)
    for title,refs,name in [
            ('USB source detection, OVP and current limit',['U2','U3','U5','U6'],'input'),
            ('Run undervoltage, thermal trips and local arming',['U4','U7','U8','U10'],'safety')]:
        fig,axes=plt.subplots(2,2,figsize=(14,10),layout='constrained')
        for ax,ref in zip(axes.flat,refs):pins(ax,parts[ref])
        fig.suptitle('Mochi Body B2.2 | '+title,fontsize=16)
        fig.supxlabel('PIN-NETWORK DRAFT: permission logic, ESD, harness fault detection and PCB are incomplete. All enables default OFF.',fontsize=10)
        for ext in ['png','svg']:fig.savefig(out/f'B22_{name}_pins.{ext}',dpi=160)
        plt.close(fig)
    rows=list(csv.DictReader((ROOT/'reports/b22/power_model_trace.csv').open()))
    t=[int(r['time_ms'])/1000 for r in rows]
    fig,axes=plt.subplots(2,1,figsize=(12,6),sharex=True,layout='constrained')
    for ax,names in zip(axes,[['local_switch','usb_present','core_ok','samples_valid'],['main','charger','actuator']]):
        for index,name in enumerate(names):
            y=[int(r[name])*.6+index for r in rows]
            ax.step(t,y,where='post',lw=2,label=name)
        ax.set_yticks([i+.3 for i in range(len(names))],names)
        ax.grid(axis='x',color='#ddddda');ax.set_ylim(-.2,len(names))
        for spine in ['top','right','left']:ax.spines[spine].set_visible(False)
        ax.axvspan(1,1.5,color='#e6b4a0',alpha=.3)
    axes[0].set_title('Inputs: core fault at 1.0-1.5s; lost local samples at 2.9-3.2s',loc='left')
    axes[1].set_title('Power permissions: fault recovery alone does not resume an actuator or charging',loc='left')
    axes[1].set_xlabel('Reference model time (seconds)')
    fig.suptitle('Synthetic reviewed fixtures / behavioral trace, NOT a measured waveform or analog simulation',fontsize=13)
    fig.savefig(out/'B22_power_model_trace.png',dpi=180);fig.savefig(out/'B22_power_model_trace.svg');plt.close(fig)
    print('3 pin review sheets and 1 model trace rendered (PNG/SVG).')


if __name__=='__main__':main()
