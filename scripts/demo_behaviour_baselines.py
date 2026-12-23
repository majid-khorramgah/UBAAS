"""Synthetic engineering demonstration, not a scientific benchmark."""
import json
from src.behaviour import BehaviourLabel, TargetKind, ModelSpec, FrameSample, TrackSample, RecognitionWindow
from src.behaviour.baselines import ReviewedExample, train_baseline, evaluate_baseline, ALGORITHMS
from src.annotation.domain import EventKind


def example(i):
    y=i%2
    window=RecognitionWindow(1,i+1,format(i+1,'064x'),(1,),0,2,tuple(
        FrameSample(j,float(j),(TrackSample(1,(.1+j*.1*y,.2,.3+j*.1*y,.8)),)) for j in range(3)))
    return ReviewedExample(window,((1,y),(2,1-y)),f'synthetic-{i}',f'group-{i}',True)


def specification():
    return ModelSpec(1,'baseline','v1','untrained',tuple(BehaviourLabel(i,code,1,TargetKind.INDIVIDUAL,(EventKind.DURATION,)) for i,code in [(1,'WALK'),(2,'STAND')]),min_frames=2)


def main():
    train=[example(i) for i in range(12)]
    test=[example(i) for i in range(12,18)]
    print(json.dumps({'synthetic':True,'research_validation':'not_assessed','models':{a:evaluate_baseline(train_baseline(specification(),train,a),test) for a in ALGORITHMS}},indent=2))

if __name__=='__main__':
    main()
