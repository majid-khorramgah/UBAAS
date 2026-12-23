"""Show the recognition interface with synthetic input and scripted predictions."""
from dataclasses import asdict
import json
from src.annotation import EventKind
from src.behaviour import (BehaviourLabel, TargetKind, ModelSpec, ModelCandidate,
    TrackSample, FrameSample, RecognitionWindow, ThresholdPolicy, RecognizerRegistry)


def synthetic_window():
    return RecognitionWindow(1,1,"a"*64,(101,),0,2,tuple(
        FrameSample(i,float(i),(TrackSample(101,(.1,.2,.4,.8)),)) for i in range(3)))


class ScriptedDemoRecognizer:
    """A test double only: not a classifier, no trained weights or real evidence."""
    spec=ModelSpec(1,"synthetic-demo","v1","scripted-test-double",(
        BehaviourLabel(1,"WALK",1,TargetKind.INDIVIDUAL,(EventKind.DURATION,)),
        BehaviourLabel(2,"PHONE",1,TargetKind.INDIVIDUAL),
        BehaviourLabel(3,"LOOK",1,TargetKind.INDIVIDUAL)))

    def predict(self,window):
        return (ModelCandidate(1,0,2,.81),ModelCandidate(2,1,2,.72),ModelCandidate(3,1,1,.25))


def main():
    registry=RecognizerRegistry()
    key=registry.register(ScriptedDemoRecognizer())
    result=registry.predict(key,synthetic_window(),ThresholdPolicy(.5,((2,.7),)))
    report=asdict(result)
    report.update(protocol=result.protocol,synthetic=True,eligible_for_training=False,
                  suggestions=[asdict(c) for c in result.suggestions])
    print(json.dumps(report,indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
