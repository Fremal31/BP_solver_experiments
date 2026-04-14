import pandas as pd

# Load the datasets
old_df = pd.read_csv('results_old.csv')
new_df = pd.read_csv('results_new.csv')

# Create a unique key for matching tasks
# We include 'breaker' because symmetry breaking changes the formula
merge_cols = ['problem', 'formulator', 'breaker', 'solver']

# Merge them
df = pd.merge(old_df, new_df, on=merge_cols, suffixes=('_old', '_new'))

# 1. MEASURE CPU AFFINITY IMPACT (Solving Time)
# How much faster is the actual solving?
df['solve_speedup'] = df['time_old'] / df['time_new']

# 2. MEASURE HARDLINK IMPACT (System Overhead)
# Overhead = Total Time - (Conversion + Break + Solve)
# This is essentially the time spent copying files and OS scheduling
df['overhead_old'] = df['total_time_old'] - (df['conversion_time_old'] + df['break_time_old'] + df['time_old'])
df['overhead_new'] = df['total_time_new'] - (df['conversion_time_new'] + df['break_time_new'] + df['time_new'])
df['setup_gain_ms'] = (df['overhead_old'] - df['overhead_new']) * 1000

# 3. ANALYSIS
print("--- Performance Summary ---")
print(f"Average Solve Speedup (Affinity): {df['solve_speedup'].mean():.4f}x")
print(f"Average Setup Time Saved (Hardlinks): {df['setup_gain_ms'].mean():.2f} ms")

# Show me the tasks where pinning to a core helped the most
print("\n--- Top 5 Biggest Solve Improvements ---")
print(df.sort_values('solve_speedup', ascending=False)[['problem', 'solver', 'cores_used_new', 'solve_speedup']].head())