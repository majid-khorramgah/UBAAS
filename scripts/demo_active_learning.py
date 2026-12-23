"""Synthetic demonstration, not research evidence."""
from random import Random
from dataclasses import asdict
import json
from src.learning.experiments import Sample, Strategy, run_synthetic

def main():
    rng=Random(42)
    def make(prefix,n):
        return tuple(Sample(f'{prefix}{i}',f'{prefix}{i//4}',f'{prefix}{i//8}',(i%2+rng.gauss(0,.8),rng.random()),i%2) for i in range(n))
    a,b,c=make('initial',8),make('pool',40),make('eval',32)
    print(json.dumps([asdict(run_synthetic(a,b,c,strategy=s,budget=20,batch_size=5)) for s in Strategy],indent=2))
if __name__=='__main__': main()
