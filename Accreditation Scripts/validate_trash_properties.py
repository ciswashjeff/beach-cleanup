"""Compare the actual trashInfo generator with published material/litter benchmarks.
Run: python validate_trash_properties.py [--no-show] [--samples 1000]
Requires matplotlib and trashInfo.py in the same folder. No model parameters changed.
Mass is stored in kg by trashInfo; volume is solid material cm^3, not bottle capacity.
"""
import argparse
import csv
import math
import random
from pathlib import Path
from statistics import mean, median
import matplotlib.pyplot as plt
import trashInfo

# Independent literature benchmarks (not copied from generator settings).
# OECD 2019: nominal PP and PET densities; Barcelona study: PE 0.955, PET 1.4.
# Packaging Glasses (2026), table of packaging glass families: soda-lime 2.48–2.55.
DENSITY_REFERENCE = {'Plastic': (0.90, 1.40), 'Glass': (2.48, 2.55)}
SOURCES = {
    'Plastic density (OECD)': 'https://www.oecd.org/content/dam/oecd/en/publications/reports/2019/05/complementing-document-to-the-emission-scenario-document-on-plastic-additives-during-the-use-of-end-products_9c37ea71/1f74e9e4-en.pdf',
    'Representative plastic items (Barcelona, Table 1)': 'https://www.frontiersin.org/journals/marine-science/articles/10.3389/fmars.2024.1534678/full',
    'Packaging glass density (2026)': 'https://www.mdpi.com/1996-1944/19/3/506',
    'Measured Scottish beach litter (2021)': 'https://www.frontiersin.org/journals/marine-science/articles/10.3389/fmars.2021.702570/full',
    'American Rivers average item weights (2019)': 'https://www.americanrivers.org/wp-content/uploads/2019/06/Average-Weight-Factsheet_Updated_6.24.2019.pdf',
}
# Mass, material volume, density. Barcelona values are representative estimates.
# Glass volumes are inferred from mass / 2.5, NOT independent measurements.
EXAMPLES = {
    'Plastic': [('PE bag (estimated)', 25.07, 26.25), ('PET bottle (estimated)', 13.24, 9.46)],
    'Glass': [('Beach glass (one sample)', 150, 150/2.5), ('Glass bottle (typical)', 0.5*453.59237, 0.5*453.59237/2.5)],
}
# Scotland beach survey mean/median for plastic, and single glass observation.
FIELD = {'Plastic': [('Beach mean', 15.6), ('Beach median', 2.5), ('Cap/lid mean', 4.2)], 'Glass': [('One beach item', 150.0)]}


def run(samples, seed):
    random.seed(seed)
    groups = {}
    for name, material in [('Plastic', trashInfo.plastic), ('Glass', trashInfo.glass)]:
        rows = []
        for i in range(samples):
            p = trashInfo.trashInfo(material, trashInfo.free)
            mass, vol, density = p['mass']*1000, p['volume'], p['density']
            valid = all(math.isfinite(x) and x > 0 for x in (mass, vol, density))
            calc = mass/vol if valid else float('nan')
            lo, hi = DENSITY_REFERENCE[name]
            rows.append({'material': name, 'id': i+1, 'mass_g': mass, 'volume_cm3': vol,
                         'density_g_cm3': density, 'recalculated_density': calc,
                         'formula_ok': valid and math.isclose(calc, density, rel_tol=1e-9),
                         'reference_density_ok': valid and lo <= calc <= hi})
        groups[name] = rows
    return groups


