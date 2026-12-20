"""Synthetic, labelled security telemetry, not actual network traffic."""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
GENERATED = ROOT / 'generated'
FEATURES = ['duration_s', 'src_bytes', 'dst_bytes', 'failed_logins', 'connections', 'packets', 'protocol']
NUMERIC = FEATURES[:-1]
SCENARIOS = {'auth': 'Connexions échouées simulées', 'network': 'Trafic atypique préenregistré (synthétique)'}
KINDS = ['normal', 'auth', 'network']


def generate_batch(group, n, seed, split, scenario=None):
    rng = np.random.default_rng(seed)
    kinds = rng.choice(KINDS if scenario is None else ['normal', scenario], n,
                       p=[.76, .12, .12] if scenario is None else [.65, .35])
    auth, net = kinds == 'auth', kinds == 'network'
    # Overlapping distributions; labels are assigned by simulated scenario, not a threshold.
    duration = rng.lognormal(3.5 + .25*net - .2*auth, .8, n)
    src = rng.lognormal(7 + 1.15*net + .15*auth, 1.05, n).astype(int)
    dst = rng.lognormal(7.4 + .2*net - .25*auth, 1.0, n).astype(int)
    failed = rng.poisson(1.5 + 3.5*auth + .4*net, n)
    connections = 1 + rng.poisson(4 + 7*net + 3*auth, n)
    packets = np.maximum(connections, np.ceil((src + dst)/rng.uniform(150, 900, n))).astype(int)
    protocol = rng.choice(['tcp', 'udp', 'icmp'], n, p=[.73, .23, .04])
    # Batch-specific telemetry shifts make evaluation less trivially IID.
    src = (src * rng.uniform(.85, 1.15)).astype(int)
    frame = pd.DataFrame(dict(duration_s=duration.round(3), src_bytes=src, dst_bytes=dst,
                              failed_logins=failed, connections=connections, packets=packets, protocol=protocol,
                              kind=kinds, label=(kinds!='normal').astype(int), group=group,
                              split=split, event_id=[f'{group}-{i:04d}' for i in range(n)]))
    frame['timestamp'] = (pd.Timestamp('2026-01-01', tz='UTC') + pd.to_timedelta(seed, unit='h') +
                          pd.to_timedelta(np.arange(n)*3, unit='s')).astype(str)
    return frame


def generate():
    GENERATED.mkdir(exist_ok=True)
    frames = [generate_batch(f'batch-{i:02d}', 500, 42+i,
                             'train' if i<8 else 'validation' if i<10 else 'test') for i in range(13)]
    raw = pd.concat(frames, ignore_index=True)
    rng = np.random.default_rng(123)
    for col in ['duration_s','src_bytes','dst_bytes']:
        raw.loc[rng.choice(raw.index, size=35, replace=False), col] = np.nan
    raw = pd.concat([raw, raw.iloc[:30]], ignore_index=True)
    raw.to_csv(GENERATED/'telemetry_raw.csv', index=False)
    replay = pd.concat([generate_batch('replay-auth', 60, 902, 'replay', 'auth'),
                        generate_batch('replay-network', 60, 903, 'replay', 'network')], ignore_index=True)
    replay.to_csv(GENERATED/'replay.csv', index=False)
    return raw, replay


def prepare(raw):
    duplicates = int(raw.duplicated(subset='event_id').sum())
    clean = raw.drop_duplicates(subset='event_id').copy()
    # Exclude IDs, time, group, split, label and kind from all detector inputs.
    assert not clean.event_id.duplicated().any()
    splits = {k: clean.loc[clean.split==k].copy() for k in ['train','validation','test']}
    sets = [set(x.group) for x in splits.values()]
    assert all(not sets[i] & sets[j] for i in range(3) for j in range(i))
    quality = {'rows_raw': len(raw), 'duplicates_removed': duplicates,
               'missing_by_feature': {k:int(v) for k,v in clean[FEATURES].isna().sum().items()},
               'splits': {k:{'rows':len(v),'normal':int((v.label==0).sum()),'suspect':int((v.label==1).sum()),
                            'groups':sorted(v.group.unique().tolist())} for k,v in splits.items()}}
    return splits, quality


def telemetry_variation(x, seed):
    """Predefined, label-independent sensor precision drift on synthetic records only."""
    out = x.copy()
    rng = np.random.default_rng(seed)
    # A sensor calibration/precision change; no model queries or optimization.
    out['duration_s'] = (out.duration_s * rng.uniform(.65,1.35,len(out))).round(0).clip(lower=0)
    for col in ['src_bytes','dst_bytes']:
        out[col] = (out[col] * rng.uniform(.65,1.35,len(out))/100).round()*100
        out[col] = out[col].clip(lower=0)
    return out


def valid_input(row):
    try:
        if row['protocol'] not in {'tcp','udp','icmp'}: return False
        values = {k:float(row[k]) for k in NUMERIC}
        if any(not np.isfinite(v) or v < 0 for v in values.values()): return False
        if any(not values[k].is_integer() for k in ['src_bytes','dst_bytes','failed_logins','connections','packets']): return False
        return values['connections'] >= 1 and values['packets'] >= values['connections']
    except (KeyError, TypeError, ValueError):
        return False
