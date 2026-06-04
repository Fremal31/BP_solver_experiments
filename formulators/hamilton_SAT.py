#!/usr/bin/env python3
import sys
import argparse
import networkx as nx
from pathlib import Path

def parse_args():
    p = argparse.ArgumentParser(description="Convert .g6 to Hamiltonian SAT CNF")
    p.add_argument("g6file", type=Path, help="Input graph6 file or '-' for stdin")
    p.add_argument("--all", action="store_true", help="Process all graphs")
    p.add_argument("--mode", choices=("cycle","path"), default="cycle")
    return p.parse_args()

def get_sat_cnf(G, mode):
    n = G.number_of_nodes()
    if n == 0: return 1, []
    def vid(v, p): return v * n + p + 1
    clauses = []
    for p in range(n): clauses.append([vid(v, p) for v in range(n)])
    for v in range(n): clauses.append([vid(v, p) for p in range(n)])
    for p in range(n):
        for i in range(n):
            for j in range(i + 1, n): clauses.append([-vid(i, p), -vid(j, p)])
    for v in range(n):
        for p in range(n):
            for q in range(p + 1, n): clauses.append([-vid(v, p), -vid(v, q)])
    adj = nx.to_numpy_array(G, nodelist=range(n), dtype=int)
    limit = n if mode == "cycle" else n - 1
    for p in range(limit):
        p_next = (p + 1) % n
        for u in range(n):
            for v in range(n):
                if u != v and not adj[u][v]:
                    clauses.append([-vid(u, p), -vid(v, p_next)])
    return n * n, clauses

def main():
    args = parse_args()
    lines = sys.stdin.readlines() if str(args.g6file) == "-" else args.g6file.read_text().splitlines()
    for idx, line in enumerate(lines):
        line = line.strip()
        if not line or line.startswith(">>"): continue
        G = nx.relabel_nodes(nx.from_graph6_bytes(line.encode()), lambda x: x)
        mapping = {old: i for i, old in enumerate(sorted(G.nodes()))}
        G = nx.relabel_nodes(G, mapping)
        num_vars, clauses = get_sat_cnf(G, args.mode)
        out = [f"c graph {idx}", f"p cnf {max(1, num_vars)} {len(clauses)}"]
        out.extend(" ".join(map(str, c)) + " 0" for c in clauses)
        sys.stdout.write("\n".join(out) + "\n\n")
        if not args.all: break

if __name__ == "__main__": main()