def report(groups):
    for name, rows in groups.items():
        print('\n'+name.upper())
        for key, label in [('mass_g','Mass (g)'), ('volume_cm3','Volume (cm^3)'), ('density_g_cm3','Density (g/cm^3)')]:
            v = [r[key] for r in rows]
            print(f'{label:20s} min={min(v):8.3f} mean={mean(v):8.3f} median={median(v):8.3f} max={max(v):8.3f}')
        n = len(rows)
        ok = sum(r['formula_ok'] for r in rows)
        print(f'Density arithmetic: {ok}/{n} correct | {"PASS" if ok == n else "FAIL"}')
        matched = sum(r['reference_density_ok'] for r in rows)
        print(f'Within literature density envelope {DENSITY_REFERENCE[name]}: {matched}/{n} ({matched/n:.1%})')
        masses = [r['mass_g'] for r in rows]
        for label, value in FIELD[name]:
            print(f'{label}: {value:g} g | model mean / benchmark = {mean(masses)/value:.2f} | within sampled range: {min(masses)<=value<=max(masses)}')
        for label, mass, vol in EXAMPLES[name]:
            print(f'{label}: {mass:.2f} g, {vol:.2f} cm^3 | within sampled mass and volume ranges: {min(masses)<=mass<=max(masses) and min(r["volume_cm3"] for r in rows)<=vol<=max(r["volume_cm3"] for r in rows)}')
    print('\nReference density overlap is a plausibility check, not a statistical validation of a field distribution.')
    print('Glass example volumes are inferred, not measured. Plastic envelope does not cover all polymers or foams.')
    print('References are not Virginia Key measurements. No transport validation is performed.')
    for label, url in SOURCES.items(): print(f'{label}: {url}')


def visualize(groups, out, show):
    fig, axes = plt.subplots(2, 3, figsize=(15, 8), constrained_layout=True)
    fig.suptitle('Trash property validation | generated samples vs literature benchmarks', fontsize=16)
    for i, (name, rows) in enumerate(groups.items()):
        mass = [r['mass_g'] for r in rows]; vol = [r['volume_cm3'] for r in rows]; den = [r['density_g_cm3'] for r in rows]
        color = ['#287aa0', '#a36b29'][i]
        a,b,c = axes[i]
        a.scatter(vol, mass, s=7, alpha=.25, color=color, label='Generated')
        lo, hi = DENSITY_REFERENCE[name]
        xmax = max(max(vol), *(e[2] for e in EXAMPLES[name]))*1.03
        a.fill_between([0,xmax], [0,lo*xmax], [0,hi*xmax], alpha=.13, color='gray', label='Literature density envelope')
        for label,m,v in EXAMPLES[name]:
            a.scatter(v,m,marker='D',s=48,edgecolor='black',facecolor='white',zorder=5,label=label)
        a.set(xlabel='Solid material volume (cm³)',ylabel='Mass (g)',title=f'{name}: mass vs volume',xlim=(0,xmax))
        a.legend(fontsize=7,loc='upper left')
        b.hist(mass,bins=25,color=color,alpha=.7)
        for j,(label,v) in enumerate(FIELD[name]): b.axvline(v,color=['#222222','#a12626','#616161'][j],linestyle=['--',':','-.'][j],label=f'{label}: {v:g} g')
        b.set(xlabel='Mass (g)',ylabel='Generated count',title=f'{name}: mass distribution'); b.legend(fontsize=8)
        c.hist(den,bins=25,color=color,alpha=.7,label='Generated')
        c.axvspan(lo,hi,color='green',alpha=.16,label='Literature envelope')
        pct=sum(r['reference_density_ok'] for r in rows)/len(rows)
        c.set(xlabel='Density (g/cm³)',ylabel='Generated count',title=f'{name}: density | {pct:.1%} in envelope'); c.legend(fontsize=8)
        for ax in (a,b,c): ax.grid(alpha=.15)
    fig.savefig(out,dpi=150)
    if show: plt.show()
    else: plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples',type=int,default=1000)
    parser.add_argument('--seed',type=int,default=42)
    parser.add_argument('--no-show',action='store_true')
    args=parser.parse_args()
    if args.samples < 1: parser.error('--samples must be positive')
    groups=run(args.samples,args.seed)
    report(groups)
    path=Path(__file__).resolve().parent
    with (path/'trash_property_samples.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(groups['Plastic'][0]))
        writer.writeheader()
        for rows in groups.values(): writer.writerows(rows)
    visualize(groups,path/'trash_property_validation.png',not args.no_show)
    print('\nSaved trash_property_samples.csv and trash_property_validation.png')
