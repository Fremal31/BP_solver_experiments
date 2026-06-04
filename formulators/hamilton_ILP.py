#!/usr/bin/env python3
import sys
import argparse
import networkx as nx
from pathlib import Path

def parse_args():
    p = argparse.ArgumentParser(description="Convert .g6 to Hamiltonian ILP")
    p.add_argument("g6file", type=Path, help="Input file or '-'")
    p.add_argument("--all", action="store_true")
    p.add_argument("--mode", choices=("cycle","path"), default="cycle")
    return p.parse_args()

def get_lp_text(G, idx, mode):
    n = G.number_of_nodes()
    if n < 2: return ""
    out = [f"\\ Graph {idx}", "Minimize", " obj: 0", "Subject To"]
    for i in range(n):
        nb = list(G.neighbors(i))
        out.append(f" out_{i}: " + " + ".join(f"x_{i}_{j}" for j in nb) + " = 1")
        out.append(f" in_{i}: " + " + ".join(f"x_{j}_{i}" for j in nb) + " = 1")
    for u, v in G.edges():
        for i, j in [(u, v), (v, u)]:
            if i != 0 and j != 0:
                out.append(f" mtz_{i}_{j}: u_{i} - u_{j} + {n} x_{i}_{j} <= {n-1}")
    out.append("Bounds")
    for i in range(1, n): out.append(f" 2 <= u_{i} <= {n}")
    out.append("Binaries")
    for u, v in G.edges():
        out.append(f" x_{u}_{v}")
        out.append(f" x_{v}_{u}")
    out.append("End")
    return "\n".join(out)

def main():
    args = parse_args()
    lines = sys.stdin.readlines() if str(args.g6file) == "-" else args.g6file.read_text().splitlines()
    for idx, line in enumerate(lines):
        line = line.strip()
        if not line or line.startswith(">>"): continue
        G = nx.from_graph6_bytes(line.encode())
        mapping = {old: i for i, old in enumerate(sorted(G.nodes()))}
        G = nx.relabel_nodes(G, mapping)
        sys.stdout.write(get_lp_text(G, idx, args.mode) + "\n\n")
        if not args.all: break

if __name__ == "__main__": main()