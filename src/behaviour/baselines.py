"""Window-level supervised baselines; no automatic annotation or approval."""
from dataclasses import dataclass
from hashlib import sha256
import json
import numpy as np
from .contracts import RecognitionError, RecognitionWindow, ModelSpec, ModelCandidate, Modality
from .recognition import frame_usable, recognize
from src.annotation.domain import EventKind

FEATURE_SCHEMA = 'box-motion-pose-summary-v1'
ALGORITHMS = ('random_forest', 'logistic_regression', 'svm')


def features(window, spec):
    if window.project_id != spec.project_id:
        raise RecognitionError('Project mismatch')
    usable = [f for f in window.frames if frame_usable(f, window, spec)]
    if len(usable) < spec.min_frames:
        raise RecognitionError('Insufficient usable frames')
    sizes, speeds, pose_scores, distances = [], [], [], []
    previous = {}
    for f in window.frames:
        if not frame_usable(f, window, spec):
            previous = {}
            continue
        centers = []
        for t in f.tracks:
            x,y,X,Y = t.box
            center = np.array([(x+X)/2,(y+Y)/2])
            centers.append(center)
            sizes.append([(X-x)*(Y-y),(X-x)/(Y-y)])
            if t.track_id in previous:
                time, old = previous[t.track_id]
                speeds.append(float(np.linalg.norm(center-old)/(f.timestamp-time)))
            previous[t.track_id] = (f.timestamp,center)
            if t.pose is not None and Modality.POSE in spec.modalities:
                pose_scores.extend(p.score for p in t.pose.points if p is not None)
        distances.extend(float(np.linalg.norm(a-b)) for i,a in enumerate(centers) for b in centers[i+1:])
    def summary(values):
        return [float(np.mean(values)),float(np.std(values)),1.] if len(values) else [0.,0.,0.]
    result = np.array([window.end-window.start,len(window.track_ids),len(usable)/len(window.frames),
        *summary([s[0] for s in sizes]),*summary([s[1] for s in sizes]),
        *summary(speeds),*summary(distances),*summary(pose_scores)],dtype=float)
    if not np.isfinite(result).all():
        raise RecognitionError('Nonfinite features')
    return result


@dataclass(frozen=True)
class ReviewedExample:
    window: RecognitionWindow
    # Explicit reviewed positives and negatives only; omitted categories are unknown.
    labels: tuple[tuple[int,int], ...]
    review_reference: str
    group: str
    approved: bool

    def __post_init__(self):
        if self.approved is not True or not self.review_reference.strip() or not self.group.strip():
            raise RecognitionError('Approved review reference and split group required')
        if not self.labels or len(dict(self.labels)) != len(self.labels) or any(type(k) is not int or type(v) is not int or v not in (0,1) for k,v in self.labels):
            raise RecognitionError('Invalid reviewed labels')


def _check(spec, examples):
    if not examples:
        raise RecognitionError('Empty dataset')
    catalogue = {l.category_id:l for l in spec.labels}
    seen=set()
    for e in examples:
        if e.window.content_sha256 in seen:
            raise RecognitionError('Duplicate window')
        seen.add(e.window.content_sha256)
        for k,v in e.labels:
            if k not in catalogue or catalogue[k].target is not e.window.target_kind:
                raise RecognitionError('Incompatible reviewed category')
        features(e.window,spec)
        if len([f for f in e.window.frames if frame_usable(f,e.window,spec)]) < 2:
            raise RecognitionError("Duration classification requires two observed frames")


def check_split(train, test):
    for key in (lambda e:e.group,lambda e:(e.window.project_id,e.window.video_id),lambda e:e.window.video_sha256):
        if {key(e) for e in train} & {key(e) for e in test}:
            raise RecognitionError('Training/evaluation leakage')


class BaselineRecognizer:
    def __init__(self,spec,algorithm,models,training):
        self._spec=spec
        self.algorithm=algorithm
        self._models=models
        self._training=tuple((e.group,(e.window.project_id,e.window.video_id),e.window.video_sha256) for e in training)

    @property
    def spec(self):
        return self._spec

    def predict(self,window):
        x=features(window,self.spec).reshape(1,-1)
        times=[f.timestamp for f in window.frames if frame_usable(f,window,self.spec)]
        output=[]
        for label in self.spec.labels:
            if label.target is not window.target_kind:
                continue
            # Window classification is not event boundary localization.
            if EventKind.DURATION not in label.kinds or times[0]==times[-1]:
                continue
            model=self._models[label.category_id]
            score=float(model.predict_proba(x)[0,list(model.classes_).index(1)])
            output.append(ModelCandidate(label.category_id,times[0],times[-1],score))
        return tuple(output)


