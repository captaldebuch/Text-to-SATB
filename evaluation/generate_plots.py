
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import ast
from pathlib import Path

# Setup
PROJECT_ROOT = Path(__file__).parent.parent
EVAL_DIR = PROJECT_ROOT / "evaluation"
csv_path = EVAL_DIR / "eval_results.csv"

# Load data
df = pd.read_csv(csv_path)

# Prepare data for violations plot
all_v = []
for idx, row in df.iterrows():
    try:
        violations = ast.literal_eval(row['violations'])
        for v in violations:
            all_v.append({'source': row['source'], 'rule': v['rule']})
    except:
        continue
v_df = pd.DataFrame(all_v)

# Prepare data for harmonic variety
def count_unique_rn(rn_str):
    try:
        lst = ast.literal_eval(rn_str)
        return len(set(lst))
    except: return 0
df['unique_rn'] = df['roman_numerals'].apply(count_unique_rn)

# Set style
sns.set_theme(style="whitegrid")

# Plot 1: Score Distribution
plt.figure(figsize=(10, 6))
sns.kdeplot(data=df, x="score", hue="source", fill=True, palette="viridis", alpha=0.5)
plt.title("Counterpoint Quality Score Distribution")
plt.xlabel("Score (0-100)")
plt.savefig(EVAL_DIR / "plot_score_distribution.png")
plt.close()

# Plot 2: Violation Frequencies
plt.figure(figsize=(12, 7))
if not v_df.empty:
    order = v_df['rule'].value_counts().index
    sns.countplot(data=v_df, y="rule", hue="source", order=order, palette="magma")
    plt.title("Rule Violation Frequencies")
    plt.tight_layout()
plt.savefig(EVAL_DIR / "plot_violations.png")
plt.close()

# Plot 3: Harmonic Variety
plt.figure(figsize=(8, 5))
sns.barplot(data=df, x="source", y="unique_rn", palette="muted")
plt.title("Harmonic Variety (Unique Chords)")
plt.savefig(EVAL_DIR / "plot_harmonic_variety.png")
plt.close()

print("Plots generated successfully in evaluation/ folder.")
