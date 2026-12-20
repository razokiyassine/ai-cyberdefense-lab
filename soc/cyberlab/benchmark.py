"""Offline defensive evaluation of the local NSL-KDD dataset; no network traffic."""
import argparse
import hashlib
import re
import time
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from .data import ROOT
from .metrics import metrics, write_json

RESULTS = ROOT / 'results'

DATASET=ROOT/'datasets'/'nsl_kdd'
CAT=['protocol_type','service','flag']

def read_arff(path):
    names=[]
    with path.open(encoding='utf-8') as f:
        for line in f:
            if line.strip().lower()=='@data': break
            m=re.match(r"\s*@attribute\s+['\"]?([^'\"\s]+)",line,re.I)
            if m: names.append(m.group(1))
        else: raise ValueError('Missing ARFF data marker')
        if len(names)!=42 or names[-1]!='class': raise ValueError('Expected 41 NSL-KDD features and class')
        df=pd.read_csv(f,header=None,names=names,skipinitialspace=True,na_values=['?'])
    if not set(df['class'].unique())=={'normal','anomaly'}: raise ValueError('Unexpected labels')
    for c in names[:-1]:
        if c not in CAT: df[c]=pd.to_numeric(df[c],errors='raise')
    return df

def sha256(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def remove_conflicts(df,features):
    keys=pd.util.hash_pandas_object(df[features],index=False)
    # Discard records with identical features and contradictory classes.
    conflicts=df.assign(_hash=keys).groupby('_hash')['class'].nunique()
    ambiguous=set(conflicts[conflicts>1].index)
    keep=~keys.isin(ambiguous)
    out=df.loc[keep].drop_duplicates(subset=features).copy()
    return out,int((~keep).sum()),int(keep.sum()-len(out))

def prepare_benchmark(directory=DATASET):
    train_path=directory/'KDDTrain+.arff'; test_path=directory/'KDDTest+.arff'
    raw_train,raw_test=read_arff(train_path),read_arff(test_path)
    features=[c for c in raw_train.columns if c!='class']
    if list(raw_train.columns)!=list(raw_test.columns): raise ValueError('Schema mismatch')
    clean_train,train_conflicts,train_dup=remove_conflicts(raw_train,features)
    clean_test,test_conflicts,test_dup=remove_conflicts(raw_test,features)
    # Preserve the official test for conventional comparison; report a second strict
    # subset after excluding exact feature overlap with the entire official train.
    train_hash=set(pd.util.hash_pandas_object(raw_train[features],index=False))
    test_hash=pd.util.hash_pandas_object(clean_test[features],index=False)
    strict=clean_test.loc[~test_hash.isin(train_hash)].copy()
    tr,va=train_test_split(clean_train,test_size=.2,random_state=42,stratify=clean_train['class'])
    assert not set(pd.util.hash_pandas_object(tr[features],index=False)) & set(pd.util.hash_pandas_object(va[features],index=False))
    assert not set(pd.util.hash_pandas_object(strict[features],index=False)) & train_hash
    def detail(df): return {'rows':len(df),'normal':int((df['class']=='normal').sum()),'anomaly':int((df['class']=='anomaly').sum())}
    quality={'source':'NSL-KDD ARFF, copies from local IA/tp4','feature_count':len(features),
        'files':{p.name:sha256(p) for p in [train_path,test_path]},
        'official_train':detail(raw_train),'official_test':detail(raw_test),
        'train':detail(tr),'validation':detail(va),'strict_test':detail(strict),
        'train_conflicts_removed':train_conflicts,'train_duplicates_removed':train_dup,
        'test_conflicts_removed':test_conflicts,'test_duplicates_removed':test_dup,
        'test_overlap_removed':len(clean_test)-len(strict),
        'missing_train':int(raw_train[features].isna().sum().sum()),'missing_test':int(raw_test[features].isna().sum().sum())}
    return tr,va,raw_test,strict,features,quality

def preprocess(features):
    return ColumnTransformer([('num',Pipeline([('impute',SimpleImputer(strategy='median')),('scale',StandardScaler())]),[c for c in features if c not in CAT]),
        ('cat',Pipeline([('impute',SimpleImputer(strategy='most_frequent')),('encode',OneHotEncoder(handle_unknown='ignore',sparse_output=False))]),CAT)])

def labels(frame): return (frame['class']=='anomaly').astype(int).to_numpy()

def benchmark(directory=DATASET):
    RESULTS.mkdir(exist_ok=True)
    tr,va,official,strict,features,quality=prepare_benchmark(directory)
    prep=preprocess(features)
    xt=prep.fit_transform(tr[features]).astype(np.float32); xv=prep.transform(va[features]).astype(np.float32)
    xo=prep.transform(official[features]).astype(np.float32); xs=prep.transform(strict[features]).astype(np.float32)
    yt,yv,yo,ys=map(labels,[tr,va,official,strict])
    rows=[]
    def evaluate(name, pv, po, ps, seconds):
        for split,y,p in [('validation',yv,pv),('official_test',yo,po),('strict_test',ys,ps)]:
            rows.append(dict(model=name,split=split,seconds=seconds,**metrics(y,p)))
        print(f"{name:22s} : official F1={rows[-2]['f1']:.4f} | strict F1={rows[-1]['f1']:.4f}",flush=True)
    evaluate('Majority (normal)',np.zeros(len(yv)),np.zeros(len(yo)),np.zeros(len(ys)),0.)
    for name,model in [('Logistic Regression',LogisticRegression(max_iter=500,class_weight='balanced',random_state=42)),
                       ('Random Forest',RandomForestClassifier(n_estimators=80,max_depth=16,min_samples_leaf=3,class_weight='balanced',random_state=42,n_jobs=2))]:
        start=time.perf_counter(); model.fit(xt,yt)
        evaluate(name,*[model.predict(a) for a in [xv,xo,xs]],time.perf_counter()-start)
    start=time.perf_counter(); iso=IsolationForest(n_estimators=100,contamination=.05,random_state=42,n_jobs=2)
    # Novelty detection: fit on normal reference only; evaluation is separate.
    iso.fit(xt[yt==0]); evaluate('Isolation Forest',*[(iso.predict(a)==-1).astype(int) for a in [xv,xo,xs]],time.perf_counter()-start)
    import torch
    from torch import nn
    start=time.perf_counter(); torch.manual_seed(42); torch.set_num_threads(2)
    net=nn.Sequential(nn.Linear(xt.shape[1],48),nn.ReLU(),nn.Linear(48,24),nn.ReLU(),nn.Linear(24,1))
    tx=torch.from_numpy(xt); ty=torch.tensor(yt,dtype=torch.float32).reshape(-1,1)
    criterion=nn.BCEWithLogitsLoss(pos_weight=torch.tensor([(len(yt)-yt.sum())/yt.sum()],dtype=torch.float32)); opt=torch.optim.Adam(net.parameters(),lr=.002)
    best=-1; best_epoch=0; best_state=None
    def infer(a):
        with torch.no_grad(): return (torch.sigmoid(net(torch.from_numpy(a))).numpy().ravel()>=.5).astype(int)
    from sklearn.metrics import f1_score
    for epoch in range(12):
        net.train()
        for idx in torch.randperm(len(tx)).split(512):
            opt.zero_grad(); v=criterion(net(tx[idx]),ty[idx]); v.backward(); opt.step()
        net.eval(); score=f1_score(yv,infer(xv),zero_division=0)
        if score>best: best=score; best_epoch=epoch+1; best_state={k:v.detach().clone() for k,v in net.state_dict().items()}
    net.load_state_dict(best_state); net.eval()
    evaluate('MLP PyTorch',*[infer(a) for a in [xv,xo,xs]],time.perf_counter()-start)
    pd.DataFrame(rows).to_csv(RESULTS/'nsl_kdd_comparison.csv',index=False)
    result={'dataset':'NSL-KDD (historical benchmark, not live network traffic)','quality':quality,'rows':rows,
            'mlp_best_epoch':best_epoch,'isolation_training':'normal reference only; fixed contamination 0.05',
            'note':'Official test is reported intact. Strict test removes exact duplicate, ambiguous and train-overlapping feature rows; scores are not directly comparable across populations. The synthetic SOC uses its own separate model.'}
    write_json(RESULTS/'nsl_kdd_benchmark.json',result)
    print(pd.DataFrame(rows).query("split == 'strict_test'")[['model','precision','recall','f1','fp','fn']].round(3).to_string(index=False))
    return result

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--dataset',type=Path,default=DATASET); args=ap.parse_args(); benchmark(args.dataset)
