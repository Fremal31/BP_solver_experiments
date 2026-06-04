import pandas as pd
import sys
import numpy as np  # Added for Geometric Mean

if len(sys.argv) < 3:
    print("Usage: python analyze.py <old_csv> <new_csv>")
    sys.exit(1)

old_file = sys.argv[1]
new_file = sys.argv[2]

df_old = pd.read_csv(old_file)
df_new = pd.read_csv(new_file)

merge_cols = ['problem', 'formulator', 'breaker', 'solver']
df = pd.merge(df_old, df_new, on=merge_cols, suffixes=('_old', '_new'))

# 1. MEASURE SOLVING IMPACT
df['solve_speedup'] = df['time_old'] / df['time_new']
df['seconds_diff'] = df['time_old'] - df['time_new']

# 2. CALCULATION
# Arithmetic Mean (What you have now - biased for ratios)
arithmetic_avg = df['solve_speedup'].mean()

# Geometric Mean (The standard for speedup ratios)
# We take the mean of the logs and then exponentiate
geometric_avg = np.exp(np.log(df['solve_speedup']).mean())

# 3. ANALYSIS
print("--- Performance Summary ---")
print(f"Geometric Mean Speedup:  {geometric_avg:.4f}x (Consistent regardless of order)")
print(f"Arithmetic Mean Speedup: {arithmetic_avg:.4f}x (Biased by outliers)")
print(f"Total Time Difference:   {df['seconds_diff'].sum():.4f}s")
print(f"Avg Time Diff per task:  {df['seconds_diff'].mean():.4f}s")

print("\n--- Top 5 Biggest Solve Improvements ---")
print(df.sort_values('solve_speedup', ascending=False)[['problem', 'solver', 'formulator', 'solve_speedup', 'seconds_diff', 'time_old', 'time_new']].head(20))

print("\n--- Top 5 Biggest Time Savers (Absolute Seconds) ---")
print(df.sort_values('seconds_diff', ascending=False)[['problem', 'solver', 'formulator', 'solve_speedup', 'seconds_diff', 'time_old', 'time_new']].head(5))