def calibration_splits(examples, y, seed):
    """Connected components prevent shared group, video ID or hash across folds."""
    from sklearn.model_selection import StratifiedGroupKFold
    parent = list(range(len(examples)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    seen = {}
    for i, e in enumerate(examples):
        for key in ((0,e.group),(1,e.window.project_id,e.window.video_id),(2,e.window.video_sha256)):
            if key in seen:
                parent[root(i)] = root(seen[key])
            else:
                seen[key] = i
    groups = np.array([root(i) for i in range(len(examples))])
    y = np.asarray(y)
    for n in range(min(5,len(set(groups)),int(sum(y==0)),int(sum(y==1))),1,-1):
        cv = StratifiedGroupKFold(n_splits=n,shuffle=True,random_state=seed)
        folds = list(cv.split(np.zeros(len(y)),y,groups))
        if all(set(y[a]) == set(y[b]) == {0,1} for a,b in folds):
            return folds
    raise RecognitionError('Insufficient independent positive and negative groups for SVM calibration')


def train_baseline(spec, examples, algorithm='random_forest', seed=42, parameters=None):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import SVC
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from dataclasses import replace
    if algorithm not in ALGORITHMS or type(seed) is not int:
        raise RecognitionError('Invalid algorithm or seed')
    if set(spec.modalities)-{Modality.BOX,Modality.POSE} or any(EventKind.DURATION not in l.kinds for l in spec.labels):
        raise RecognitionError('Baseline supports box/pose duration labels only')
    examples=tuple(examples)
    _check(spec,examples)
    params=dict(parameters or {})
    allowed={'random_forest':{'n_estimators','max_depth','min_samples_leaf'},'logistic_regression':{'C','max_iter'},'svm':{'C','gamma'}}[algorithm]
    if set(params)-allowed:
        raise RecognitionError('Unsupported parameter')
    models={}
    for label in spec.labels:
        selected=[e for e in examples if label.category_id in dict(e.labels)]
        rows=[(features(e.window,spec),dict(e.labels)[label.category_id]) for e in selected]
        if {y for x,y in rows}!={0,1}:
            raise RecognitionError('Each label requires reviewed positives and negatives')
        x,y=zip(*rows)
        if algorithm=='random_forest':
            model=RandomForestClassifier(random_state=seed,**params)
        elif algorithm=='logistic_regression':
            model=make_pipeline(StandardScaler(),LogisticRegression(random_state=seed,**params))
        else:
            folds=calibration_splits(selected,y,seed)
            model=CalibratedClassifierCV(make_pipeline(StandardScaler(),SVC(random_state=seed,**params)),cv=folds,ensemble=False)
        model.fit(np.array(x),np.array(y))
        models[label.category_id]=model
    return BaselineRecognizer(replace(spec,backend='sklearn-'+algorithm,weights_sha256=None),algorithm,models,examples)


def evaluate_baseline(model, examples, threshold=.5):
    from sklearn.metrics import precision_recall_fscore_support
    if not 0<=threshold<=1:
        raise RecognitionError('Invalid threshold')
    examples=tuple(examples)
    _check(model.spec,examples)
    for i, key in enumerate((lambda e:e.group,lambda e:(e.window.project_id,e.window.video_id),lambda e:e.window.video_sha256)):
        if {row[i] for row in model._training} & {key(e) for e in examples}:
            raise RecognitionError("Training/evaluation leakage")
    report={}
    predictions=[{c.category_id:c.score for c in recognize(model,e.window).candidates} for e in examples]
    for label in model.spec.labels:
        k=label.category_id
        rows=[(dict(e.labels)[k],int(p[k]>=threshold)) for e,p in zip(examples,predictions) if k in dict(e.labels) and k in p]
        if not rows:
            report[k]={'count':0,'precision':None,'recall':None,'f1':None}
            continue
        y,p=zip(*rows)
        precision,recall,f1,_=precision_recall_fscore_support(y,p,average='binary',zero_division=0)
        report[k]={'count':len(rows),'positive_count':sum(y),'precision':float(precision),'recall':float(recall),'f1':float(f1)}
    return report


def save_baseline(model, path):
    """Exclusive creation; pickle artifacts must only be loaded from trusted sources."""
    import pickle
    from pathlib import Path
    payload=pickle.dumps(model,protocol=5)
    with Path(path).open('xb') as f:
        f.write(payload)
    return sha256(payload).hexdigest()


def load_baseline(path, expected_sha256, *, trusted=False):
    import pickle
    from pathlib import Path
    from dataclasses import replace
    if trusted is not True:
        raise RecognitionError('Explicit trusted artifact confirmation required')
    payload=Path(path).read_bytes()
    if sha256(payload).hexdigest()!=expected_sha256:
        raise RecognitionError('Artifact checksum mismatch')
    model=pickle.loads(payload)
    if not isinstance(model,BaselineRecognizer):
        raise RecognitionError('Invalid baseline artifact')
    model._spec=replace(model.spec,weights_sha256=expected_sha256)
    return model
