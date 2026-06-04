#!/usr/bin/env python3
import sys
import argparse
import math
import networkx as nx
from pathlib import Path

def parse_args():
    p = argparse.ArgumentParser(description="Convert .g6 to Logarithmic Hamiltonian SAT CNF")
    p.add_argument("g6file", type=Path, help="Input graph6 file or '-' for stdin")
    p.add_argument("--all", action="store_true", help="Process all graphs")
    p.add_argument("--mode", choices=("cycle","path"), default="cycle")
    return p.parse_args()

def get_log_cnf(G, mode):
    n = G.number_of_nodes()
    if n < 2: return 1, []
    
    # k bits per position to represent vertex IDs 0 to n-1
    k = math.ceil(math.log2(n))
    
    # bit_var(p, b) returns variable for bit b (0 to k-1) at position p (0 to n-1)
    def bit_var(p, b): return p * k + b + 1
    
    clauses = []
    
    # 1. Forbid invalid vertex IDs
    # If n is 6, k=3 (0-7 possible). We must forbid IDs 6 (110) and 7 (111).
    for p in range(n):
        for val in range(n, 2**k):
            clause = []
            for b in range(k):
                # If bit b is 1 in val, we must not have bit b=1 at position p
                if (val >> b) & 1:
                    clause.append(-bit_var(p, b))
                else:
                    clause.append(bit_var(p, b))
            clauses.append(clause)

    # 2. Uniqueness (All-Different)
    # For every pair of positions p1, p2, the bit patterns must NOT be identical.
    # Logic: (p1_bit0 != p2_bit0) OR (p1_bit1 != p2_bit1) OR ...
    # To encode this in CNF, we use auxiliary "diff" variables:
    # d_{p1,p2,b} is true if p1 and p2 differ at bit b.
    aux_start = n * k + 1
    curr_aux = aux_start
    
    for p1 in range(n):
        for p2 in range(p1 + 1, n):
            diff_bits = []
            for b in range(k):
                d_var = curr_aux
                curr_aux += 1
                diff_bits.append(d_var)
                
                v1 = bit_var(p1, b)
                v2 = bit_var(p2, b)
                
                # Standard XOR logic for d_var = (v1 != v2)
                # (v1 != v2) => (v1 OR v2 OR -d) AND (-v1 OR -v2 OR -d) ...
                clauses.append([-v1, -v2, -d_var])
                clauses.append([v1, v2, -d_var])
                clauses.append([v1, -v2, d_var])
                clauses.append([-v1, v2, d_var])
            
            # Constraint: At least one bit must be different
            clauses.append(diff_bits)

    # 3. Adjacency (Non-edge constraints)
    # If no edge between vertex u and v, then (Pos p == u) and (Pos p+1 == v) is forbidden.
    adj = nx.to_numpy_array(G, nodelist=range(n), dtype=int)
    limit = n if mode == "cycle" else n - 1
    
    for p in range(limit):
        p_next = (p + 1) % n
        for u in range(n):
            for v in range(n):
                if u != v and not adj[u][v]:
                    # Clause: NOT (Pos p == u AND Pos p_next == v)
                    clause = []
                    for b in range(k):
                        # Literal for (Pos p bit b == u bit b)
                        clause.append(-bit_var(p, b) if (u >> b) & 1 else bit_var(p, b))
                        # Literal for (Pos p_next bit b == v bit b)
                        clause.append(-bit_var(p_next, b) if (v >> b) & 1 else bit_var(p_next, b))
                    clauses.append(clause)

    return curr_aux - 1, clauses

def main():
    args = parse_args()
    content = sys.stdin.read().splitlines() if str(args.g6file) == "-" else args.g6file.read_text().splitlines()

    for idx, line in enumerate(content):
        line = line.strip()
        if not line or line.startswith(">>"): continue
        G = nx.from_graph6_bytes(line.encode())
        n = G.number_of_nodes()
        mapping = {old: i for i, old in enumerate(sorted(G.nodes()))}
        G = nx.relabel_nodes(G, mapping)

        num_vars, clauses = get_log_cnf(G, args.mode)
        
        output = [f"c graph_index {idx}", f"c method logarithmic", f"p cnf {num_vars} {len(clauses)}"]
        output.extend(" ".join(map(str, c)) + " 0" for c in clauses)
        sys.stdout.write("\n".join(output) + "\n\n")
        
        if not args.all: break

if __name__ == "__main__":
    main()