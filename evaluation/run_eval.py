
import os
import sys
import pandas as pd
from pathlib import Path
from music21 import converter, key as m21key

# Setup paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "backend"))

from src.analyze import analyze_score

def evaluate_greentree_corpus(n=30):
    corpus_dir = PROJECT_ROOT / "evaluation" / "Greentree_corpus"
    xml_files = list(corpus_dir.glob("*.xml"))
    print(f"Evaluating {n} Bach chorales from Greentree corpus...")
    results = []
    processed = 0
    for f in xml_files:
        if processed >= n:
            break
        try:
            score = converter.parse(str(f))
            k = score.analyze('key')
            analysis = analyze_score(score, k)
            d = analysis.to_dict()
            d['source'] = 'Bach Corpus (Greentree)'
            d['name'] = f.name
            results.append(d)
            processed += 1
            print(f"Processed Greentree {processed}/{n}")
        except Exception as e:
            print(f"Error evaluating {f.name}: {e}")
    return results

def evaluate_generated():
    output_dir = PROJECT_ROOT / "output"
    xml_files = list(output_dir.glob("*.musicxml"))
    print(f"Evaluating {len(xml_files)} generated chorales...")
    results = []
    for f in xml_files:
        try:
            score = converter.parse(str(f))
            k = score.analyze('key')
            analysis = analyze_score(score, k)
            d = analysis.to_dict()
            d['source'] = 'Generated'
            d['name'] = f.name
            results.append(d)
        except Exception as e:
            print(f"Error evaluating generated {f.name}: {e}")
    return results

if __name__ == "__main__":
    bach_res = evaluate_greentree_corpus(30)
    gen_res = evaluate_generated()
    
    all_res = bach_res + gen_res
    df = pd.DataFrame(all_res)
    
    # Flatten violations count
    df['violation_count'] = df['violations'].apply(len)
    
    output_path = PROJECT_ROOT / "evaluation" / "eval_results.csv"
    df.to_csv(output_path, index=False)
    print(f"Results saved to {output_path}")
