"""Run only in the original training environment."""
import argparse, json, platform, subprocess, sys, warnings
from pathlib import Path

def main():
    import joblib, numpy as np, pandas as pd, sklearn, xgboost
    from sklearn.base import BaseEstimator
    from sklearn.exceptions import NotFittedError
    parser=argparse.ArgumentParser()
    parser.add_argument('--model-dir', required=True, type=Path)
    parser.add_argument('--dataset', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args=parser.parse_args()
    if xgboost.__version__ != '3.4.1':
        raise SystemExit('Use the original XGBoost 3.4.1 environment. Current: '+xgboost.__version__)
    if args.output.exists():
        raise SystemExit('Choose a new output folder.')
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        pipeline=joblib.load(args.model_dir/'hybrid_xgboost_plus_ebm.pkl')
    features=joblib.load(args.model_dir/'selected_features.pkl')
    mapping=joblib.load(args.model_dir/'class_mapping.pkl')
    data=pd.read_csv(args.dataset)[features]
    if data.empty:
        raise SystemExit('Reference data is empty.')
    sample=data.sample(n=min(256,len(data)),random_state=42)
    probabilities=pipeline.predict_proba(sample)
    if not np.isfinite(probabilities).all():
        raise SystemExit('Invalid original probabilities.')
    seen=set()
    components=[]
    def walk(obj,location):
        if id(obj) in seen: return
        seen.add(id(obj))
        if isinstance(obj,xgboost.XGBModel):
            try:
                booster = obj.get_booster()
            except NotFittedError:
                # Stacking stores unfitted templates as well as fitted clones.
                return
            components.append((location,booster))
        elif isinstance(obj,xgboost.Booster):
            components.append((location,obj))
        elif isinstance(obj,BaseEstimator):
            for key,value in vars(obj).items(): walk(value,location+'.'+key)
        elif isinstance(obj,dict):
            for key,value in obj.items(): walk(value,location+'['+repr(key)+']')
        elif isinstance(obj,(list,tuple)):
            for index,value in enumerate(obj): walk(value,location+'['+str(index)+']')
    walk(pipeline,'pipeline')
    if not components: raise SystemExit('No fitted XGBoost components found.')
    args.output.mkdir(parents=True)
    records=[]
    for index,(location,booster) in enumerate(components):
        filename='xgboost_'+str(index)+'.ubj'
        booster.save_model(args.output/filename)
        records.append({'location':location,'file':filename})
    sample.to_csv(args.output/'reference_inputs.csv',index=False)
    np.save(args.output/'reference_probabilities.npy',probabilities)
    joblib.dump(pipeline,args.output/'original_pipeline.pkl')
    joblib.dump(features,args.output/'selected_features.pkl')
    joblib.dump(mapping,args.output/'class_mapping.pkl')
    metadata={'python':platform.python_version(),'xgboost':xgboost.__version__,
              'sklearn':sklearn.__version__,'classes':pipeline.classes_.tolist(),'components':records,
              'note':'Integration and reference comparison pending. Reference dataset rows must remain private.'}
    (args.output/'export_manifest.json').write_text(json.dumps(metadata,indent=2))
    (args.output/'training_requirements.txt').write_text(subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True))
    print('Exported:',args.output)

if __name__=='__main__':
    main()
